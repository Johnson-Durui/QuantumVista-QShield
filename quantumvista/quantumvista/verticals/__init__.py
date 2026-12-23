"""Algorithms and model problems built on the engines: chemistry, QAOA, phase estimation, Shor, Grover, spin models."""

from .density_mitigation import compare_noise_and_zne, fold_circuit_globally, invert_gate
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
    compute_h2_dissociation_pes,
    compute_heh_plus_pes,
    diatomic_fermion_hamiltonian,
    sto3g_diatomic,
)
from .qaoa_combinatorial import DEFAULT_WEIGHTED_GRAPH_8Q, solve_weighted_maxcut_qaoa
from .qpe import run_qpe_eigenphase
from .shor_ecdlp import CURVE_PRESETS, run_shor_ecdlp
from .shor_exact import run_exact_shor_factorization
from .spin_models import heisenberg_chain, ising_2d, lowest_levels

__all__ = [
    "DEFAULT_WEIGHTED_GRAPH_8Q",
    "FermionTerm",
    "bravyi_kitaev_transform",
    "build_h2_sto3g_4q_fermion_hamiltonian",
    "compare_jw_vs_bk_h2",
    "compute_h2_dissociation_pes",
    "compute_heh_plus_pes",
    "diatomic_fermion_hamiltonian",
    "compare_noise_and_zne",
    "fold_circuit_globally",
    "invert_gate",
    "group_qwc_paulis",
    "heisenberg_chain",
    "ising_2d",
    "jordan_wigner_transform",
    "lowest_levels",
    "pauli_hamiltonian_to_matrix",
    "CURVE_PRESETS",
    "run_exact_shor_factorization",
    "run_shor_ecdlp",
    "run_qpe_eigenphase",
    "solve_weighted_maxcut_qaoa",
    "sto3g_diatomic",
]
