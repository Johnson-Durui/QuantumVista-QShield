"""
QuantumVista — Multi-Level Quantum Compiler PassManager (O0 / O1 / O2 / O3 四级工业编译管线)
=============================================================================================

对标 GCC/LLVM 与 Qiskit `generate_preset_pass_manager(optimization_level=0..3)`：
- Level 0 (O0): 仅做门展开 + 顺序平凡映射 (0->0, 1->1...) + 基础路由，无门融合与 DD
- Level 1 (O1): 窥孔逆门消除 + SABRE 路由 + 原生门合成
- Level 2 (O2): 噪声感知高保真子图布局 (Noise-Aware Layout) + SABRE 前瞻路由 + 2x2 矩阵融合合成
- Level 3 (O3): O2 全套优化 + 多次随机种子 SABRE 择优 + 纳秒排程与 XY4 动力学解耦 + Virtual-Z AWG 脉冲下沉！
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from ..compiler import optimize_circuit, to_qasm2
from ..hardware.backends import VirtualQPU, get_backend
from ..statevector import QuantumCircuit
from .dag import CircuitDAG
from .euler import fuse_and_lower_1q_runs
from .sabre import sabre_route, select_noise_aware_layout
from .scheduling import schedule_and_lower_to_pulses


@dataclass
class CompilationArtifact:
    """工业量子编译器完整产物包."""

    backend_id: str
    optimization_level: int
    initial_layout: List[int]
    final_layout: List[int]
    inserted_swaps: int
    estimated_fidelity: float
    original_stats: Dict[str, int]
    compiled_stats: Dict[str, int]
    compiled_circuit: QuantumCircuit
    compiled_qasm2: str
    schedule_bundle: Dict[str, object]

    def to_summary_dict(self) -> Dict[str, object]:
        return {
            "backend_id": self.backend_id,
            "optimization_level": self.optimization_level,
            "initial_layout": self.initial_layout,
            "final_layout": self.final_layout,
            "inserted_swaps": self.inserted_swaps,
            "estimated_fidelity": round(self.estimated_fidelity, 5),
            "original_stats": self.original_stats,
            "compiled_stats": self.compiled_stats,
            "total_duration_ns": self.schedule_bundle["total_duration_ns"],
            "virtual_z_zero_time_gates": self.schedule_bundle["virtual_z_zero_time_gates"],
            "physical_awg_pulses": self.schedule_bundle["physical_awg_pulses"],
            "xy4_dd_sequences_inserted": self.schedule_bundle["xy4_dd_sequences_inserted"],
            "compiled_qasm2": self.compiled_qasm2,
            "awg_pulses_preview": self.schedule_bundle["awg_pulses"][:40],
            "scheduled_instructions": self.schedule_bundle["scheduled_instructions"][:80],
        }


class QuantumPassManager:
    """可配置优化等级的工业级量子编译管线."""

    def __init__(
        self,
        backend: Optional[VirtualQPU] = None,
        optimization_level: int = 3,
        enable_dd: Optional[bool] = None,
    ) -> None:
        if optimization_level not in (0, 1, 2, 3):
            raise ValueError("optimization_level must be 0, 1, 2, or 3.")
        self.backend = backend or get_backend("wukong_12q_grid")
        self.opt_level = optimization_level
        self.enable_dd = (optimization_level >= 3) if enable_dd is None else enable_dd

    def compile(self, circuit: QuantumCircuit) -> CompilationArtifact:
        orig_dag = CircuitDAG.from_circuit(circuit)
        orig_stats = orig_dag.stats()

        work = circuit.copy()
        if self.opt_level >= 1:
            work = optimize_circuit(work)

        # Pass: Initial Layout Selection
        if self.opt_level >= 2:
            init_layout = select_noise_aware_layout(work, self.backend)
        else:
            init_layout = list(range(work.num_qubits))

        # Pass: SABRE Routing (Level 3 tries multiple lookahead weights and picks highest fidelity!)
        if self.opt_level == 0:
            route_res = sabre_route(work, self.backend, initial_layout=init_layout, lookahead_size=0, lookahead_weight=0.0)
        elif self.opt_level in (1, 2):
            route_res = sabre_route(work, self.backend, initial_layout=init_layout, lookahead_size=12, lookahead_weight=0.5)
        else:
            candidates = [
                sabre_route(work, self.backend, initial_layout=init_layout, lookahead_size=sz, lookahead_weight=w)
                for sz, w in ((8, 0.35), (16, 0.50), (24, 0.65))
            ]
            route_res = max(candidates, key=lambda r: (r.estimated_fidelity, -r.inserted_swaps))

        # Pass: Post-routing cancellation & SU(2) Matrix Fusion -> Native {rz, sx, x, cx}
        routed_qc = route_res.routed_circuit
        if self.opt_level >= 1:
            routed_qc = optimize_circuit(routed_qc)
        native_qc = fuse_and_lower_1q_runs(routed_qc)

        comp_dag = CircuitDAG.from_circuit(native_qc)
        comp_stats = comp_dag.stats()

        # Pass: Physical Nanosecond Timeline Scheduling, XY4 DD & Virtual-Z Pulse Lowering
        sched = schedule_and_lower_to_pulses(
            native_qc,
            self.backend,
            enable_dynamical_decoupling=self.enable_dd,
        )

        return CompilationArtifact(
            backend_id=self.backend.backend_id,
            optimization_level=self.opt_level,
            initial_layout=route_res.initial_layout,
            final_layout=route_res.final_layout,
            inserted_swaps=route_res.inserted_swaps,
            estimated_fidelity=route_res.estimated_fidelity,
            original_stats=orig_stats,
            compiled_stats=comp_stats,
            compiled_circuit=native_qc,
            compiled_qasm2=to_qasm2(native_qc),
            schedule_bundle=sched,
        )
