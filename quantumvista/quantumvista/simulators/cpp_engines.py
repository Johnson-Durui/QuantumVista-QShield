"""
QuantumVista Studio v9.0 — C++20 26-Engine Native Simulators & Cryptanalysis Bindings
=====================================================================================
Unified re-export module exposing all native C++20 AVX2/FMA/OpenMP kernel wrappers,
including the 26th engine (`shor_ecdlp_grover_engine.cpp`):
  - `run_shor_ecdlp_statevector_cpp`
  - `run_grover_pow_preimage_cpp`
  - `run_ftqc_bitcoin_resource_estimate_cpp`
  - `ec_affine_scalar_mul_cpp`
"""

from __future__ import annotations

from .cpp_engine import (
    _CORE,
    benchmark_lanczos_14q_and_8q_validation,
    benchmark_mpo_noisy_cpp,
    benchmark_pqc_ntt_cpp,
    benchmark_quantum_engines,
    cpp_core_info,
    ec_affine_scalar_mul_cpp,
    is_cpp_core_available,
    pauli_expectation_cpp,
    run_2d_ising_4x4_phase_transition_cpp,
    run_bosonic_gkp_cat_wigner_cpp,
    run_density_matrix_cpp,
    run_fermi_hubbard_12q_mott_quench_cpp,
    run_floquet_dtc_12q_cpp,
    run_ftqc_bitcoin_resource_estimate_cpp,
    run_grover_pow_preimage_cpp,
    run_lih_8q_uccsd_pes_cpp,
    run_magic_state_15to1_and_color_code_cpp,
    run_majorana_topological_braiding_cpp,
    run_mps_tensor_network_cpp,
    run_pauli_twirling_and_rc_cpp,
    run_photonic_boson_sampling_cpp,
    run_quantum_annealing_cd_12q_cpp,
    run_quantum_gibbs_qbm_cpp,
    run_rydberg_neutral_atom_udmis_cpp,
    run_shor_ecdlp_statevector_cpp,
    run_soft_iq_llr_qec_decoder_cpp,
    run_stabilizer_shots_cpp,
    run_statevector_cpp,
    run_tebd_32q_lightcone_cpp,
    run_vqa_vqe_adam_cpp,
)

__all__ = [
    "_CORE",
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
    "run_density_matrix_cpp",
    "benchmark_quantum_engines",
    "benchmark_pqc_ntt_cpp",
    "benchmark_mpo_noisy_cpp",
    "benchmark_lanczos_14q_and_8q_validation",
    "run_vqa_vqe_adam_cpp",
    "run_pauli_twirling_and_rc_cpp",
    "run_tebd_32q_lightcone_cpp",
    "run_magic_state_15to1_and_color_code_cpp",
    "run_bosonic_gkp_cat_wigner_cpp",
    "run_rydberg_neutral_atom_udmis_cpp",
    "run_fermi_hubbard_12q_mott_quench_cpp",
    "run_floquet_dtc_12q_cpp",
    "run_quantum_gibbs_qbm_cpp",
    "run_photonic_boson_sampling_cpp",
    "run_majorana_topological_braiding_cpp",
    "run_2d_ising_4x4_phase_transition_cpp",
    "run_lih_8q_uccsd_pes_cpp",
    "run_soft_iq_llr_qec_decoder_cpp",
    "run_quantum_annealing_cd_12q_cpp",
]
