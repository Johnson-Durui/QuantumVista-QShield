"""
QuantumVista Cloud v4.5 — Heteronuclear HeH+ Lowdin SCF + UCCSD, QSP/QSVT Polynomial Synthesis
                          & C++20 OpenMP Parameter-Shift VQE (8Q TFIM) Verification Suite
==============================================================================================
"""

from __future__ import annotations

import numpy as np

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.simulators.cpp_engine import run_vqa_vqe_adam_cpp
from quantumvista.verticals import (
    compute_heh_plus_sto3g_scf_and_pes,
    pauli_hamiltonian_to_matrix,
    run_qsvt_hamiltonian_and_matrix_demo,
)
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_ab_initio_heh_plus_lowdin_scf_matches_szabo_ostlund_and_fci() -> None:
    # Szabo & Ostlund Table 3.12 benchmark at R = 1.4632 Bohr = 0.77429 A -> E_RHF ~= -2.86066 Ha!
    res = compute_heh_plus_sto3g_scf_and_pes(bond_lengths=(0.55, 0.7743, 1.10, 1.60, 2.40))
    eq = next(pt for pt in res["curve"] if abs(pt["bond_length_angstrom"] - 0.774) < 0.005)
    assert abs(eq["rhf_energy_ha"] - (-2.86066)) < 0.002, f"Expected Szabo-Ostlund -2.86066 Ha, got {eq['rhf_energy_ha']}"
    assert eq["scf_iterations"] >= 3
    assert res["chemical_accuracy_everywhere"] is True
    assert res["max_vqe_error_mha"] < 0.05


def test_qsp_and_qsvt_exact_matrix_cosine_transformation() -> None:
    res = run_qsvt_hamiltonian_and_matrix_demo(tau=2.0, degree=10)
    assert res["qsp_synthesis"]["max_abs_error"] < 5e-4
    assert res["matrix_4x4_qsvt"]["verified"] is True
    assert res["matrix_4x4_qsvt"]["frobenius_error"] < 5e-4


def test_cpp20_openmp_vqa_parameter_shift_adam_8q_tfim() -> None:
    # 8-qubit Transverse-Field Ising Model: H = -sum Z_i Z_{i+1} - 0.8 * sum X_i
    n = 8
    ham = {}
    for i in range(n - 1):
        s = ["I"] * n; s[i] = "Z"; s[i + 1] = "Z"
        ham["".join(s)] = -1.0
    for i in range(n):
        s = ["I"] * n; s[i] = "X"
        ham["".join(s)] = -0.8

    # Exact diagonalization ground energy
    h_mat = pauli_hamiltonian_to_matrix(ham)
    exact_e0 = float(np.linalg.eigvalsh(h_mat)[0])

    vqe = run_vqa_vqe_adam_cpp(n, ham, num_layers=3, use_rz=False, learning_rate=0.10, max_iters=110, seed=2026)
    rel_err = abs(vqe["optimized_energy"] - exact_e0) / abs(exact_e0)
    assert rel_err < 0.015, f"8Q TFIM VQE energy {vqe['optimized_energy']} vs exact {exact_e0} (rel_err={rel_err:.4f})"
    assert vqe["circuits_per_sec"] > 5000


def test_v45_inprocess_api_endpoints(tmp_path) -> None:
    app = create_cloud_app(database_url=f"sqlite:///{(tmp_path / 'qv45.db').as_posix()}")
    client = InProcessCloudClient(app)

    for mode in ("heh_plus_scf_pes", "qsp_qsvt", "cpp20_vqe_tfim"):
        st, body = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": mode})
        assert st == 200, f"Mode {mode} failed: {st} {body}"
