"""
QuantumVista — IBM-Standard Quantum Volume (QV) & Compiler Routing Benchmark Suite
==================================================================================

参考文献:
  Andrew W. Cross et al. (IBM Quantum), "Validating quantum computers using randomized model circuits",
  Physical Review A 100, 032328 (2019).

为什么量子体积 (Quantum Volume, QV = 2^m) 是全行业最权威的整机综合算力指标？
  单看比特数毫无意义（100 颗高噪声比特跑两层门就退相干成白噪声）。
  QV 测试要求在宽度 m、深度 m 的随机全连接双比特混洗电路上，经过真实拓扑编译与硬件噪声演化后，
  测量落入“重输出集合 (Heavy Outputs，即理想概率高于中位数的比特串)”的总概率 **必须严格大于 2/3 (66.67%)**！
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Set

from ..dag_compiler import QuantumPassManager
from ..hardware.backends import VirtualQPU, get_backend
from ..noise import NoiseModel
from ..simulators.trajectory import TrajectorySimulator
from ..statevector import QuantumCircuit, StatevectorSimulator


def generate_qv_model_circuit(width: int, seed: int) -> QuantumCircuit:
    """生成宽度 = 深度 = m 的标准随机 SU(4) 等价测试模型电路."""
    rng = random.Random(seed)
    qc = QuantumCircuit(width, name=f"qv_m{width}")
    qubits = list(range(width))

    for _layer in range(width):
        rng.shuffle(qubits)
        for idx in range(0, width - 1, 2):
            q1, q2 = qubits[idx], qubits[idx + 1]
            # KAK 风格随机双比特纠缠块
            for q in (q1, q2):
                qc.u3(rng.uniform(0, math.pi), rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi), q)
            qc.cx(q1, q2)
            qc.rz(rng.uniform(0, 2 * math.pi), q1).ry(rng.uniform(0, math.pi), q2)
            qc.cx(q2, q1)
            qc.ry(rng.uniform(0, math.pi), q2)
            qc.cx(q1, q2)
            for q in (q1, q2):
                qc.u3(rng.uniform(0, math.pi), rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi), q)
    return qc


def benchmark_quantum_volume(
    backend_id: str = "heron_12q_heavyhex",
    max_width: int = 4,
    trials_per_width: int = 8,
    seed: int = 2026,
) -> Dict[str, object]:
    """
    在指定虚拟量子处理器上逐级测试 m = 2 .. max_width 的重输出概率 (Heavy Output Probability, HOP)，
    认证该芯片能达到的最大量子体积 QV = 2^{m_max}！
    """
    backend: VirtualQPU = get_backend(backend_id)
    avg_m = backend.average_metrics()
    # 根据芯片标定提取等效门级噪声模型
    nm = NoiseModel(
        depolarizing_1q=round(1.0 - avg_m["avg_1q_fidelity"], 6),
        depolarizing_2q=round(1.0 - avg_m["avg_2q_fidelity"], 6),
        readout_error=round(avg_m["avg_readout_error"], 6),
    )

    pm = QuantumPassManager(backend, optimization_level=3, enable_dd=False)
    width_reports: List[Dict[str, object]] = []
    achieved_log2_qv = 1

    for m in range(2, min(max_width, 5) + 1):
        hop_sum = 0.0
        avg_swaps = 0.0

        for t in range(trials_per_width):
            model_qc = generate_qv_model_circuit(m, seed + 100 * m + t)
            ideal_probs = StatevectorSimulator.run(model_qc).probabilities()
            sorted_vals = sorted(ideal_probs.values())
            median_p = 0.5 * (sorted_vals[len(sorted_vals) // 2 - 1] + sorted_vals[len(sorted_vals) // 2])
            heavy_set: Set[str] = {b for b, p in ideal_probs.items() if p > median_p}

            # 编译到物理芯片子图，为加速蒙特卡洛评估，将物理芯片活跃比特重标号压缩为紧凑子电路执行含噪轨迹模拟
            art = pm.compile(model_qc)
            avg_swaps += art.inserted_swaps / trials_per_width

            used_phys = sorted({q for op in art.compiled_circuit.ops for q in (list(op.controls) + list(op.targets))} | set(art.final_layout))
            p_to_compact = {pq: idx for idx, pq in enumerate(used_phys)}
            compact_qc = QuantumCircuit(len(used_phys))
            for op in art.compiled_circuit.ops:
                ctrls = tuple(p_to_compact[c] for c in op.controls)
                targs = tuple(p_to_compact[tg] for tg in op.targets)
                compact_qc.ops.append(type(op)(op.name, targs, ctrls, op.params, op.label))

            noisy_run = TrajectorySimulator.run(
                compact_qc,
                nm,
                num_trajectories=48,
                shots_per_trajectory=4,
                seed=seed + t,
            )
            # 投影回 m 颗逻辑比特计算重输出命中率
            compact_final = [p_to_compact[pq] for pq in art.final_layout]
            n_comp = len(used_phys)
            hop_trial = 0.0
            for full_b, prob in noisy_run["probabilities"].items():
                if prob <= 0.0:
                    continue
                log_bits = "".join(full_b[n_comp - 1 - compact_final[m - 1 - j]] for j in range(m))
                if log_bits in heavy_set:
                    hop_trial += prob
            hop_sum += hop_trial

        mean_hop = hop_sum / trials_per_width
        passed = mean_hop > (2.0 / 3.0)
        if passed:
            achieved_log2_qv = m

        width_reports.append(
            {
                "width_m": m,
                "candidate_qv": 1 << m,
                "heavy_output_probability": round(mean_hop, 4),
                "threshold": round(2.0 / 3.0, 4),
                "avg_routed_swaps": round(avg_swaps, 2),
                "passed": passed,
            }
        )

    return {
        "backend_id": backend_id,
        "backend_title": backend.title,
        "certified_log2_qv": achieved_log2_qv,
        "certified_quantum_volume": 1 << achieved_log2_qv,
        "width_trials": width_reports,
    }
