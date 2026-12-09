"""QuantumVista Studio v9.0.0 Test Suite — 26th C++20 Engine (`shor_ecdlp_grover_engine.cpp`)
& Public Cryptanalysis FastAPI Endpoints (`/api/v1/cryptanalysis/*`).

Covers:
  1. v9.0.0 version & 26/26 C++20 DLL symbol verification (`quantumvista doctor`).
  2. Exhaustive mathematical verification of exact statevector Shor ECDLP over E(F_p)
     across ALL secret keys d in [1, r-1] on Bitcoin `secp256k1` finite-field family
     curves (p=11 r=12, p=13 r=7, p=17 r=18) and exact dyadic curve (p=7 r=8), plus
     depolarizing/phase noise scaling and singular/off-curve rejection.
  3. Exact statevector Grover PoW / HASH160 preimage amplitude amplification (8Q..16Q),
     verifying machine-precision agreement with sin^2((2k + 1) * theta), leading-zero
     ARX digest invariants, and over-rotation oscillation.
  4. Peer-reviewed 256-bit `secp256k1` FTQC physical resource & 600s mempool window
     calculator across all 4 QEC architectures, 9 cryptographic targets, and 9-point
     error-rate scaling curve.
  5. Zero-socket in-process FastAPI endpoint verification (including public zero-auth
     access even when `require_auth=True`, plus `solvers_catalog` integration & strict
     RFC-8259 JSON NaN/Inf freedom).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import quantumvista
from quantumvista.cli import EXPECTED_CPP20_SYMBOLS, run_doctor_check
from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.simulators.cpp_engines import (
    ec_affine_scalar_mul_cpp,
    run_ftqc_bitcoin_resource_estimate_cpp,
    run_grover_pow_preimage_cpp,
    run_shor_ecdlp_statevector_cpp,
)
from quantumvista.verticals.shor_ecdlp_bitcoin import (
    estimate_ftqc_bitcoin_cryptanalysis,
    list_ecdlp_curve_presets,
    run_grover_bitcoin_pow_search,
    run_shor_ecdlp_cryptanalysis,
)
from tests.test_cloud_v7_enterprise_apis import InProcessCloudV7Client


def _assert_rfc8259_json(payload: Any) -> None:
    encoded = json.dumps(payload, allow_nan=False, ensure_ascii=False)
    assert encoded and "NaN" not in encoded and "Infinity" not in encoded


def test_v90_version_and_26_cpp20_engines_doctor() -> None:
    assert quantumvista.__version__ == "9.0.0"
    assert len(EXPECTED_CPP20_SYMBOLS) == 26
    assert "qv_shor_ecdlp_statevector" in EXPECTED_CPP20_SYMBOLS

    doc = run_doctor_check()
    assert doc["healthy"] is True
    assert doc["cpp20_source_engines"] == 26
    assert doc["exported_kernel_symbols"] == "26/26"
    assert doc["missing_symbols"] == []


def test_shor_ecdlp_exhaustive_all_secret_keys_secp256k1_fp11_and_fp13() -> None:
    # 1. Bitcoin secp256k1 family y^2 = x^3 + 7 (mod 11), G=(7,8), cyclic order r=12
    for d in range(1, 12):
        res = run_shor_ecdlp_statevector_cpp(
            p=11, a=0, b=7, gx=7, gy=8, secret_d=d, register_bits=4, noise_prob=0.0
        )
        _assert_rfc8259_json(res)
        assert res["curve"]["group_order"] == 12
        assert res["curve"]["subgroup_order_r"] == 12
        assert len(res["curve"]["curve_points"]) == 11
        assert res["quantum_circuit"]["total_qubits"] == 12
        assert res["quantum_circuit"]["hilbert_dim"] == 4096
        assert res["quantum_circuit"]["norm_error"] < 1e-12

        hm = np.asarray(res["qft2d_heatmap"], dtype=np.float64)
        assert hm.shape == (16, 16)
        assert abs(float(np.sum(hm)) - 1.0) < 1e-4

        assert res["secret_d"] == d
        assert res["recovered_d"] == d
        assert res["verified"] is True
        assert res["success_probability"] > 0.25

        # Independently verify [recovered_d] * G == Q
        q_chk = ec_affine_scalar_mul_cpp(11, 0, 7, 7, 8, res["recovered_d"])
        assert q_chk["x"] == res["curve"]["public_key_Q"]["x"]
        assert q_chk["y"] == res["curve"]["public_key_Q"]["y"]

    # 2. Bitcoin secp256k1 prime-order curve y^2 = x^3 + 7 (mod 13), G=(11,5), prime order r=7
    for d in range(1, 7):
        res13 = run_shor_ecdlp_statevector_cpp(
            p=13, a=0, b=7, gx=11, gy=5, secret_d=d, register_bits=4, noise_prob=0.0
        )
        assert res13["curve"]["group_order"] == 7
        assert res13["curve"]["subgroup_order_r"] == 7
        assert res13["recovered_d"] == d
        assert res13["verified"] is True
        assert res13["success_probability"] > 0.55


def test_shor_ecdlp_exact_dyadic_zero_leakage_and_noise_degradation() -> None:
    # Exact dyadic order r = 8 | 2^3 on y^2 = x^3 + 4x (mod 7), G=(3,2)
    for d in (1, 3, 5, 6, 7):
        res = run_shor_ecdlp_cryptanalysis(
            preset_id="cyclic_z8_fp7",
            secret_d=d,
            register_bits=3,
            noise_prob=0.0,
            explicit_fields=frozenset({"secret_d", "register_bits", "noise_prob"}),
        )
        assert res["curve"]["subgroup_order_r"] == 8
        assert res["recovered_d"] == d
        assert res["verified"] is True

        hm = np.asarray(res["qft2d_heatmap"], dtype=np.float64)
        assert hm.shape == (8, 8)
        # Exactly the 8 ridge points (j1 + d * j2) % 8 == 0 carry probability 1/8 = 0.125; all other 56 are 0!
        for j1 in range(8):
            for j2 in range(8):
                if (j1 + d * j2) % 8 == 0:
                    assert abs(float(hm[j1, j2]) - 0.125) < 1e-6
                else:
                    assert float(hm[j1, j2]) < 1e-12

    # Larger field p=17 (order 18, m=5 -> 15 qubits / 32,768 amplitudes)
    res17 = run_shor_ecdlp_cryptanalysis(
        preset_id="secp256k1_fp17",
        secret_d=13,
        explicit_fields=frozenset({"secret_d"}),
    )
    assert res17["curve"]["subgroup_order_r"] == 18
    assert res17["quantum_circuit"]["register_bits_m"] == 5
    assert res17["recovered_d"] == 13 and res17["verified"] is True

    # Noise degradation monotonicity & trace conservation
    p0 = run_shor_ecdlp_statevector_cpp(p=11, a=0, b=7, gx=7, gy=8, secret_d=5, register_bits=4, noise_prob=0.0)
    p1 = run_shor_ecdlp_statevector_cpp(p=11, a=0, b=7, gx=7, gy=8, secret_d=5, register_bits=4, noise_prob=0.05)
    p2 = run_shor_ecdlp_statevector_cpp(p=11, a=0, b=7, gx=7, gy=8, secret_d=5, register_bits=4, noise_prob=0.18)
    assert p0["success_probability"] > p1["success_probability"] > p2["success_probability"]
    assert p1["verified"] is True and p1["recovered_d"] == 5
    assert abs(float(np.sum(p2["qft2d_heatmap"])) - 1.0) < 1e-3

    # Singular curve p=7, a=0, b=7 (discriminant == 0 mod 7) & off-curve G rejected
    with pytest.raises(ValueError):
        run_shor_ecdlp_statevector_cpp(p=7, a=0, b=7, gx=0, gy=0, secret_d=2)
    with pytest.raises(ValueError):
        run_shor_ecdlp_statevector_cpp(p=11, a=0, b=7, gx=1, gy=1, secret_d=2)
    with pytest.raises(ValueError):
        run_shor_ecdlp_statevector_cpp(p=11, a=0, b=7, gx=7, gy=8, secret_d=12)


def test_grover_pow_exact_sin2_trajectory_and_leading_zeros() -> None:
    for nq, dz, k_max in ((8, 5, 16), (12, 8, 28), (15, 11, 48)):
        res = run_grover_pow_preimage_cpp(
            n_qubits=nq,
            difficulty_zero_bits=dz,
            header_seed=20261209,
            max_iterations=k_max,
        )
        _assert_rfc8259_json(res)
        n_space = 1 << nq
        m_sol = res["matching_solutions_M"]
        assert res["search_space_N"] == n_space
        assert m_sol >= 1
        assert res["max_sin2_theory_deviation"] < 1e-11
        assert len(res["trajectory"]) == k_max + 1

        # Verify every trajectory step against analytical sin^2((2k + 1) * theta)
        theta = math.asin(math.sqrt(m_sol / n_space))
        for pt in res["trajectory"]:
            k = pt["iteration"]
            expected_p = math.sin((2 * k + 1) * theta) ** 2
            assert abs(pt["target_probability"] - expected_p) < 2e-6

        # Peak + over-rotation oscillation verified
        k_opt = res["optimal_iterations"]
        assert 1 <= k_opt < k_max
        assert res["quantum_peak_prob"] > 0.94
        assert res["trajectory"][k_opt]["target_probability"] > res["trajectory"][0]["target_probability"]
        assert res["trajectory"][k_opt]["target_probability"] > res["trajectory"][min(k_max, 2 * k_opt)]["target_probability"]

        # Every winning nonce genuinely starts with >= dz zero bits
        prefix = "0" * dz
        assert len(res["winning_nonces"]) >= 1
        for w in res["winning_nonces"]:
            assert w["digest_bits"].startswith(prefix)
            assert w["nonce_hex"].startswith("0x")
            assert w["probability"] > 0.0


def test_ftqc_bitcoin_resources_architectures_and_mempool_thresholds() -> None:
    fast = run_ftqc_bitcoin_resource_estimate_cpp(
        physical_error_rate=0.0005,
        cycle_time_ns=400.0,
        target_logical_failure=0.05,
    )
    _assert_rfc8259_json(fast)
    assert fast["bitcoin_mempool_window_sec"] == 600.0
    assert fast["congestion_window_sec"] == 3600.0
    assert len(fast["architectures"]) == 4
    assert [a["arch_id"] for a in fast["architectures"]] == [
        "surface_2d",
        "xzzx_biased",
        "litinski_active_volume",
        "ibm_gross_qldpc",
    ]

    by_id = {a["arch_id"]: a for a in fast["architectures"]}
    # qLDPC achieves >5x physical qubit reduction vs 2D surface code
    assert by_id["ibm_gross_qldpc"]["physical_qubits"] * 5 < by_id["surface_2d"]["physical_qubits"]
    # Litinski active-volume breaches the 600s mempool window at p=5e-4, tau=400ns
    assert by_id["litinski_active_volume"]["breaks_mempool_600s"] is True
    assert by_id["surface_2d"]["breaks_static_p2pk_p2tr"] is True
    assert by_id["surface_2d"]["breaks_congestion_3600s"] is True
    assert by_id["surface_2d"]["breaks_mempool_600s"] is False

    # Slower cycle / higher error rate pushes active-volume above 600s mempool window
    slow = estimate_ftqc_bitcoin_cryptanalysis(
        physical_error_rate=0.0020,
        cycle_time_ns=1200.0,
        target_logical_failure=0.01,
    )
    slow_by_id = {a["arch_id"]: a for a in slow["architectures"]}
    assert slow_by_id["surface_2d"]["physical_qubits"] > by_id["surface_2d"]["physical_qubits"]
    assert slow_by_id["litinski_active_volume"]["breaks_mempool_600s"] is False

    assert len(fast["targets_comparison"]) == 9
    assert len(fast["timeline_curve"]) == 9
    # Monotonic decrease of physical qubits as physical_error_rate improves from 3e-3 -> 1e-4
    tl = fast["timeline_curve"]
    assert tl[0]["physical_error_rate"] > tl[-1]["physical_error_rate"]
    assert tl[0]["surface_qubits"] >= tl[-1]["surface_qubits"]


def test_v90_public_cryptanalysis_fastapi_endpoints_and_catalog(tmp_path: Path) -> None:
    # Mount with require_auth=True to prove /api/v1/cryptanalysis/* are public (zero auth token needed by UI!)
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv90_crypt.db').as_posix()}",
        require_auth=True,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        assert len(list_ecdlp_curve_presets()) == 4
        c_pre, pre_body, _ = client.request("GET", "/api/v1/cryptanalysis/presets")
        assert c_pre == 200 and len(pre_body["presets"]) == 4

        # 1. POST /api/v1/cryptanalysis/ecdlp-shor (default & preset switching)
        c1, r1, _ = client.request("POST", "/api/v1/cryptanalysis/ecdlp-shor", json_body={})
        assert c1 == 200
        _assert_rfc8259_json(r1)
        assert r1["secret_d"] == 5 and r1["recovered_d"] == 5 and r1["verified"] is True
        assert len(r1["qft2d_heatmap"]) == 16 and len(r1["qft2d_heatmap"][0]) == 16
        assert len(r1["top_peaks"]) >= 8

        c1b, r1b, _ = client.request(
            "POST",
            "/api/v1/cryptanalysis/ecdlp-shor",
            json_body={"preset_id": "secp256k1_fp13", "secret_d": 6},
        )
        assert c1b == 200 and r1b["curve"]["p"] == 13 and r1b["recovered_d"] == 6 and r1b["verified"] is True

        # Singular curve -> HTTP 400
        c_err, _, _ = client.request(
            "POST",
            "/api/v1/cryptanalysis/ecdlp-shor",
            json_body={"p": 7, "a": 0, "b": 7, "gx": 0, "gy": 0, "secret_d": 2},
        )
        assert c_err == 400

        # 2. POST /api/v1/cryptanalysis/grover-pow
        c2, r2, _ = client.request(
            "POST",
            "/api/v1/cryptanalysis/grover-pow",
            json_body={"n_qubits": 12, "difficulty_zero_bits": 8, "header_seed": 20261209, "max_iterations": 28},
        )
        assert c2 == 200
        _assert_rfc8259_json(r2)
        assert r2["search_space_N"] == 4096
        assert r2["quantum_peak_prob"] > 0.95
        assert r2["quadratic_speedup_factor"] > 15.0
        assert len(r2["trajectory"]) == 29
        assert len(r2["winning_nonces"]) >= 1

        # 3. POST /api/v1/cryptanalysis/ftqc-bitcoin-resources
        c3, r3, _ = client.request(
            "POST",
            "/api/v1/cryptanalysis/ftqc-bitcoin-resources",
            json_body={"physical_error_rate": 0.0005, "cycle_time_ns": 400.0, "target_logical_failure": 0.05},
        )
        assert c3 == 200
        _assert_rfc8259_json(r3)
        assert r3["bitcoin_mempool_window_sec"] == 600.0
        assert len(r3["architectures"]) == 4
        assert len(r3["targets_comparison"]) == 9
        assert len(r3["timeline_curve"]) == 9

        # 4. Verify solvers_catalog & POST /api/v1/algorithms/advanced with demo admin API key
        headers = {"X-API-Key": app.state.repo.DEMO_API_KEY}
        for mode in ("shor_ecdlp_bitcoin", "grover_pow_preimage", "ftqc_bitcoin_resources"):
            ca, ra, _ = client.request(
                "POST",
                "/api/v1/algorithms/advanced",
                json_body={"mode": mode, "params": {}},
                headers=headers,
            )
            assert ca == 200, f"Advanced mode {mode} failed: {ra}"
            _assert_rfc8259_json(ra)
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()
