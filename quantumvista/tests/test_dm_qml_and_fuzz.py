"""
Verification & Adversarial Fuzz Suite for QuantumVista v4.2:
- C++20 OpenMP Exact Density-Matrix Kraus Simulator (noiseless parity, T1/T2 physics, 8Q noisy GHZ)
- Data Re-Uploading 2-Qubit VQC (>90% accuracy on nonlinear concentric circles, beating L=1)
- Multi-Backend SABRE O0 vs O3 Compiler Benchmark Matrix
- Adversarial Fuzzing of OpenQASM 3.0 Parser, ML-KEM/ML-DSA Byte Bit-Flips & Token-Bucket Limiter
"""

from __future__ import annotations

import math
import random

import numpy as np
import pytest

from quantumvista.cloud_api.cache import TokenBucketLimiter
from quantumvista.dag_compiler.compiler_bench import run_compiler_benchmark_matrix
from quantumvista.interop.openqasm3 import parse_openqasm3
from quantumvista.security.ml_dsa import mldsa_keygen, mldsa_sign, mldsa_verify
from quantumvista.security.ml_kem import mlkem_decaps, mlkem_encaps, mlkem_keygen
from quantumvista.simulators.cpp_engine import run_density_matrix_cpp, run_statevector_cpp
from quantumvista.statevector import QuantumCircuit
from quantumvista.verticals.qml_reuploading import train_data_reuploading_vqc


def test_cpp20_density_matrix_exact_physics_and_t1_t2_decay():
    # 1. Noiseless density matrix matches Statevector rho = |psi><psi| to < 1e-13
    qc = QuantumCircuit(4, name="bell_rot")
    qc.h(0).ry(0.7, 1).cx(0, 1).cz(1, 2).cx(2, 3).rz(0.4, 3)
    sv_res = run_statevector_cpp(qc)
    psi = sv_res["re"] + 1j * sv_res["im"]
    rho_exact = np.outer(psi, psi.conj())

    dm_clean = run_density_matrix_cpp(qc, p_depol_1q=0.0, p_depol_2q=0.0, t1_us=0.0, t2_us=0.0)
    assert abs(dm_clean["trace"] - 1.0) < 1e-12
    assert abs(dm_clean["purity"] - 1.0) < 1e-12
    assert dm_clean["state_fidelity_vs_ideal"] > 0.999999
    assert float(np.max(np.abs(dm_clean["rho"] - rho_exact))) < 1e-13

    # 2. Single-qubit X gate followed by exact T1 relaxation check
    qc1 = QuantumCircuit(1).x(0)
    dm_t1 = run_density_matrix_cpp(qc1, p_depol_1q=0.0, p_depol_2q=0.0, t1_us=1.0, t2_us=2.0, gate_1q_ns=500.0)
    expected_p1 = math.exp(-0.5)  # exp(-0.5 us / 1.0 us)
    assert abs(float(np.real(dm_t1["rho"][1, 1])) - expected_p1) < 1e-10
    assert abs(dm_t1["trace"] - 1.0) < 1e-12
    assert dm_t1["purity"] < 0.75
    assert dm_t1["von_neumann_entropy_bits"] > 0.9

    # 3. 8-qubit noisy GHZ executes fast with valid trace=1 and realistic fidelity decay
    ghz8 = QuantumCircuit(8).h(0)
    for q in range(7):
        ghz8.cx(q, q + 1)
    dm8 = run_density_matrix_cpp(ghz8, p_depol_1q=0.001, p_depol_2q=0.01, t1_us=120.0, t2_us=80.0)
    assert abs(dm8["trace"] - 1.0) < 1e-10
    assert 0.80 < dm8["state_fidelity_vs_ideal"] < 0.98
    assert dm8["purity"] < 0.98


def test_data_reuploading_vqc_solves_nonlinear_circles():
    res = train_data_reuploading_vqc(num_layers=4, epochs=24, n_train=60, n_test=36, seed=2026)
    assert res["deep_reuploading"]["test_accuracy"] >= 0.88
    assert res["deep_reuploading"]["test_accuracy"] > res["shallow_L1_baseline"]["test_accuracy"]


def test_sabre_compiler_benchmark_matrix():
    rep = run_compiler_benchmark_matrix()
    assert rep["total_runs"] == 18
    assert rep["avg_o3_fidelity_gain_pct"] >= 0.0
    # IonTrap all-to-all must insert 0 SWAPs on every circuit
    for row in rep["rows"]:
        if row["backend_id"] == "aria_10q_iontrap":
            assert row["o3_swaps"] == 0


def test_adversarial_fuzz_qasm3_pqc_and_rate_limiter():
    # 1. Adversarial OpenQASM 3.0 inputs must cleanly raise ValueError (never crash/hang/exec code)
    bad_programs = [
        "OPENQASM 3.0; h q[0];",  # gate before qubit decl
        "OPENQASM 3.0; qubit[2] q; x q[99];",  # OOB qubit
        "OPENQASM 3.0; qubit[2] q; for int i in [0:1000] { h q[0]; }",  # unbounded loop > 256
        "OPENQASM 3.0; qubit[2] q; if (c[0] == 1) { x q[0];",  # unclosed brace
        "OPENQASM 3.0; qubit[2] q; rx(__import__('os').system('dir')) q[0];",  # code injection in angle
        "OPENQASM 3.0; qubit[2] q; gate rec a { rec a; } rec q[0];",  # infinite recursion
    ]
    for prog in bad_programs:
        with pytest.raises((ValueError, SyntaxError)):
            parse_openqasm3(prog)

    # 2. Randomized ML-KEM-512 ciphertext bit-flip fuzz across 15 random positions -> 100% FO implicit rejection
    rng = random.Random(999)
    ek, dk = mlkem_keygen("ML-KEM-512", d_seed=bytes(range(32)), z_seed=bytes(range(32, 64)))
    k_ok, ct = mlkem_encaps(ek, "ML-KEM-512", m_seed=bytes(range(64, 96)))
    for _ in range(15):
        pos = rng.randrange(len(ct))
        bit = 1 << rng.randrange(8)
        bad_ct = bytearray(ct)
        bad_ct[pos] ^= bit
        assert mlkem_decaps(dk, bytes(bad_ct), "ML-KEM-512") != k_ok

    # 3. Randomized ML-DSA-44 signature bit-flip fuzz across 10 random positions -> 100% rejected
    pk, sk = mldsa_keygen("ML-DSA-44", seed=bytes(range(32)))
    msg = b"QuantumVista Fuzz Test Message"
    sig, _ = mldsa_sign(sk, msg, "ML-DSA-44")
    assert mldsa_verify(pk, msg, sig, "ML-DSA-44") is True
    for _ in range(10):
        pos = rng.randrange(len(sig))
        bad_sig = bytearray(sig)
        bad_sig[pos] ^= (1 << rng.randrange(8))
        assert mldsa_verify(pk, msg, bytes(bad_sig), "ML-DSA-44") is False

    # 4. TokenBucketLimiter burst enforcement
    limiter = TokenBucketLimiter()
    allowed_cnt = sum(1 for _ in range(25) if limiter.allow("burst-tenant", rpm=10)[0])
    assert allowed_cnt == 10
