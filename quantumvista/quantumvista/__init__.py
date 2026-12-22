"""
QuantumVista Studio v9.0
Pure-Software Enterprise Quantum Simulation, SABRE/ZX Compiler, Shor ECDLP Cryptanalysis, FTQC QEC & Real-Data Optimization Workbench
"""

from .applications import (
    VariationalQuantumClassifier,
    build_qaoa_maxcut_circuit,
    grover_search,
    h2_hamiltonian_sto3g,
    run_qaoa_maxcut,
    run_vqe_h2,
    simulate_three_qubit_qec,
)
from .compiler import (
    TOPOLOGIES,
    ChipTopology,
    from_qasm2,
    optimize_circuit,
    to_qasm2,
    transpile_to_topology,
)
from .dag_compiler import (
    CircuitDAG,
    CompilationArtifact,
    QuantumPassManager,
    fuse_and_lower_1q_runs,
    sabre_route,
    schedule_and_lower_to_pulses,
    select_noise_aware_layout,
    zyz_decomposition,
)
from .hardware import BACKEND_FLEET, VirtualQPU, calibrate_qubit_pipeline, get_backend
from .noise import DensityMatrixSimulator, NoiseModel, zne_mitigate
from .pulse import PulseSpec, rabi_sweep, ramsey_sweep, simulate_iq_readout_shots, simulate_pulse
from .qkd import run_bb84_protocol
from .runtime import QuantumJobManager, QuantumRuntimeDB
from .security import (
    analyze_decoy_state_bb84,
    cascade_reconcile_keys,
    compute_qkd_rate_vs_distance,
    run_e91_entanglement_qkd,
    run_full_qkms_pipeline,
    toeplitz_privacy_amplification,
)
from .server import QuantumVistaPlatformApp, run_production_server
from .simulators import (
    StabilizerSimulator,
    TrajectorySimulator,
    evaluate_steane_threshold_curve,
    mitigate_readout_probabilities,
    run_shor_9qubit_qec,
    run_steane_7qubit_qec,
)
from .statevector import QuantumCircuit, StatevectorSimulator, state_fidelity
from .verticals import (
    QuantumKernelClassifier,
    benchmark_quantum_volume,
    molecular_hamiltonian_2q,
    qubo_to_ising,
    run_spsa_vqe,
    solve_portfolio_optimization_qaoa,
)

__version__ = "9.0.0"

__all__ = [
    "__version__",
    # Core Statevector & Noise
    "QuantumCircuit",
    "StatevectorSimulator",
    "state_fidelity",
    "NoiseModel",
    "DensityMatrixSimulator",
    "zne_mitigate",
    # High-Scale Simulators & Fault-Tolerant QEC
    "StabilizerSimulator",
    "TrajectorySimulator",
    "mitigate_readout_probabilities",
    "run_steane_7qubit_qec",
    "run_shor_9qubit_qec",
    "evaluate_steane_threshold_curve",
    # Compilers (OpenQASM 2.0 + 7-Pass DAG/SABRE/Pulse)
    "ChipTopology",
    "TOPOLOGIES",
    "to_qasm2",
    "from_qasm2",
    "optimize_circuit",
    "transpile_to_topology",
    "CircuitDAG",
    "zyz_decomposition",
    "fuse_and_lower_1q_runs",
    "select_noise_aware_layout",
    "sabre_route",
    "schedule_and_lower_to_pulses",
    "CompilationArtifact",
    "QuantumPassManager",
    # Hardware Fleet & Calibration
    "VirtualQPU",
    "BACKEND_FLEET",
    "get_backend",
    "calibrate_qubit_pipeline",
    # Microwave Pulse Control
    "PulseSpec",
    "simulate_pulse",
    "rabi_sweep",
    "ramsey_sweep",
    "simulate_iq_readout_shots",
    # Security & QKMS
    "run_bb84_protocol",
    "analyze_decoy_state_bb84",
    "compute_qkd_rate_vs_distance",
    "run_e91_entanglement_qkd",
    "cascade_reconcile_keys",
    "toeplitz_privacy_amplification",
    "run_full_qkms_pipeline",
    # Algorithms & Industry Verticals
    "grover_search",
    "simulate_three_qubit_qec",
    "h2_hamiltonian_sto3g",
    "run_vqe_h2",
    "molecular_hamiltonian_2q",
    "run_spsa_vqe",
    "build_qaoa_maxcut_circuit",
    "run_qaoa_maxcut",
    "qubo_to_ising",
    "solve_portfolio_optimization_qaoa",
    "VariationalQuantumClassifier",
    "QuantumKernelClassifier",
    "benchmark_quantum_volume",
    # Runtime & Server
    "QuantumRuntimeDB",
    "QuantumJobManager",
    "QuantumVistaPlatformApp",
    "run_production_server",
]
