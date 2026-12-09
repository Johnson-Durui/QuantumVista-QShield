"""
QuantumVista Industrial Verticals & Benchmarking Subpackage
"""

from .advanced_algorithms import (
    analyze_barren_plateau_scaling,
    run_adapt_vqe_h2,
    run_error_mitigation_comparison,
    run_hhl_linear_solver,
    run_linear_xeb_benchmark,
    run_qpe_eigenphase,
)
from .benchmarks import benchmark_quantum_volume, generate_qv_model_circuit
from .cdr_and_pec import run_clifford_data_regression_mitigation
from .classical_shadows import run_classical_shadows_benchmark
from .density_mitigation import fold_circuit_globally, run_density_matrix_unitary_zne
from .fermion_mapper import (
    FermionTerm,
    bravyi_kitaev_transform,
    build_h2_sto3g_4q_fermion_hamiltonian,
    compare_jw_vs_bk_h2,
    group_qwc_paulis,
    jordan_wigner_transform,
    pauli_hamiltonian_to_matrix,
)
from .molecular_pes import (
    build_h2_fermion_hamiltonian_at_r,
    compute_h2_dissociation_pes,
    compute_h2_sto3g_mo_integrals,
    compute_heh_plus_sto3g_scf_and_pes,
)
from .multi_chemistry import molecular_hamiltonian_2q, run_spsa_vqe
from .qaoa_combinatorial import DEFAULT_WEIGHTED_GRAPH_8Q, solve_weighted_maxcut_qaoa
from .qite_and_walks import run_qite_ground_state_cooling, run_quantum_walk_and_spatial_search
from .qml_reuploading import train_data_reuploading_vqc
from .qsp_qsvt import eval_qsp_matrix, run_qsvt_hamiltonian_and_matrix_demo, synthesize_symmetric_qsp_phases
from .quantum_chemistry_vqd import run_vqd_excited_states_h2
from .quantum_drug_docking import solve_quantum_protein_folding_qaoa
from .quantum_finance_qae import run_iqae_european_option_pricing
from .quantum_pde_fluid import solve_quantum_qft_spectral_pde_benchmark
from .quantum_routing_vrp import solve_quantum_warehouse_vrp_cvar_qaoa
from .quantum_kernel import QuantumKernelClassifier, encode_iqp_feature_state
from .qubo_finance import (
    DEFAULT_ASSETS,
    DEFAULT_COV,
    qubo_to_ising,
    solve_portfolio_optimization_qaoa,
)
from .shor_ecdlp_bitcoin import (
    ECDLP_CURVE_PRESETS,
    estimate_ftqc_bitcoin_cryptanalysis,
    list_ecdlp_curve_presets,
    run_grover_bitcoin_pow_search,
    run_shor_ecdlp_cryptanalysis,
)
from .shor_exact import run_exact_shor_factorization, run_shor_suite_15_and_21

__all__ = [
    "qubo_to_ising",
    "solve_portfolio_optimization_qaoa",
    "DEFAULT_ASSETS",
    "DEFAULT_COV",
    "molecular_hamiltonian_2q",
    "run_spsa_vqe",
    "encode_iqp_feature_state",
    "QuantumKernelClassifier",
    "generate_qv_model_circuit",
    "benchmark_quantum_volume",
    "FermionTerm",
    "jordan_wigner_transform",
    "bravyi_kitaev_transform",
    "pauli_hamiltonian_to_matrix",
    "group_qwc_paulis",
    "build_h2_sto3g_4q_fermion_hamiltonian",
    "compare_jw_vs_bk_h2",
    "run_qpe_eigenphase",
    "run_hhl_linear_solver",
    "run_adapt_vqe_h2",
    "analyze_barren_plateau_scaling",
    "run_error_mitigation_comparison",
    "run_linear_xeb_benchmark",
    "compute_h2_sto3g_mo_integrals",
    "build_h2_fermion_hamiltonian_at_r",
    "compute_h2_dissociation_pes",
    "compute_heh_plus_sto3g_scf_and_pes",
    "DEFAULT_WEIGHTED_GRAPH_8Q",
    "solve_weighted_maxcut_qaoa",
    "train_data_reuploading_vqc",
    "fold_circuit_globally",
    "run_density_matrix_unitary_zne",
    "eval_qsp_matrix",
    "synthesize_symmetric_qsp_phases",
    "run_qsvt_hamiltonian_and_matrix_demo",
    "ECDLP_CURVE_PRESETS",
    "list_ecdlp_curve_presets",
    "run_shor_ecdlp_cryptanalysis",
    "run_grover_bitcoin_pow_search",
    "estimate_ftqc_bitcoin_cryptanalysis",
]
