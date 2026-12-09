"""
QuantumVista Cloud v4.6 Verification Suite:
  1. C++20 Liouville Noisy MPO Tensor Network Simulator (exact 6Q Kraus cross-validation + 24Q scale)
  2. Solovay-Kitaev SU(2) Clifford+T Synthesizer (group commutator exactness + super-exponential decay)
  3. Amy-Maslov-Mosca Phase-Polynomial T-Count Optimizer (T-count savings + 1.000000 unitary equivalence)
  4. In-Process FastAPI Endpoint Verification (/api/v1/algorithms/advanced for mpo_noisy_24q & clifford_t_ftqc)
"""

from __future__ import annotations

import math

import numpy as np

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.dag_compiler.clifford_t_synth import (
    gc_decompose,
    qconj,
    qmul,
    qnorm,
    run_clifford_t_synthesis_benchmark,
    run_phase_polynomial_t_benchmark,
    su2_from_rx,
    su2_from_rz,
    su2_operator_distance,
)
from quantumvista.simulators.cpp_engine import benchmark_mpo_noisy_cpp, run_mpo_noisy_cpp
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_noisy_mpo_exact_6q_and_24q_scale() -> None:
    res = benchmark_mpo_noisy_cpp(num_qubits=24, depth=2, chi_max=16, p_depol_2q=0.015)

    # 1. Machine-precision match vs exact 2^6 x 2^6 C++20 Density Matrix engine
    val = res["exact_6q_validation"]
    assert val["verified_machine_exact"] is True
    assert val["purity_abs_error"] < 1e-10
    assert val["max_z_abs_error"] < 1e-11

    # 2. 24-qubit noisy brickwork beyond exact density-matrix 4 PB wall
    main = res["main_run"]
    assert main["num_qubits"] == 24
    assert abs(main["trace"] - 1.0) < 1e-9
    assert 0.1 < main["purity"] < 0.9
    assert len(main["z_expectations"]) == 24
    assert len(main["zz_correlators"]) == 23
    assert main["elapsed_ms"] < 200.0

    # 3. Monotonic purity decay across noise sweep
    purities = [row["purity"] for row in res["noise_sweep"]]
    assert abs(purities[0] - 1.0) < 1e-6
    for i in range(len(purities) - 1):
        assert purities[i] > purities[i + 1]

    # 4. Pure GHZ 12Q noiseless MPO verifies exact <Z_i Z_{i+1}> = +1.0 and <Z_i> = 0.0
    ghz_ops = [("h", (0,), 0.0)] + [("cx", (q, q + 1), 0.0) for q in range(11)]
    ghz = run_mpo_noisy_cpp(12, ghz_ops, chi_max=16, p_depol_1q=0.0, p_depol_2q=0.0, t1_us=0.0, t2_us=0.0)
    assert abs(ghz["trace"] - 1.0) < 1e-10
    assert abs(ghz["purity"] - 1.0) < 1e-10
    assert np.max(np.abs(ghz["z_expectations"])) < 1e-10
    assert np.min(ghz["zz_correlators"]) > 1.0 - 1e-10


def test_solovay_kitaev_group_commutator_and_synthesis() -> None:
    # Exact closed-form group commutator identity: V W V^dag W^dag == U to machine precision!
    for theta in (0.05, 0.37, 1.13, 2.41):
        u = su2_from_rx(theta)
        v, w = gc_decompose(u)
        comm = qnorm(qmul(qmul(v, w), qmul(qconj(v), qconj(w))))
        assert su2_operator_distance(comm, u) < 1e-12

    for theta in (0.19, 1.57, 2.91):
        u = su2_from_rz(theta)
        v, w = gc_decompose(u)
        comm = qnorm(qmul(qmul(v, w), qmul(qconj(v), qconj(w))))
        assert su2_operator_distance(comm, u) < 1e-12

    # Full Solovay-Kitaev recursive synthesis benchmark
    sk = run_clifford_t_synthesis_benchmark(angle_rad=1.13729, max_depth=3)
    assert sk["base_net_size"] >= 5000
    assert len(sk["levels"]) == 4
    assert sk["final_operator_error"] < 0.005
    assert sk["final_process_fidelity"] > 0.99997
    assert sk["error_reduction_factor"] >= 10.0
    # Monotonic non-increasing error across recursion depth
    errs = [lvl["operator_norm_error"] for lvl in sk["levels"]]
    for i in range(len(errs) - 1):
        assert errs[i + 1] <= errs[i] + 1e-12


def test_phase_polynomial_t_count_optimizer_exact_equivalence() -> None:
    tp = run_phase_polynomial_t_benchmark()
    assert tp["min_unitary_fidelity"] > 1.0 - 1e-10
    assert tp["overall_t_reduction_pct"] >= 35.0
    assert tp["total_t_saved"] >= 16

    by_name = {b["name"]: b for b in tp["benchmarks"]}
    assert by_name["4Q_Double_Toffoli_Carry"]["optimized_t_count"] == 8
    assert by_name["4Q_UCCSD_Pauli_Gadgets"]["optimized_t_count"] == 4
    assert by_name["5Q_Oracle_Toffoli_Block"]["optimized_t_count"] < 20


def test_v46_api_endpoints_inprocess() -> None:
    app = create_cloud_app(database_url="sqlite:///:memory:", start_worker=False)
    client = InProcessCloudClient(app)

    st1, body1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "mpo_noisy_24q", "params": {"num_qubits": 16}})
    assert st1 == 200
    assert body1["exact_6q_validation"]["verified_machine_exact"] is True
    assert body1["main_run"]["num_qubits"] == 16

    st2, body2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "clifford_t_ftqc", "params": {"max_depth": 2}})
    assert st2 == 200
    assert body2["solovay_kitaev"]["final_operator_error"] < 0.02
    assert body2["phase_polynomial_t_opt"]["min_unitary_fidelity"] > 1.0 - 1e-10
