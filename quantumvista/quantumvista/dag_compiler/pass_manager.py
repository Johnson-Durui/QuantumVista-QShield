"""Compiler pipeline with four optimisation levels.

  0  decompose, place logical qubit k on physical qubit k, route
  1  + cancel neighbouring inverse gates, SABRE routing with lookahead, fuse one-qubit gates
  2  + choose the initial placement by the error rates of the device
  3  + try three lookahead settings and keep the best estimate; insert XY4 echo sequences in idle windows

The result uses only RZ, SX, X and CX, and CX only between coupled qubits. `estimated_fidelity` is the product
of (1 - error rate) over its gates and the final readout: a rough figure of merit, not a simulation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from ..compiler import optimize_circuit, to_qasm2
from ..hardware.backends import VirtualQPU, get_backend
from ..statevector import QuantumCircuit
from .dag import CircuitDAG
from .euler import fuse_and_lower_1q_runs
from .sabre import estimate_fidelity, sabre_route, select_noise_aware_layout
from .scheduling import schedule_and_lower_to_pulses


@dataclass
class CompilationArtifact:
    """Everything one compilation produced."""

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
    """Compiles a circuit for one simulated device at a given optimisation level."""

    def __init__(
        self,
        backend: Optional[VirtualQPU] = None,
        optimization_level: int = 3,
        enable_dd: Optional[bool] = None,
    ) -> None:
        if optimization_level not in (0, 1, 2, 3):
            raise ValueError("optimization_level must be 0, 1, 2, or 3.")
        self.backend = backend or get_backend()
        self.opt_level = optimization_level
        self.enable_dd = (optimization_level >= 3) if enable_dd is None else enable_dd

    def compile(self, circuit: QuantumCircuit) -> CompilationArtifact:
        orig_dag = CircuitDAG.from_circuit(circuit)
        orig_stats = orig_dag.stats()

        work = circuit.copy()
        if self.opt_level >= 1:
            work = optimize_circuit(work)

        # Pass: initial layout.
        if self.opt_level >= 2:
            init_layout = select_noise_aware_layout(work, self.backend)
        else:
            init_layout = list(range(work.num_qubits))

        # Pass: routing. Level 3 tries several lookahead settings and keeps the best estimated fidelity.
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

        # Pass: cancel again after routing, then fuse one-qubit gates into the native set {rz, sx, x, cx}.
        routed_qc = route_res.routed_circuit
        if self.opt_level >= 1:
            routed_qc = optimize_circuit(routed_qc)
        native_qc = fuse_and_lower_1q_runs(routed_qc)

        comp_dag = CircuitDAG.from_circuit(native_qc)
        comp_stats = comp_dag.stats()

        # Pass: schedule on a nanosecond time line and list the pulses.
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
            estimated_fidelity=estimate_fidelity(native_qc, self.backend, route_res.final_layout),
            original_stats=orig_stats,
            compiled_stats=comp_stats,
            compiled_circuit=native_qc,
            compiled_qasm2=to_qasm2(native_qc),
            schedule_bundle=sched,
        )
