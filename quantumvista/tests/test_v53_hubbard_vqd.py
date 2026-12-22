"""QuantumVista Cloud v5.3 — 12Q Fermi-Hubbard Mott Quench & VQD Excited-State Molecular Spectroscopy Tests."""

from __future__ import annotations

from quantumvista.cloud_api import create_cloud_app
from quantumvista.simulators.cpp_engine import run_fermi_hubbard_12q_mott_quench_cpp
from quantumvista.verticals import run_vqd_excited_states_h2
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_12q_fermi_hubbard_mott_doublon_suppression():
    res = run_fermi_hubbard_12q_mott_quench_cpp()
    assert res["engine"] == "cpp20_openmp_12q_fermi_hubbard_trotter_mott_quench"
    assert res["num_qubits"] == 12
    assert res["hilbert_dim"] == 4096
    # Machine-exact unitarity and U(1)_up x U(1)_dn particle conservation
    assert res["max_unitary_norm_err"] < 1e-11
    assert res["max_n_up_conservation_err"] < 1e-11
    assert res["max_n_dn_conservation_err"] < 1e-11
    # Mott gap at U/t = 10 suppresses doublon creation strongly vs free-fermion metal U/t = 0!
    assert res["mott_doublon_suppression_ratio"] >= 6.5
    assert res["umax_avg_doublon_density"] < 0.04
    assert res["u0_avg_doublon_density"] > 0.15


def test_vqd_excited_states_ab_initio_h2_machine_exact():
    res = run_vqd_excited_states_h2(bond_lengths_angstrom=[0.55, 0.735, 1.45], seed=2026)
    assert res["chemical_accuracy_achieved"] is True
    assert res["max_abs_error_all_states_ha"] < 1e-6
    assert res["max_orthogonality_overlap"] < 1e-8
    eq = res["equilibrium_spectrum"]
    assert abs(eq["vqd_energies_ha"][0] - (-1.137307)) < 1e-4
    assert eq["gap_s0_to_t1_ev"] > 10.0
    assert eq["gap_s0_to_s1_ev"] > eq["gap_s0_to_t1_ev"]


def test_cloud_v53_api_routes(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{tmp_path / 'qv53.db'}", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "fermi_hubbard_12q"})
    assert s1 == 200
    assert b1["mott_doublon_suppression_ratio"] >= 6.5

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "vqd_excited_states"})
    assert s2 == 200
    assert b2["chemical_accuracy_achieved"] is True
