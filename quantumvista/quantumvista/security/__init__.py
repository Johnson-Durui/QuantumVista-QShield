"""
QuantumVista Enterprise Quantum-Safe Key Management System (QKMS)
"""

from .decoy_bb84 import analyze_decoy_state_bb84, binary_entropy, compute_qkd_rate_vs_distance
from .e91_chsh import run_e91_entanglement_qkd
from .hybrid_qkd_pqc import (
    estimate_quantum_cryptanalysis_resources,
    hkdf_sha3_256,
    run_hybrid_qkd_pqc_session,
)
from .ml_dsa import (
    ML_DSA_PARAMS,
    mldsa_keygen,
    mldsa_sign,
    mldsa_verify,
    sign_quantum_job_receipt,
)
from .ml_kem import (
    ML_KEM_PARAMS,
    benchmark_mlkem_constant_time_profile,
    mlkem_decaps,
    mlkem_encaps,
    mlkem_keygen,
    run_mlkem_session_demo,
)
from .post_processing import (
    cascade_reconcile_keys,
    run_full_qkms_pipeline,
    toeplitz_privacy_amplification,
)
from .quantum_repeater import (
    bbpssw_purify_werner,
    dejmps_purify_bell_diagonal,
    entangle_swap_werner_chain,
    run_quantum_repeater_network_simulation,
)

__all__ = [
    "binary_entropy",
    "analyze_decoy_state_bb84",
    "compute_qkd_rate_vs_distance",
    "run_e91_entanglement_qkd",
    "cascade_reconcile_keys",
    "toeplitz_privacy_amplification",
    "run_full_qkms_pipeline",
    "ML_KEM_PARAMS",
    "mlkem_keygen",
    "mlkem_encaps",
    "mlkem_decaps",
    "run_mlkem_session_demo",
    "benchmark_mlkem_constant_time_profile",
    "ML_DSA_PARAMS",
    "mldsa_keygen",
    "mldsa_sign",
    "mldsa_verify",
    "sign_quantum_job_receipt",
    "hkdf_sha3_256",
    "run_hybrid_qkd_pqc_session",
    "estimate_quantum_cryptanalysis_resources",
]
