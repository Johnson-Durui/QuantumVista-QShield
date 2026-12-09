"""
QuantumVista Cloud Enterprise v5.6 — Property-Based Physics Invariants,
Reversibility, CPTP Positivity & Adversarial PQC/CLI Stress Suite
=======================================================================
"""

from __future__ import annotations

import math
import random

import numpy as np

from quantumvista.cli import run_doctor_check
from quantumvista.security.ml_dsa import mldsa_keygen, mldsa_sign, mldsa_verify
from quantumvista.security.ml_kem import mlkem_decaps, mlkem_encaps, mlkem_keygen
from quantumvista.simulators.cpp_engine import (
    run_bosonic_gkp_cat_wigner_cpp,
    run_density_matrix_cpp,
    run_fermi_hubbard_12q_mott_quench_cpp,
    run_photonic_boson_sampling_cpp,
    run_statevector_cpp,
    run_tebd_32q_lightcone_cpp,
)
from quantumvista.statevector import QuantumCircuit
from quantumvista.verticals.quantum_pde_fluid import (
    _append_amplitude_encoding_real,
    _append_kinetic_phase_operator,
    _append_qft,
)


def test_doctor_reports_all_cpp20_symbols_healthy() -> None:
    from quantumvista.cli import EXPECTED_CPP20_SYMBOLS

    rep = run_doctor_check()
    assert rep["healthy"] is True
    assert rep["cpp20_source_engines"] == len(EXPECTED_CPP20_SYMBOLS)
    assert rep["exported_kernel_symbols"] == f"{len(EXPECTED_CPP20_SYMBOLS)}/{len(EXPECTED_CPP20_SYMBOLS)}"
    assert rep["missing_symbols"] == []


def test_statevector_unitarity_and_exact_reversibility_25_random_circuits() -> None:
    """Property test: U * U^dagger |0...0> == |0...0> across 25 randomized 6-8Q circuits."""
    rng = random.Random(20261124)
    for trial in range(25):
        n = rng.choice([5, 6, 7, 8])
        qc = QuantumCircuit(n, name=f"rev_{trial}")
        ops_log = []
        for _ in range(24):
            kind = rng.choice(["rx", "ry", "rz", "h", "cx", "cz"])
            q0 = rng.randrange(n)
            if kind in ("rx", "ry", "rz"):
                ang = rng.uniform(-math.pi, math.pi)
                getattr(qc, kind)(ang, q0)
                ops_log.append((kind, q0, ang))
            elif kind == "h":
                qc.h(q0)
                ops_log.append(("h", q0, 0.0))
            else:
                q1 = (q0 + rng.randrange(1, n)) % n
                getattr(qc, kind)(q0, q1)
                ops_log.append((kind, (q0, q1), 0.0))

        # Check forward state norm == 1.0 to machine precision
        fwd = run_statevector_cpp(qc, shots=0)
        norm2 = float(np.sum(fwd["re"] ** 2 + fwd["im"] ** 2))
        assert abs(norm2 - 1.0) < 1e-13

        # Append exact inverse U^dagger
        for kind, target, ang in reversed(ops_log):
            if kind in ("rx", "ry", "rz"):
                getattr(qc, kind)(-ang, target)
            elif kind == "h":
                qc.h(target)
            else:
                getattr(qc, kind)(target[0], target[1])

        back = run_statevector_cpp(qc, shots=0)
        p0 = float(back["re"][0] ** 2 + back["im"][0] ** 2)
        assert abs(p0 - 1.0) < 1e-12


def test_qft_spectral_pde_exact_time_reversibility() -> None:
    """Evolving forward by +t and backward by -t with gate-level QFT kinetic propagator recovers psi(0) to <1e-13."""
    n = 6
    x = np.linspace(0.0, 2.0 * math.pi, 1 << n, endpoint=False)
    psi0 = np.exp(-0.5 * ((x - math.pi) / 0.5) ** 2)
    psi0 /= np.linalg.norm(psi0)

    qc = QuantumCircuit(n, name="qft_reversible_check")
    _append_amplitude_encoding_real(qc, psi0)
    _append_qft(qc, inverse=False)
    _append_kinetic_phase_operator(qc, alpha=0.45)
    _append_qft(qc, inverse=True)
    # Reverse evolution (-0.45)
    _append_qft(qc, inverse=False)
    _append_kinetic_phase_operator(qc, alpha=-0.45)
    _append_qft(qc, inverse=True)

    res = run_statevector_cpp(qc, shots=0)
    psi_back = res["re"] + 1j * res["im"]
    fidelity = float(abs(np.vdot(psi0, psi_back)) ** 2)
    assert fidelity > 0.999999999999


def test_kraus_density_matrix_cptp_trace_and_purity_bounds() -> None:
    """Verify Tr(rho)=1, 1/2^n <= Tr(rho^2) <= 1, S_vN >= 0 across noise sweep."""
    qc = QuantumCircuit(5, name="cptp_check").h(0)
    for q in range(4):
        qc.cx(q, q + 1)
    for p2 in (0.0, 0.005, 0.02, 0.06):
        res = run_density_matrix_cpp(qc, p_depol_1q=p2 * 0.1, p_depol_2q=p2, t1_us=100.0, t2_us=70.0)
        assert abs(res["trace"] - 1.0) < 1e-12
        assert (1.0 / 32.0) - 1e-9 <= res["purity"] <= 1.0 + 1e-9
        assert res["von_neumann_entropy_bits"] >= -1e-9


def test_boson_sampling_fock_conservation_across_5_haar_seeds() -> None:
    for sd in (101, 202, 303, 404, 505):
        res = run_photonic_boson_sampling_cpp(max_perm_n=12, seed=sd)
        assert res["permanent_verified"] is True
        assert res["boson_prob_sum_err"] < 1e-13
        assert res["glynn_vs_ryser_n10_rel_err"] < 1e-12


def test_bosonic_wigner_norm_and_hubbard_tebd_conservation_invariants() -> None:
    for mode, pv in (("gkp_zero", 0.32), ("gkp_plus", 0.32), ("kerr_cat_4", 2.0)):
        w = run_bosonic_gkp_cat_wigner_cpp(state_mode=mode, param_val=pv, grid_n=45, qp_limit=7.0)
        assert abs(w["wigner_integral_norm"] - 1.0) < 0.02
        assert w["non_classical_negativity_verified"] is True

    hub = run_fermi_hubbard_12q_mott_quench_cpp(u_over_t_values=(0.0, 8.0), num_time_steps=16, max_time=2.0)
    assert hub["max_unitary_norm_err"] < 1e-11
    assert hub["max_n_up_conservation_err"] < 1e-11
    assert hub["max_n_dn_conservation_err"] < 1e-11

    tebd = run_tebd_32q_lightcone_cpp(num_qubits=24, num_steps=20)
    assert tebd["magnetization_conservation_err"] < 1e-12


def test_adversarial_pqc_fuzz_tamper_rejection() -> None:
    """Fuzz 20 random ciphertext byte flips on ML-KEM-768 and 10 signature/message flips on ML-DSA-44."""
    rng = random.Random(2026)
    ek, dk = mlkem_keygen("ML-KEM-768")
    ss_valid, ct = mlkem_encaps(ek, "ML-KEM-768")
    assert mlkem_decaps(dk, ct, "ML-KEM-768") == ss_valid
    for _ in range(20):
        pos = rng.randrange(len(ct))
        tampered = bytearray(ct)
        tampered[pos] ^= rng.randint(1, 255)
        ss_bad = mlkem_decaps(dk, bytes(tampered), "ML-KEM-768")
        assert len(ss_bad) == 32
        assert ss_bad != ss_valid

    pk, sk = mldsa_keygen("ML-DSA-44")
    msg = b"QuantumVista-v5.6-Fuzz-Verification-Receipt"
    sig, _ = mldsa_sign(sk, msg, "ML-DSA-44")
    assert mldsa_verify(pk, msg, sig, "ML-DSA-44") is True
    for _ in range(10):
        pos = rng.randrange(len(msg))
        bad_msg = bytearray(msg)
        bad_msg[pos] ^= 0x01
        assert mldsa_verify(pk, bytes(bad_msg), sig, "ML-DSA-44") is False


def _assert_finite_json(obj) -> None:
    if isinstance(obj, float):
        assert math.isfinite(obj), f"Non-finite float detected: {obj}"
    elif isinstance(obj, dict):
        for v in obj.values():
            _assert_finite_json(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _assert_finite_json(v)


def test_v60_openapi_schema_and_zero_nan_across_new_engines(tmp_path) -> None:
    from quantumvista.cloud_api.app import create_cloud_app
    from quantumvista.simulators.cpp_engine import (
        run_2d_ising_4x4_phase_transition_cpp,
        run_lih_8q_uccsd_pes_cpp,
        run_quantum_annealing_cd_12q_cpp,
        run_soft_iq_llr_qec_decoder_cpp,
    )

    app = create_cloud_app(database_url=f"sqlite:///{(tmp_path / 'openapi_qv60.db').as_posix()}", start_worker=False)
    schema = app.openapi()
    assert schema["info"]["version"] == "9.0.0"
    assert len(schema["paths"]) >= 45

    for payload in (
        run_2d_ising_4x4_phase_transition_cpp(max_krylov=28),
        run_lih_8q_uccsd_pes_cpp(max_iters=160),
        run_soft_iq_llr_qec_decoder_cpp(p_data_per_round=0.015, trials_per_point=6000, seed=2026),
        run_quantum_annealing_cd_12q_cpp(),
    ):
        _assert_finite_json(payload)


def test_soft_iq_llr_parameter_sweep_invariants() -> None:
    from quantumvista.simulators.cpp_engine import run_soft_iq_llr_qec_decoder_cpp

    for p_data in (0.010, 0.015, 0.025):
        res = run_soft_iq_llr_qec_decoder_cpp(p_data_per_round=p_data, trials_per_point=8000, seed=777)
        _assert_finite_json(res)
        assert res["kpis"]["snr_1p8_ler_soft"] < res["kpis"]["snr_1p8_ler_hard"]
        assert res["kpis"]["peak_suppression_factor"] > 1.4
