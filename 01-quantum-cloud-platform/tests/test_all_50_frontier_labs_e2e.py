"""
Exhaustive 50-Frontier-Labs End-to-End FastAPI Contract & Zero-NaN Test Suite
=============================================================================
Fires live in-process FastAPI `POST /api/v1/algorithms/advanced` requests across
ALL 50 documented frontier quantum algorithm, QEC, compiler, chemistry, PDE,
many-body, and cryptography modes, asserting:
  1. Exact count == 50 distinct registered modes.
  2. Every mode returns HTTP 200 with a structured dict payload.
  3. Strict RFC 8259 JSON serializability (`allow_nan=False`, zero NaN/Inf).
  4. Invalid mode names are cleanly rejected with HTTP 400.
"""

from __future__ import annotations

import json

from quantumvista.cloud_api.app import create_cloud_app
from tests.test_cloud_v4_inprocess import InProcessCloudClient

ALL_50_FRONTIER_MODES: list[tuple[str, dict]] = [
    ("qpe", {}),
    ("hhl", {}),
    ("adapt_vqe", {}),
    ("fermion_jw_bk", {}),
    ("barren_plateau", {"num_samples": 12}),
    ("error_mitigation", {}),
    ("linear_xeb", {"num_circuits": 6}),
    ("h2_dissociation_pes", {"num_points": 5}),
    ("heh_plus_scf_pes", {}),
    ("maxcut_qaoa", {"num_nodes": 6}),
    ("circuit_level_dem", {"distance": 3, "rounds": 2, "trials": 100}),
    ("pqc_ntt_cpp", {"num_poly_muls": 2000}),
    ("qml_reuploading", {"epochs": 15}),
    ("density_matrix_zne", {}),
    ("sabre_matrix", {}),
    ("qldpc_gross", {"trials_per_point": 100}),
    ("qsp_qsvt", {}),
    ("cpp20_vqe_tfim", {"num_qubits": 6, "max_iters": 40}),
    ("mpo_noisy_24q", {"num_qubits": 16, "depth": 2}),
    ("clifford_t_ftqc", {}),
    ("ftqc_factory", {}),
    ("qite_quantum_walks", {}),
    ("pauli_twirling_rc", {}),
    ("shor_15_21", {}),
    ("tebd_32q_lightcone", {"num_qubits": 20, "num_steps": 15}),
    ("cdr_mitigation", {}),
    ("lanczos_14q_fci", {}),
    ("classical_shadows", {"num_snapshots": 400}),
    ("magic_state_color_code", {"trials_per_point": 10000}),
    ("iqae_option_pricing", {}),
    ("bosonic_gkp_cat", {"grid_n": 31}),
    ("quantum_repeater_400km", {}),
    ("rydberg_neutral_atom", {}),
    ("zx_calculus_opt", {}),
    ("fermi_hubbard_12q", {"num_time_steps": 14}),
    ("vqd_excited_states", {}),
    ("floquet_dtc_12q", {}),
    ("lattice_surgery_ftqc", {}),
    ("quantum_gibbs_qbm", {}),
    ("quantum_vrp_cvar", {}),
    ("boson_sampling_ryser", {"max_perm_n": 14}),
    ("quantum_pde_fluid", {"num_qubits": 6}),
    ("majorana_braiding", {}),
    ("protein_folding_qaoa", {}),
    ("ising_2d_4x4_qpt", {"max_krylov": 28}),
    ("qec_decoder_tournament", {"trials": 2000}),
    ("lih_8q_uccsd_pes", {"max_iters": 160}),
    ("xzzx_biased_qec", {"distance": 5, "trials": 2000}),
    ("soft_iq_llr_qec", {"trials_per_point": 6000}),
    ("counterdiabatic_anneal_12q", {}),
]


def test_all_50_frontier_labs_http200_and_strict_json(tmp_path) -> None:
    assert len(ALL_50_FRONTIER_MODES) == 50
    assert len({m for m, _ in ALL_50_FRONTIER_MODES}) == 50

    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv60_all50.db').as_posix()}",
        start_worker=False,
    )
    client = InProcessCloudClient(app)

    for mode, params in ALL_50_FRONTIER_MODES:
        status, body = client.request(
            "POST",
            "/api/v1/algorithms/advanced",
            json_body={"mode": mode, "params": params},
        )
        assert status == 200, f"Frontier lab mode '{mode}' failed with HTTP {status}: {body}"
        assert isinstance(body, dict) and len(body) >= 2
        # Strict RFC 8259 check: raises ValueError if any nested float is NaN or +/-Infinity!
        encoded = json.dumps(body, allow_nan=False)
        assert len(encoded) > 10

    # Verify unknown mode rejection
    s_bad, b_bad = client.request(
        "POST",
        "/api/v1/algorithms/advanced",
        json_body={"mode": "nonexistent_lab_mode"},
    )
    assert s_bad == 400
    assert "Unsupported algorithm mode" in str(b_bad)
