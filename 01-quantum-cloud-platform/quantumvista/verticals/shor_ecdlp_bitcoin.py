"""
QuantumVista Studio v9.0 — Quantum Cryptanalysis of Elliptic-Curve Discrete Logarithm (ECDLP),
Bitcoin Proof-of-Work Grover Search & Fault-Tolerant secp256k1 Resource Estimation
==============================================================================================

High-level Python vertical wrapping the 26th C++20 AVX2/OpenMP engine
(`cpp_core/shor_ecdlp_grover_engine.cpp`) with curated finite-field elliptic-curve presets
(including Bitcoin's `secp256k1` algebra family $y^2 \\equiv x^3 + 7 \\pmod p$).
"""

from __future__ import annotations

from typing import Any, Dict, FrozenSet, List, Optional

from ..simulators.cpp_engines import (
    ec_affine_scalar_mul_cpp,
    run_ftqc_bitcoin_resource_estimate_cpp,
    run_grover_pow_preimage_cpp,
    run_shor_ecdlp_statevector_cpp,
)

ECDLP_CURVE_PRESETS: Dict[str, Dict[str, Any]] = {
    "secp256k1_fp11": {
        "preset_id": "secp256k1_fp11",
        "label": "Bitcoin secp256k1 Family F_11: y^2 ≡ x^3 + 7 (mod 11), r=12",
        "p": 11,
        "a": 0,
        "b": 7,
        "gx": 7,
        "gy": 8,
        "subgroup_order_r": 12,
        "recommended_m": 4,
    },
    "secp256k1_fp13": {
        "preset_id": "secp256k1_fp13",
        "label": "Bitcoin secp256k1 Prime-Order F_13: y^2 ≡ x^3 + 7 (mod 13), r=7",
        "p": 13,
        "a": 0,
        "b": 7,
        "gx": 11,
        "gy": 5,
        "subgroup_order_r": 7,
        "recommended_m": 4,
    },
    "secp256k1_fp17": {
        "preset_id": "secp256k1_fp17",
        "label": "Bitcoin secp256k1 Supersingular F_17: y^2 ≡ x^3 + 7 (mod 17), r=18",
        "p": 17,
        "a": 0,
        "b": 7,
        "gx": 15,
        "gy": 13,
        "subgroup_order_r": 18,
        "recommended_m": 5,
    },
    "cyclic_z8_fp7": {
        "preset_id": "cyclic_z8_fp7",
        "label": "Exact Dyadic Cyclic F_7: y^2 ≡ x^3 + 4x (mod 7), r=8 (r | 2^m)",
        "p": 7,
        "a": 4,
        "b": 0,
        "gx": 3,
        "gy": 2,
        "subgroup_order_r": 8,
        "recommended_m": 3,
    },
}


def list_ecdlp_curve_presets() -> List[Dict[str, Any]]:
    """Return metadata for curated finite-field ECDLP curves."""
    return [dict(v) for v in ECDLP_CURVE_PRESETS.values()]


def run_shor_ecdlp_cryptanalysis(
    preset_id: Optional[str] = None,
    p: int = 11,
    a: int = 0,
    b: int = 7,
    gx: int = 7,
    gy: int = 8,
    secret_d: int = 5,
    register_bits: int = 4,
    noise_prob: float = 0.0,
    shots: int = 1024,
    explicit_fields: Optional[FrozenSet[str]] = None,
) -> Dict[str, Any]:
    """Execute exact C++20 statevector Shor ECDLP over E(F_p) with optional preset resolution."""
    eff_p = int(p)
    eff_a = int(a)
    eff_b = int(b)
    eff_gx = int(gx)
    eff_gy = int(gy)
    eff_m = int(register_bits)
    resolved_preset: Optional[str] = None

    if preset_id is not None and preset_id.strip():
        pid = preset_id.strip()
        if pid in ECDLP_CURVE_PRESETS:
            spec = ECDLP_CURVE_PRESETS[pid]
            resolved_preset = pid
            provided = explicit_fields if explicit_fields is not None else frozenset()
            if "p" not in provided:
                eff_p = int(spec["p"])
            if "a" not in provided:
                eff_a = int(spec["a"])
            if "b" not in provided:
                eff_b = int(spec["b"])
            if "gx" not in provided:
                eff_gx = int(spec["gx"])
            if "gy" not in provided:
                eff_gy = int(spec["gy"])
            if "register_bits" not in provided:
                eff_m = int(spec["recommended_m"])
        else:
            resolved_preset = pid

    res = run_shor_ecdlp_statevector_cpp(
        p=eff_p,
        a=eff_a,
        b=eff_b,
        gx=eff_gx,
        gy=eff_gy,
        secret_d=int(secret_d),
        register_bits=eff_m,
        noise_prob=float(noise_prob),
        shots=int(shots),
    )
    return {
        "preset_id": resolved_preset,
        "presets": list_ecdlp_curve_presets(),
        **res,
    }


def run_grover_bitcoin_pow_search(
    n_qubits: int = 12,
    difficulty_zero_bits: int = 8,
    header_seed: int = 20261209,
    max_iterations: int = 28,
) -> Dict[str, Any]:
    """Execute exact C++20 statevector Grover amplitude amplification on ARX micro-hash PoW nonces."""
    return run_grover_pow_preimage_cpp(
        n_qubits=int(n_qubits),
        difficulty_zero_bits=int(difficulty_zero_bits),
        header_seed=int(header_seed),
        max_iterations=int(max_iterations),
    )


def estimate_ftqc_bitcoin_cryptanalysis(
    physical_error_rate: float = 0.0005,
    cycle_time_ns: float = 400.0,
    target_logical_failure: float = 0.05,
) -> Dict[str, Any]:
    """Run C++20 FTQC physical qubit & break-time estimator for 256-bit Bitcoin secp256k1 & PQC targets."""
    return run_ftqc_bitcoin_resource_estimate_cpp(
        physical_error_rate=float(physical_error_rate),
        cycle_time_ns=float(cycle_time_ns),
        target_logical_failure=float(target_logical_failure),
    )


__all__ = [
    "ECDLP_CURVE_PRESETS",
    "list_ecdlp_curve_presets",
    "ec_affine_scalar_mul_cpp",
    "run_shor_ecdlp_cryptanalysis",
    "run_grover_bitcoin_pow_search",
    "estimate_ftqc_bitcoin_cryptanalysis",
]
