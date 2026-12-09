"""
QuantumVista — Asynchronous Priority Quantum Job Scheduler & Execution Engine
=============================================================================

负责量子云作业的多阶段调度执行:
  QUEUED -> COMPILING -> EXECUTING -> MITIGATING -> COMPLETED (or FAILED)

支持的任务负载类型 (`job_type`):
1. CIRCUIT_QASM     : 编译 OpenQASM 2.0 到目标 12Q vQPU -> 含噪量子轨迹执行 -> 读出混淆矩阵逆变换缓解
2. STABILIZER_GHZ   : 百比特级 (如 64Q / 100Q / 128Q) Clifford 稳定子纠缠电路高速采样
3. PORTFOLIO_QUBO   : 马科维茨金融资产组合 QUBO -> Ising -> CVaR-QAOA 变分寻优
4. SPSA_CHEMISTRY   : 多分子 (H2 / HeH+ / LiH) 含散粒噪声 SPSA-VQE 基态能量求解
"""

from __future__ import annotations

import queue
import threading
import time
import uuid
from typing import Any, Dict, Optional

from ..compiler import from_qasm2
from ..dag_compiler import QuantumPassManager
from ..hardware import get_backend
from ..noise import NoiseModel
from ..simulators import StabilizerSimulator, TrajectorySimulator, mitigate_readout_probabilities
from ..statevector import QuantumCircuit
from ..verticals import run_spsa_vqe, solve_portfolio_optimization_qaoa
from .database import QuantumRuntimeDB


class QuantumJobManager:
    """支持后台优先级工作线程队列与同步确定性执行的统一量子任务管理器."""

    def __init__(self, db: QuantumRuntimeDB, start_background_worker: bool = True) -> None:
        self.db = db
        self._pq: "queue.PriorityQueue[tuple[int, float, str]]" = queue.PriorityQueue()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None
        if start_background_worker:
            self._worker = threading.Thread(target=self._worker_loop, name="QuantumVistaWorker", daemon=True)
            self._worker.start()

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._worker and self._worker.is_alive():
            self._pq.put((999, time.time(), "__STOP__"))
            self._worker.join(timeout=2.0)

    def submit_job(
        self,
        job_type: str = "CIRCUIT_QASM",
        job_name: str = "quantum_experiment",
        backend_id: str = "wukong_12q_grid",
        priority: int = 5,
        opt_level: int = 3,
        shots: int = 1024,
        mitigate_readout: bool = True,
        payload: Optional[Dict[str, Any]] = None,
        run_sync: bool = False,
    ) -> Dict[str, Any]:
        job_id = f"qvjob-{uuid.uuid4().hex[:12]}"
        safe_priority = max(1, min(10, int(priority)))
        record = self.db.create_job(
            job_id=job_id,
            job_name=job_name,
            job_type=job_type,
            backend_id=backend_id,
            priority=safe_priority,
            opt_level=opt_level,
            shots=shots,
            mitigate_readout=mitigate_readout,
            payload=payload or {},
        )
        if run_sync or self._worker is None:
            self._execute_single_job(job_id)
            return self.db.get_job(job_id)  # type: ignore[return-value]

        # 数字越小优先级越高: (11 - safe_priority)
        self._pq.put((11 - safe_priority, time.time(), job_id))
        return record

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                _, _, job_id = self._pq.get(timeout=0.4)
            except queue.Empty:
                continue
            if job_id == "__STOP__":
                break
            self._execute_single_job(job_id)
            self._pq.task_done()

    def _execute_single_job(self, job_id: str) -> None:
        t_start = time.perf_counter()
        job = self.db.get_job(job_id)
        if job is None:
            return

        try:
            jtype = job["job_type"].upper()
            payload = job["payload"]
            backend_id = job["backend_id"]
            shots = max(32, min(8192, int(job["shots"])))

            if jtype == "CIRCUIT_QASM":
                self.db.update_job_status(job_id, "COMPILING")
                qasm_src = payload.get(
                    "qasm",
                    'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[3];\nh q[0];\ncx q[0],q[1];\ncx q[1],q[2];',
                )
                logical_qc = from_qasm2(qasm_src)
                backend = get_backend(backend_id)
                pm = QuantumPassManager(backend, optimization_level=int(job["opt_level"]))
                art = pm.compile(logical_qc)

                self.db.update_job_status(job_id, "EXECUTING")
                # 提取活跃物理子图以高速运行含噪量子轨迹模拟
                used_phys = sorted(
                    {q for op in art.compiled_circuit.ops for q in (list(op.controls) + list(op.targets))}
                    | set(art.final_layout)
                )
                p2c = {pq: i for i, pq in enumerate(used_phys)}
                compact_qc = QuantumCircuit(len(used_phys))
                for op in art.compiled_circuit.ops:
                    compact_qc.ops.append(
                        type(op)(
                            op.name,
                            tuple(p2c[t] for t in op.targets),
                            tuple(p2c[c] for c in op.controls),
                            op.params,
                            op.label,
                        )
                    )

                avg_m = backend.average_metrics()
                nm = NoiseModel(
                    depolarizing_1q=round(1.0 - avg_m["avg_1q_fidelity"], 6),
                    depolarizing_2q=round(1.0 - avg_m["avg_2q_fidelity"], 6),
                    readout_error=round(avg_m["avg_readout_error"], 6),
                )
                n_traj = max(32, min(128, shots // 8))
                shots_per = max(1, shots // n_traj)
                traj_res = TrajectorySimulator.run(compact_qc, nm, num_trajectories=n_traj, shots_per_trajectory=shots_per)

                # 边缘投影回逻辑比特空间
                k = logical_qc.num_qubits
                n_comp = len(used_phys)
                compact_final = [p2c[pq] for pq in art.final_layout]
                total_drawn = max(1, sum(traj_res["counts"].values()))
                raw_logical_probs = {format(i, f"0{k}b"): 0.0 for i in range(1 << k)}
                for full_b, cnt in traj_res["counts"].items():
                    lb = "".join(full_b[n_comp - 1 - compact_final[k - 1 - j]] for j in range(k))
                    raw_logical_probs[lb] += cnt / total_drawn

                mitigated_probs = raw_logical_probs
                if job["mitigate_readout"]:
                    self.db.update_job_status(job_id, "MITIGATING")
                    conf_list = [
                        (backend.qubits[art.final_layout[lq]].readout_e01, backend.qubits[art.final_layout[lq]].readout_e10)
                        for lq in range(k)
                    ]
                    mitigated_probs = mitigate_readout_probabilities(raw_logical_probs, k, conf_list)

                result_obj = {
                    "compilation": art.to_summary_dict(),
                    "raw_probabilities": {b: round(p, 5) for b, p in raw_logical_probs.items() if p > 1e-4},
                    "mitigated_probabilities": {b: round(p, 5) for b, p in mitigated_probs.items() if p > 1e-4},
                }

            elif jtype == "STABILIZER_GHZ":
                self.db.update_job_status(job_id, "EXECUTING")
                n_qubits = max(4, min(200, int(payload.get("num_qubits", 100))))
                sim = StabilizerSimulator(n_qubits, seed=42)
                sim.h(0)
                for q in range(n_qubits - 1):
                    sim.cx(q, q + 1)
                sample_counts: Dict[str, int] = {}
                for s_idx in range(min(shots, 256)):
                    clone = sim.copy()
                    clone.rng.seed(1000 + s_idx)
                    b0, _ = clone.measure(0)
                    b_last, _ = clone.measure(n_qubits - 1)
                    label = f"|{'1'*4}...{'1'*4}> ({n_qubits}Q)" if (b0 == 1 and b_last == 1) else f"|{'0'*4}...{'0'*4}> ({n_qubits}Q)"
                    sample_counts[label] = sample_counts.get(label, 0) + 1
                result_obj = {
                    "num_qubits": n_qubits,
                    "engine": "Aaronson-Gottesman CHP Symplectic Tableau",
                    "sample_Stabilizers_Preview": sim.stabilizer_generators()[:6],
                    "counts": sample_counts,
                }

            elif jtype == "PORTFOLIO_QUBO":
                self.db.update_job_status(job_id, "EXECUTING")
                budget = int(payload.get("budget", 3))
                risk = float(payload.get("risk_aversion", 0.65))
                result_obj = solve_portfolio_optimization_qaoa(risk_aversion=risk, budget=budget)

            elif jtype == "SPSA_CHEMISTRY":
                self.db.update_job_status(job_id, "EXECUTING")
                mol = str(payload.get("molecule", "HeH+"))
                bond = float(payload.get("bond_length", 0.774))
                result_obj = run_spsa_vqe(molecule=mol, bond_length_angstrom=bond, shots=shots)

            else:
                raise ValueError(f"Unsupported job_type: {jtype}")

            elapsed = round((time.perf_counter() - t_start) * 1000.0, 2)
            self.db.update_job_status(job_id, "COMPLETED", result=result_obj, elapsed_ms=elapsed)

        except Exception as exc:  # noqa: BLE001
            elapsed = round((time.perf_counter() - t_start) * 1000.0, 2)
            self.db.update_job_status(job_id, "FAILED", error_message=str(exc), elapsed_ms=elapsed)
