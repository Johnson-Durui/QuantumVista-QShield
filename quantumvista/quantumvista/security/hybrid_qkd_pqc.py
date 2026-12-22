"""
QuantumVista Enterprise — Hybrid QKD + Post-Quantum Cryptography (PQC) & Shor Resource Estimator
================================================================================================

Defense-in-depth quantum-safe key establishment combining:
1. Information-Theoretic Physical Layer: E91 Entanglement QKD (CHSH Bell violation + Cascade +
   Toeplitz Privacy Amplification) and Decoy-State BB84 PNS intrusion defense.
2. Post-Quantum Computational Layer: NIST FIPS 203 ML-KEM-768/512 key encapsulation.
3. Post-Quantum Authentication Layer: NIST FIPS 204 ML-DSA-44 lattice signatures authenticating
   the QKD classical transcript & encapsulation public key against Man-in-the-Middle (MITM) attacks.
4. Key Combiner: RFC 5869 HKDF-SHA3-256 fusing K_hybrid = HKDF(K_QKD || K_MLKEM, salt, context).
5. Cryptanalytic Threat Estimator: Gidney-Ekera (2021) / Roetteler / Jaques fault-tolerant
   Surface-Code physical qubit & runtime estimates for breaking RSA/ECC vs AES/ML-KEM/QKD.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import time
from typing import Dict, List, Optional

from .decoy_bb84 import analyze_decoy_state_bb84
from .ml_dsa import mldsa_keygen, mldsa_sign, mldsa_verify
from .ml_kem import mlkem_decaps, mlkem_encaps, mlkem_keygen
from .post_processing import run_full_qkms_pipeline


def hkdf_sha3_256(ikm: bytes, salt: bytes, info: bytes, length: int = 32) -> bytes:
    """RFC 5869 HKDF instantiated with HMAC-SHA3-256."""
    if not salt:
        salt = bytes(32)
    prk = hmac.new(salt, ikm, hashlib.sha3_256).digest()
    okm = bytearray()
    t_prev = b""
    counter = 1
    while len(okm) < length:
        t_prev = hmac.new(prk, t_prev + info + bytes([counter]), hashlib.sha3_256).digest()
        okm.extend(t_prev)
        counter += 1
    return bytes(okm[:length])


def _bits_to_bytes(bits: List[int]) -> bytes:
    if not bits:
        return b""
    padded = list(bits) + [0] * ((8 - len(bits) % 8) % 8)
    out = bytearray()
    for i in range(0, len(padded), 8):
        b = 0
        for bit in padded[i : i + 8]:
            b = (b << 1) | (bit & 1)
        out.append(b)
    return bytes(out)


def run_hybrid_qkd_pqc_session(
    kem_variant: str = "ML-KEM-768",
    dsa_variant: str = "ML-DSA-44",
    distance_km: float = 50.0,
    e91_pairs: int = 2400,
    eavesdrop_rate: float = 0.0,
    pns_attack_active: bool = False,
    tamper_ciphertext: bool = False,
    tamper_signature: bool = False,
    seed: int = 2026,
) -> Dict[str, object]:
    """
    Execute an end-to-end Hybrid QKD + ML-KEM + ML-DSA authenticated session key exchange.
    - Step 1: Decoy-BB84 channel audit + E91 CHSH Bell verification + Cascade + Toeplitz QKD key.
    - Step 2: ML-DSA-44 signs Alice's ML-KEM encapsulation key & QKD session digest (MITM defense).
    - Step 3: Bob verifies ML-DSA signature, runs ML-KEM Encaps; Alice runs ML-KEM Decaps.
    - Step 4: Both parties fuse K_hybrid = HKDF-SHA3-256(K_QKD || K_MLKEM || transcript_hash).
    """
    t0 = time.perf_counter()

    # 1. Optical/Entanglement Physical QKD Layer
    decoy_audit = analyze_decoy_state_bb84(distance_km=distance_km, pns_attack_active=pns_attack_active)
    qkms = run_full_qkms_pipeline(num_pairs=e91_pairs, eavesdrop_rate=eavesdrop_rate, seed=seed)
    qkd_ok = (qkms["status"] == "KEY_DISTILLED_READY") and (not bool(decoy_audit["pns_attack_detected"]))

    # 2. ML-DSA Authentication & ML-KEM Post-Quantum Layer (deterministic from seed)
    seed_root = hashlib.sha3_512(f"hybrid-{seed}-{kem_variant}-{dsa_variant}".encode()).digest()
    dsa_pk, dsa_sk = mldsa_keygen(dsa_variant, seed=seed_root[:32])
    kem_ek, kem_dk = mlkem_keygen(
        kem_variant,
        d_seed=hashlib.sha3_256(seed_root + b"d").digest(),
        z_seed=hashlib.sha3_256(seed_root + b"z").digest(),
    )

    session_nonce = hashlib.sha3_256(seed_root + b"nonce").digest()[:16]
    auth_transcript = kem_ek + session_nonce + f"{distance_km:.1f}:{qkms['status']}".encode("utf-8")
    sig, dsa_attempts = mldsa_sign(dsa_sk, auth_transcript, variant=dsa_variant, context=b"QKD-PQC-Auth")

    # Optional MITM public-key / transcript tampering test
    verify_transcript = auth_transcript if not tamper_signature else (auth_transcript[:-1] + bytes([auth_transcript[-1] ^ 0x01]))
    sig_valid = mldsa_verify(dsa_pk, verify_transcript, sig, variant=dsa_variant, context=b"QKD-PQC-Auth")

    # 3. ML-KEM Encaps / Decaps
    m_seed = hashlib.sha3_256(seed_root + b"m").digest()
    k_kem_bob, ct = mlkem_encaps(kem_ek, variant=kem_variant, m_seed=m_seed)
    ct_wire = bytearray(ct)
    if tamper_ciphertext:
        ct_wire[len(ct_wire) // 3] ^= 0x01
    k_kem_alice = mlkem_decaps(kem_dk, bytes(ct_wire), variant=kem_variant)
    kem_keys_match = hmac.compare_digest(k_kem_alice, k_kem_bob)

    # 4. HKDF-SHA3-256 Hybrid Key Combiner
    qkd_key_bytes = b""
    if qkd_ok and qkms["privacy_amplification"]:
        qkd_key_bytes = _bits_to_bytes(qkms["privacy_amplification"]["final_key_bits"])

    context_info = b"QuantumVista-v4-Hybrid-QKD-MLKEM-HKDF-SHA3-256"
    if qkd_ok and sig_valid:
        k_hybrid_alice = hkdf_sha3_256(qkd_key_bytes + k_kem_alice, session_nonce, context_info, 32)
        k_hybrid_bob = hkdf_sha3_256(qkd_key_bytes + k_kem_bob, session_nonce, context_info, 32)
        hybrid_match = hmac.compare_digest(k_hybrid_alice, k_hybrid_bob)
    else:
        k_hybrid_alice = b""
        k_hybrid_bob = b""
        hybrid_match = False

    if not sig_valid:
        verdict = "ABORTED_MITM_SIGNATURE_INVALID"
    elif not qkd_ok:
        verdict = "ABORTED_QKD_EAVESDROPPING_OR_PNS"
    elif not kem_keys_match:
        verdict = "ABORTED_MLKEM_CIPHERTEXT_TAMPERED"
    else:
        verdict = "HYBRID_KEY_ESTABLISHED"

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "verdict": verdict,
        "session_established": verdict == "HYBRID_KEY_ESTABLISHED",
        "combiner": "RFC-5869 HKDF-SHA3-256(K_QKD || K_MLKEM)",
        "kem_variant": kem_variant,
        "dsa_variant": dsa_variant,
        "qkd_layer": {
            "secure": qkd_ok,
            "e91_status": qkms["status"],
            "chsh_s": qkms["e91_summary"]["chsh_s_value"],
            "qber": qkms["e91_summary"]["qber"],
            "pns_attack_detected": bool(decoy_audit["pns_attack_detected"]),
            "decoy_kbps_at_1ghz": decoy_audit["estimated_kbps_at_1ghz_clock"],
            "distilled_qkd_bits": (
                qkms["privacy_amplification"]["final_secure_length"]
                if qkms["privacy_amplification"]
                else 0
            ),
        },
        "pqc_auth_layer": {
            "signature_valid": sig_valid,
            "rejection_attempts": dsa_attempts,
            "pk_bytes": len(dsa_pk),
            "sig_bytes": len(sig),
        },
        "pqc_kem_layer": {
            "keys_match": kem_keys_match,
            "implicit_rejection_triggered": bool(tamper_ciphertext and not kem_keys_match),
            "ek_bytes": len(kem_ek),
            "ct_bytes": len(ct),
        },
        "hybrid_key_match": hybrid_match,
        "hybrid_key_alice_hex": k_hybrid_alice.hex(),
        "hybrid_key_bob_hex": k_hybrid_bob.hex(),
        "total_elapsed_ms": round(elapsed_ms, 2),
    }


def _surface_code_distance_for_target(
    num_logical_qubits: int,
    num_toffolis: float,
    p_phys: float,
    p_th: float = 0.01,
    target_total_err: float = 0.01,
) -> int:
    """
    Estimate minimum odd Surface Code distance d such that total spacetime logical failure
    probability <= target_total_err:
      P_L_cycle ~ 0.1 * (p_phys / p_th)^((d+1)/2)
      Total logical cycles ~ 10 * num_toffolis (factory + routing budget)
    """
    if p_phys >= p_th:
        return 99  # Below-threshold assumption violated
    ratio = p_phys / p_th
    spacetime_volume = max(1.0, num_logical_qubits * num_toffolis * 2.0)
    per_cycle_budget = target_total_err / spacetime_volume
    # Solve 0.1 * ratio^((d+1)/2) <= per_cycle_budget
    exponent = math.log(max(1e-300, per_cycle_budget / 0.1)) / math.log(ratio)
    d = max(5, int(math.ceil(2.0 * exponent - 1.0)))
    if d % 2 == 0:
        d += 1
    return d


def estimate_quantum_cryptanalysis_resources(
    physical_error_rate: float = 1e-3,
    surface_cycle_us: float = 1.0,
) -> Dict[str, object]:
    """
    Fault-tolerant quantum cryptanalysis resource estimator grounded in:
    - Gidney & Ekera (Quantum 5, 433, 2021): RSA-2048 factoring in ~8 hours with ~20M noisy qubits.
    - Roetteler et al. (ASIACRYPT 2017) & Haner et al. (PQCrypto 2020): Shor ECDLP.
    - Jaques et al. (EUROCRYPT 2020): Grover key-search on AES-128 / AES-256.
    - NIST FIPS 203 / 204 & Core-SVP BKZ lattice hardness for ML-KEM / ML-DSA.
    """
    p_phys = max(1e-5, min(5e-3, physical_error_rate))
    cycle_sec = max(0.05, surface_cycle_us) * 1e-6

    # Calibrated schemes
    schemes = [
        {
            "scheme": "RSA-2048",
            "family": "Classical Asymmetric (Factoring)",
            "quantum_attack": "Shor's Algorithm (Gidney-Ekera 2021)",
            "logical_qubits": 6189,
            "toffoli_count": 2.7e9,
            "toffoli_depth_cycles": 2.88e10,  # ~8 hours at 1 us cycle for d=27
            "quantum_safe": False,
            "hndl_risk": "CRITICAL",
            "notes": "Broken in ~8h on a 20M-qubit 1e-3 fault-tolerant quantum computer.",
        },
        {
            "scheme": "RSA-4096",
            "family": "Classical Asymmetric (Factoring)",
            "quantum_attack": "Shor's Algorithm (Gidney-Ekera scaling)",
            "logical_qubits": 12350,
            "toffoli_count": 2.1e10,
            "toffoli_depth_cycles": 1.65e11,
            "quantum_safe": False,
            "hndl_risk": "CRITICAL",
            "notes": "Polynomial O(n^3) scaling; doubling modulus only ~6x harder for Shor.",
        },
        {
            "scheme": "ECC P-256 (ECDSA/ECDH)",
            "family": "Classical Asymmetric (Discrete Log)",
            "quantum_attack": "Shor ECDLP (Roetteler / Haner)",
            "logical_qubits": 2330,
            "toffoli_count": 1.26e11,
            "toffoli_depth_cycles": 3.2e10,
            "quantum_safe": False,
            "hndl_risk": "CRITICAL",
            "notes": "Requires fewer logical qubits than RSA-2048 despite higher classical strength.",
        },
        {
            "scheme": "AES-128",
            "family": "Symmetric Cipher",
            "quantum_attack": "Grover Search (Jaques et al. 2020)",
            "logical_qubits": 2953,
            "toffoli_count": 1.19e22,  # ~2^73.3 T/Toffoli depth under MAXDEPTH=2^64
            "toffoli_depth_cycles": 1.8e21,
            "quantum_safe": True,
            "hndl_risk": "LOW (Prefer AES-256)",
            "notes": "Quadratic speedup reduces security to ~64-bit sequential depth; practically hard.",
        },
        {
            "scheme": "AES-256",
            "family": "Symmetric Cipher",
            "quantum_attack": "Grover Search (2^128 oracle calls)",
            "logical_qubits": 6681,
            "toffoli_count": 3.4e38,
            "toffoli_depth_cycles": 3.4e38,
            "quantum_safe": True,
            "hndl_risk": "NEGLIGIBLE",
            "notes": "Exceeds thermodynamic energy bounds of the observable universe.",
        },
        {
            "scheme": "ML-KEM-768 (FIPS 203)",
            "family": "Post-Quantum Lattice KEM (M-LWE)",
            "quantum_attack": "Quantum Sieving BKZ (Core-SVP ~2^164)",
            "logical_qubits": 150000,
            "toffoli_count": 1.0e49,
            "toffoli_depth_cycles": 1.0e49,
            "quantum_safe": True,
            "hndl_risk": "QUANTUM-SAFE (NIST Level 3)",
            "notes": "No known polynomial quantum algorithm for Module-LWE.",
        },
        {
            "scheme": "ML-DSA-44 (FIPS 204)",
            "family": "Post-Quantum Lattice Signature (M-LWE/M-SIS)",
            "quantum_attack": "Quantum Sieving BKZ (Core-SVP ~2^123)",
            "logical_qubits": 120000,
            "toffoli_count": 1.0e37,
            "toffoli_depth_cycles": 1.0e37,
            "quantum_safe": True,
            "hndl_risk": "QUANTUM-SAFE (NIST Level 2)",
            "notes": "Protects authentication & software/QKD transcripts against quantum forgery.",
        },
        {
            "scheme": "Hybrid QKD + ML-KEM-768",
            "family": "Information-Theoretic + Lattice Defense-in-Depth",
            "quantum_attack": "No-Cloning Theorem + Bell Inequality + M-LWE",
            "logical_qubits": 0,
            "toffoli_count": float("inf"),
            "toffoli_depth_cycles": float("inf"),
            "quantum_safe": True,
            "hndl_risk": "UNCONDITIONAL + PQC",
            "notes": "QKD key protected by quantum mechanics regardless of future math breakthroughs.",
        },
    ]

    rows: List[Dict[str, object]] = []
    for item in schemes:
        if math.isinf(float(item["toffoli_count"])):
            rows.append(
                {
                    "scheme": item["scheme"],
                    "family": item["family"],
                    "quantum_attack": item["quantum_attack"],
                    "logical_qubits": 0,
                    "code_distance_d": 0,
                    "physical_qubits_millions": None,
                    "estimated_break_hours": None,
                    "log10_toffoli_gates": None,
                    "quantum_safe": True,
                    "hndl_risk": item["hndl_risk"],
                    "notes": item["notes"],
                }
            )
            continue

        lq = int(item["logical_qubits"])
        toff = float(item["toffoli_count"])
        d = _surface_code_distance_for_target(lq, min(toff, 1e30), p_phys)
        # 2 * d^2 physical qubits per logical patch + ~25% routing & magic-state factory overhead
        phys_qubits = int(round(lq * (2 * d * d) * 1.28))
        # Runtime scales linearly with code distance d (relative to d_ref=27) and cycle time
        runtime_sec = float(item["toffoli_depth_cycles"]) * (d / 27.0) * cycle_sec
        runtime_hours = runtime_sec / 3600.0
        rows.append(
            {
                "scheme": item["scheme"],
                "family": item["family"],
                "quantum_attack": item["quantum_attack"],
                "logical_qubits": lq,
                "code_distance_d": d,
                "physical_qubits_millions": round(phys_qubits / 1e6, 2),
                "estimated_break_hours": round(runtime_hours, 2) if runtime_hours < 1e9 else None,
                "estimated_break_years_log10": round(math.log10(max(1e-12, runtime_hours / 8760.0)), 2),
                "log10_toffoli_gates": round(math.log10(toff), 2),
                "quantum_safe": bool(item["quantum_safe"]),
                "hndl_risk": item["hndl_risk"],
                "notes": item["notes"],
            }
        )

    return {
        "assumptions": {
            "physical_gate_error_rate": p_phys,
            "surface_code_threshold": 0.01,
            "surface_code_cycle_us": surface_cycle_us,
            "reference": "Gidney & Ekera (Quantum 5, 433, 2021); Roetteler et al.; Jaques et al.; NIST FIPS 203/204",
        },
        "schemes": rows,
    }
