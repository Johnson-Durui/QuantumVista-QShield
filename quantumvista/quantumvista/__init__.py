"""QuantumVista: quantum circuit simulators, a circuit compiler and error-correction decoders with a C++ core."""

from .compiler import from_qasm2, optimize_circuit, to_qasm2
from .dag_compiler import (
    CircuitDAG,
    CompilationArtifact,
    QuantumPassManager,
    decompose_to_cx,
    fuse_and_lower_1q_runs,
    sabre_route,
    schedule_and_lower_to_pulses,
    select_noise_aware_layout,
    zyz_decomposition,
)
from .hardware import BACKEND_FLEET, VirtualQPU, get_backend
from .statevector import GateOp, QuantumCircuit, StatevectorSimulator, state_fidelity

__version__ = "10.0.0"

__all__ = [
    "BACKEND_FLEET",
    "CircuitDAG",
    "CompilationArtifact",
    "GateOp",
    "QuantumCircuit",
    "QuantumPassManager",
    "StatevectorSimulator",
    "VirtualQPU",
    "__version__",
    "decompose_to_cx",
    "from_qasm2",
    "fuse_and_lower_1q_runs",
    "get_backend",
    "optimize_circuit",
    "sabre_route",
    "schedule_and_lower_to_pulses",
    "select_noise_aware_layout",
    "state_fidelity",
    "to_qasm2",
    "zyz_decomposition",
]
