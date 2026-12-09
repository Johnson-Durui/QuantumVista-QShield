"""QuantumVista Cloud v5.2 — Neutral-Atom Rydberg Blockade UD-MIS & ZX-Calculus Optimizer Tests."""

from __future__ import annotations

from quantumvista.cloud_api import create_cloud_app
from quantumvista.dag_compiler import run_zx_calculus_benchmark_suite
from quantumvista.simulators.cpp_engine import run_rydberg_neutral_atom_udmis_cpp
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_neutral_atom_rydberg_blockade_udmis_and_z2():
    res = run_rydberg_neutral_atom_udmis_cpp(total_t_us=3.8, omega_max_rad_us=11.5)
    assert res["engine"] == "cpp20_openmp_neutral_atom_rydberg_blockade_udmis"

    ud = res["udmis_10atom"]
    assert ud["num_atoms"] == 10
    assert ud["unitary_norm_err"] < 1e-10
    assert ud["exact_mis_size"] == 4
    # Hard Rydberg blockade suppresses adjacent double-excitations to < 1%!
    assert ud["valid_independent_set_prob"] > 0.99
    assert ud["blockade_violation_prob"] < 0.01
    assert ud["exact_mis_ground_prob"] > 0.80
    assert ud["approximation_ratio"] > 0.95

    z2 = res["z2_phase_transition_9atom"]
    assert z2["peak_z2_order"] > 0.80
    assert z2["peak_z2_crystal_prob"] > 0.75
    assert z2["max_nn_blockade_leakage"] < 0.01
    # Disordered phase (negative detuning) has near-zero Z2 order, ordered phase (positive detuning) spikes!
    assert z2["z2_staggered_order"][0] < 0.10
    assert z2["z2_staggered_order"][-1] > 0.75


def test_zx_calculus_graphical_optimizer_exact_unitary():
    res = run_zx_calculus_benchmark_suite()
    assert res["all_unitaries_verified_exact"] is True
    assert res["overall_gate_reduction_pct"] > 50.0
    assert res["overall_2q_reduction_pct"] > 50.0
    assert res["overall_t_reduction_pct"] > 50.0
    for b in res["benchmarks"].values():
        assert b["verified_exact"] is True
        assert b["verified_exact_unitary_fidelity"] >= 1.0 - 1e-10
        assert b["zx_spiders_after"] < b["zx_spiders_before"]


def test_cloud_v52_api_routes(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{tmp_path / 'qv52.db'}", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "rydberg_neutral_atom"})
    assert s1 == 200
    assert b1["udmis_10atom"]["exact_mis_ground_prob"] > 0.80

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "zx_calculus_opt"})
    assert s2 == 200
    assert b2["all_unitaries_verified_exact"] is True
