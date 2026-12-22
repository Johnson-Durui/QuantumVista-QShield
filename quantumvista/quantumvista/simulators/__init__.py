"""
QuantumVista Cloud v4.0 — Heterogeneous Quantum Simulators
(C++20 AVX2/OpenMP Statevector + Bit-Packed 512Q Stabilizer + MPS Tensor Network + Trajectory + QEC)
"""

from .cpp_engine import (
    benchmark_quantum_engines,
    cpp_core_info,
    ec_affine_scalar_mul_cpp,
    is_cpp_core_available,
    pauli_expectation_cpp,
    run_ftqc_bitcoin_resource_estimate_cpp,
    run_grover_pow_preimage_cpp,
    run_mps_tensor_network_cpp,
    run_shor_ecdlp_statevector_cpp,
    run_stabilizer_shots_cpp,
    run_statevector_cpp,
)
from .qec_codes import evaluate_steane_threshold_curve, run_shor_9qubit_qec, run_steane_7qubit_qec
from .stabilizer import StabilizerSimulator
from .trajectory import TrajectorySimulator, mitigate_readout_probabilities

__all__ = [
    "is_cpp_core_available",
    "cpp_core_info",
    "ec_affine_scalar_mul_cpp",
    "run_shor_ecdlp_statevector_cpp",
    "run_grover_pow_preimage_cpp",
    "run_ftqc_bitcoin_resource_estimate_cpp",
    "run_statevector_cpp",
    "pauli_expectation_cpp",
    "run_stabilizer_shots_cpp",
    "run_mps_tensor_network_cpp",
    "benchmark_quantum_engines",
    "StabilizerSimulator",
    "TrajectorySimulator",
    "mitigate_readout_probabilities",
    "run_steane_7qubit_qec",
    "run_shor_9qubit_qec",
    "evaluate_steane_threshold_curve",
]
