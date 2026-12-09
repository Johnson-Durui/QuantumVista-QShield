"""
QuantumVista Cloud Enterprise v4.2 — Heavy 20-Core Scientific Benchmark Suite
=============================================================================

Measures 100% authentic, reproducible performance and physics metrics on local hardware
and saves structured telemetry to `benchmarks/results_20core.json`:
1. C++20 AVX2/FMA/OpenMP Statevector scaling (6Q -> 22Q) vs Pure Python
2. C++20 Bit-Packed POPCNT Stabilizer scaling (128Q -> 2048Q, 512 shots)
3. C++20 Complex Jacobi-SVD MPS scaling (16Q -> 96Q, chi=8/16/32)
4. C++20 Exact Kraus Density Matrix scaling (4Q -> 10Q)
5. Publication-Grade 2D Rotated Surface Code Threshold Study (1,100,000 decodes: 25,000 trials/pt, d=3..9)
6. Circuit-Level 15-Pauli Depolarizing Surface Code Study (d=3, 5) + Stim DEM export
7. NIST FIPS 203/204 PQC (ML-KEM-512/768/1024, ML-DSA-44/65, Hybrid QKD-PQC) + 16,000-poly C++20 OpenMP NTT
8. Verticals & Compiler Matrix (Ab-Initio H2 PES, Weighted Max-Cut QAOA, Data Re-Uploading VQC,
   Barren Plateau, ZNE+PEC, SABRE O0-O3 matrix, Live Cloud->QControlOS Bridge)
"""

from __future__ import annotations

import json
import math
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from quantumvista.dag_compiler import (
    run_clifford_t_synthesis_benchmark,
    run_phase_polynomial_t_benchmark,
    run_zx_calculus_benchmark_suite,
)
from quantumvista.dag_compiler.compiler_bench import run_compiler_benchmark_matrix
from quantumvista.hardware.qcontrol_bridge import dispatch_circuit_to_qcontrolos
from quantumvista.qec import (
    run_ftqc_portfolio_comparison,
    run_lattice_surgery_benchmark_suite,
    run_qec_decoder_tournament,
    run_qldpc_bposd_study,
    run_xzzx_biased_noise_benchmark,
)
from quantumvista.qec.circuit_level_dem import export_stim_detector_error_model, simulate_circuit_level_surface_code
from quantumvista.qec.surface_code import RotatedSurfaceCode
from quantumvista.security.hybrid_qkd_pqc import run_hybrid_qkd_pqc_session
from quantumvista.security.ml_dsa import mldsa_keygen, mldsa_sign, mldsa_verify
from quantumvista.security.ml_kem import mlkem_decaps, mlkem_encaps, mlkem_keygen
from quantumvista.security.quantum_repeater import run_quantum_repeater_network_simulation
from quantumvista.simulators.cpp_engine import (
    benchmark_lanczos_14q_and_8q_validation,
    benchmark_mpo_noisy_cpp,
    benchmark_pqc_ntt_cpp,
    cpp_core_info,
    run_2d_ising_4x4_phase_transition_cpp,
    run_bosonic_gkp_cat_wigner_cpp,
    run_density_matrix_cpp,
    run_fermi_hubbard_12q_mott_quench_cpp,
    run_floquet_dtc_12q_cpp,
    run_lih_8q_uccsd_pes_cpp,
    run_magic_state_15to1_and_color_code_cpp,
    run_majorana_topological_braiding_cpp,
    run_mps_tensor_network_cpp,
    run_pauli_twirling_and_rc_cpp,
    run_photonic_boson_sampling_cpp,
    run_quantum_annealing_cd_12q_cpp,
    run_quantum_gibbs_qbm_cpp,
    run_rydberg_neutral_atom_udmis_cpp,
    run_soft_iq_llr_qec_decoder_cpp,
    run_stabilizer_shots_cpp,
    run_statevector_cpp,
    run_surface_code_monte_carlo_cpp,
    run_tebd_32q_lightcone_cpp,
    run_vqa_vqe_adam_cpp,
)
from quantumvista.statevector import QuantumCircuit, StatevectorSimulator
from quantumvista.verticals import (
    compute_heh_plus_sto3g_scf_and_pes,
    run_classical_shadows_benchmark,
    run_clifford_data_regression_mitigation,
    run_iqae_european_option_pricing,
    run_qite_ground_state_cooling,
    run_qsvt_hamiltonian_and_matrix_demo,
    run_quantum_walk_and_spatial_search,
    run_shor_suite_15_and_21,
    run_vqd_excited_states_h2,
    solve_quantum_protein_folding_qaoa,
    solve_quantum_qft_spectral_pde_benchmark,
    solve_quantum_warehouse_vrp_cvar_qaoa,
)
from quantumvista.verticals.advanced_algorithms import (
    analyze_barren_plateau_scaling,
    run_error_mitigation_comparison,
    run_hhl_linear_solver,
    run_linear_xeb_benchmark,
    run_qpe_eigenphase,
)
from quantumvista.verticals.molecular_pes import compute_h2_dissociation_pes
from quantumvista.verticals.qaoa_combinatorial import solve_weighted_maxcut_qaoa
from quantumvista.verticals.qml_reuploading import train_data_reuploading_vqc


def _build_entangling_circuit(n: int) -> QuantumCircuit:
    qc = QuantumCircuit(n, name=f"bench_{n}q")
    for q in range(n):
        qc.h(q)
        qc.ry(0.37 * (q + 1), q)
    for q in range(n - 1):
        qc.cx(q, q + 1)
    for q in range(n):
        qc.rz(0.21 * (q + 1), q)
    return qc


def bench_statevector() -> List[Dict[str, Any]]:
    print("[1/8] C++20 SoA AVX2+FMA+OpenMP Statevector scaling (6Q -> 22Q)...")
    py_sim = StatevectorSimulator()
    # Warmup OpenMP thread pool
    run_statevector_cpp(_build_entangling_circuit(14), shots=0)

    rows: List[Dict[str, Any]] = []
    for n in [6, 8, 10, 12, 14, 16, 18, 20, 22]:
        qc = _build_entangling_circuit(n)
        # Repeat small circuits for cleaner timing; run 22Q 3 times and take median
        reps = 5 if n <= 16 else 3
        times_ms: List[float] = []
        last_res = None
        for _ in range(reps):
            last_res = run_statevector_cpp(qc, shots=0)
            times_ms.append(float(last_res["elapsed_ms"]))
        t_cpp = round(statistics.median(times_ms), 3)

        t_py = None
        speedup = None
        max_diff = None
        if n <= 12:
            t0 = time.perf_counter()
            py_res = py_sim.run(qc)
            t_py = round((time.perf_counter() - t0) * 1000.0, 3)
            speedup = round(t_py / max(0.005, t_cpp), 1)
            py_re = np.array([a.real for a in py_res.statevector], dtype=np.float64)
            py_im = np.array([a.imag for a in py_res.statevector], dtype=np.float64)
            max_diff = float(f"{max(np.max(np.abs(last_res['re'] - py_re)), np.max(np.abs(last_res['im'] - py_im))):.3e}")

        mem_mb = round((1 << n) * 16.0 / (1024.0 * 1024.0), 3)
        row = {
            "qubits": n,
            "amplitudes": 1 << n,
            "statevector_mb": mem_mb,
            "num_gates": len(qc.ops),
            "cpp20_median_ms": t_cpp,
            "python_ms": t_py,
            "speedup_vs_python": speedup,
            "max_abs_err": max_diff,
        }
        rows.append(row)
        print(f"    n={n:2d}Q ({1<<n:>9,d} amps, {mem_mb:6.2f} MB) -> C++20={t_cpp:8.3f} ms"
              + (f" | Python={t_py:8.3f} ms ({speedup}x)" if t_py is not None else ""))
    return rows


def bench_stabilizer() -> List[Dict[str, Any]]:
    print("[2/8] C++20 Bit-Packed POPCNT Stabilizer scaling (128Q -> 2048Q, 512 shots)...")
    rows: List[Dict[str, Any]] = []
    for n in [128, 256, 512, 1024, 2048]:
        ops = [("h", 0, -1)]
        for q in range(n - 1):
            ops.append(("cx", q, q + 1))
        ops.extend([("measure", 0, -1), ("measure", n // 2, -1), ("measure", n - 1, -1)])
        res = run_stabilizer_shots_cpp(n, ops, shots=512, seed=2026)
        smp = res["samples"]
        corr = float(np.mean((smp[:, 0] == smp[:, 1]) & (smp[:, 1] == smp[:, 2])))
        row = {
            "qubits": n,
            "shots": 512,
            "num_clifford_ops": len(ops),
            "elapsed_ms": res["elapsed_ms"],
            "shots_per_sec": int(round(512.0 / max(1e-6, res["elapsed_ms"] / 1000.0))),
            "ghz_triple_correlation": corr,
        }
        rows.append(row)
        print(f"    n={n:4d}Q x 512 shots -> {res['elapsed_ms']:7.3f} ms ({row['shots_per_sec']:>8,d} shots/s, GHZ corr={corr:.4f})")
    return rows


def bench_mps() -> List[Dict[str, Any]]:
    print("[3/8] C++20 Complex Jacobi-SVD MPS scaling (16Q -> 96Q)...")
    rows: List[Dict[str, Any]] = []
    for n, chi in [(16, 16), (32, 16), (48, 16), (64, 16), (64, 32), (96, 16)]:
        ops = [("h", q, -1, 0.0) for q in range(n)]
        for layer in range(3):
            for q in range(layer % 2, n - 1, 2):
                ops.append(("rzz", q, q + 1, 0.42 + 0.05 * layer))
            for q in range(n):
                ops.append(("rx", q, -1, 0.65))
        res = run_mps_tensor_network_cpp(n, ops, chi_max=chi)
        row = {
            "qubits": n,
            "chi_max": chi,
            "num_ops": len(ops),
            "elapsed_ms": res["elapsed_ms"],
            "max_bond_dim_used": res["max_bond_dim_used"],
            "max_entanglement_entropy_bits": res["max_entanglement_entropy_bits"],
            "truncation_fidelity_bound": res["truncation_fidelity_bound"],
        }
        rows.append(row)
        print(f"    n={n:2d}Q chi={chi:2d} -> {res['elapsed_ms']:7.3f} ms | S_max={res['max_entanglement_entropy_bits']:.4f} bits | fid>={res['truncation_fidelity_bound']:.6f}")
    return rows


def bench_density_matrix() -> List[Dict[str, Any]]:
    print("[4/8] C++20 OpenMP Exact Kraus Density-Matrix scaling (4Q -> 10Q)...")
    rows: List[Dict[str, Any]] = []
    for n in [4, 6, 8, 10]:
        qc = QuantumCircuit(n, name=f"dm_ghz_{n}q")
        qc.h(0)
        for q in range(n - 1):
            qc.cx(q, q + 1)
        for q in range(n):
            qc.ry(0.25, q)
        res = run_density_matrix_cpp(qc, p_depol_1q=0.001, p_depol_2q=0.01, t1_us=120.0, t2_us=80.0, compute_ideal_fidelity=True)
        row = {
            "qubits": n,
            "matrix_dim": res["matrix_dim"],
            "elapsed_ms": res["elapsed_ms"],
            "trace": res["trace"],
            "purity": res["purity"],
            "von_neumann_entropy_bits": res["von_neumann_entropy_bits"],
            "state_fidelity_vs_ideal": res["state_fidelity_vs_ideal"],
        }
        rows.append(row)
        print(f"    n={n:2d}Q ({res['matrix_dim']:4d}x{res['matrix_dim']:4d}) -> {res['elapsed_ms']:7.3f} ms | purity={res['purity']:.5f} | F={res['state_fidelity_vs_ideal']:.5f}")
    return rows


def bench_surface_code_threshold() -> Dict[str, Any]:
    print("[5/8] Publication-Grade 2D Rotated Surface Code Threshold Study (1,100,000 C++20 decodes)...")
    distances = [3, 5, 7, 9]
    p_grid = [0.02, 0.04, 0.06, 0.075, 0.085, 0.095, 0.105, 0.115, 0.125, 0.14, 0.16]
    trials_per_pt = 25000

    curves: Dict[str, List[Dict[str, Any]]] = {}
    total_decodes = 0
    t_all = time.perf_counter()

    for d in distances:
        code = RotatedSurfaceCode(distance=d)
        lz_vec = np.zeros(code.num_data, dtype=np.uint8)
        for q in code.logical_z_qubits:
            lz_vec[q] = 1
        pts: List[Dict[str, Any]] = []
        for idx, p in enumerate(p_grid):
            res = run_surface_code_monte_carlo_cpp(code.hz, lz_vec, p_error=p, num_trials=trials_per_pt, seed=202600 + d * 100 + idx)
            total_decodes += trials_per_pt
            pts.append(res)
        curves[f"d{d}"] = pts
        p05 = next(pt for pt in pts if pt["p_error"] == 0.06)
        print(f"    d={d} (n_data={code.num_data:2d}, n_phys={2*d*d-1:3d}): p=0.06 -> MWPM={p05['mwpm_logical_error_rate']:.5f}, "
              f"UF={p05['uf_logical_error_rate']:.5f} | UF={p05['uf_avg_decode_us']:.3f} us | {p05['trials_per_sec']:,d} shots/s")

    wall_total_s = round(time.perf_counter() - t_all, 3)

    # Estimate pairwise crossing thresholds for MWPM (d3 vs d5, d5 vs d7) and UF (d3 vs d5, d5 vs d7, d7 vs d9)
    def _find_crossing(k1: str, k2: str, field: str) -> float | None:
        c1, c2 = curves[k1], curves[k2]
        for i in range(len(p_grid) - 1):
            y1a, y2a = c1[i][field], c2[i][field]
            y1b, y2b = c1[i + 1][field], c2[i + 1][field]
            da, db = y1a - y2a, y1b - y2b
            if da > 0 and db <= 0:
                frac = da / max(1e-12, da - db)
                return round(p_grid[i] + frac * (p_grid[i + 1] - p_grid[i]), 5)
        return None

    # Compute error suppression factor Lambda = LER(d) / LER(d+2) at p = 0.04 and p = 0.06
    def _lambda_at(p_val: float, field: str) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for d1, d2 in [(3, 5), (5, 7), (7, 9)]:
            v1 = next(pt[field] for pt in curves[f"d{d1}"] if pt["p_error"] == p_val)
            v2 = next(pt[field] for pt in curves[f"d{d2}"] if pt["p_error"] == p_val)
            if v2 > 0:
                out[f"d{d1}_to_d{d2}"] = round(v1 / v2, 3)
        return out

    crossings = {
        "mwpm_d3_d5": _find_crossing("d3", "d5", "mwpm_logical_error_rate"),
        "mwpm_d5_d7": _find_crossing("d5", "d7", "mwpm_logical_error_rate"),
        "uf_d3_d5": _find_crossing("d3", "d5", "uf_logical_error_rate"),
        "uf_d5_d7": _find_crossing("d5", "d7", "uf_logical_error_rate"),
        "uf_d7_d9": _find_crossing("d7", "d9", "uf_logical_error_rate"),
    }
    print(f"    Total: {total_decodes:,d} decodes in {wall_total_s} s | Empirical Crossings: {crossings}")
    return {
        "trials_per_point": trials_per_pt,
        "total_decodes": total_decodes,
        "wall_total_sec": wall_total_s,
        "overall_trials_per_sec": int(round(total_decodes / max(1e-6, wall_total_s))),
        "p_grid": p_grid,
        "empirical_thresholds": crossings,
        "lambda_suppression_mwpm_p04": _lambda_at(0.04, "mwpm_logical_error_rate"),
        "lambda_suppression_uf_p04": _lambda_at(0.04, "uf_logical_error_rate"),
        "lambda_suppression_uf_p06": _lambda_at(0.06, "uf_logical_error_rate"),
        "curves": curves,
    }


def bench_circuit_level_qec() -> Dict[str, Any]:
    print("[6/8] Circuit-Level 15-Pauli Depolarizing Surface Code Study (d=3, 5) + Stim DEM...")
    p_list = [0.001, 0.002, 0.004, 0.006, 0.008, 0.010, 0.012]
    results: Dict[str, List[Dict[str, Any]]] = {}
    for d in [3, 5]:
        pts = []
        trials = 600 if d == 3 else 350
        for idx, p in enumerate(p_list):
            res = simulate_circuit_level_surface_code(distance=d, rounds=3, p_phys=p, trials=trials, seed=3100 + d * 100 + idx)
            pts.append(res)
        results[f"d{d}"] = pts
        print(f"    d={d} (3 rounds, {trials} trials/pt): p=0.002 LER/rd={pts[1]['logical_error_rate_per_round']:.5f} | p=0.010 LER/rd={pts[5]['logical_error_rate_per_round']:.5f}")

    dem_d3 = export_stim_detector_error_model(distance=3, rounds=3, p_phys=0.005)
    dem_d5 = export_stim_detector_error_model(distance=5, rounds=5, p_phys=0.005)
    return {
        "p_phys_grid": p_list,
        "curves": results,
        "stim_dem_summary": {
            "d3_r3": {"detectors": dem_d3["num_detectors"], "mechanisms": dem_d3["num_error_mechanisms"]},
            "d5_r5": {"detectors": dem_d5["num_detectors"], "mechanisms": dem_d5["num_error_mechanisms"]},
        },
    }


def bench_pqc_and_ntt() -> Dict[str, Any]:
    print("[7/8] NIST FIPS 203/204 PQC + Constant-Time Diagnostic + 16,000-Poly C++20 OpenMP NTT...")
    kem_rows = []
    for level in ("ML-KEM-512", "ML-KEM-768", "ML-KEM-1024"):
        t0 = time.perf_counter()
        ek, dk = mlkem_keygen(level)
        t_kg = (time.perf_counter() - t0) * 1000.0
        t1 = time.perf_counter()
        ss1, ct = mlkem_encaps(ek, level)
        t_enc = (time.perf_counter() - t1) * 1000.0
        t2 = time.perf_counter()
        ss2 = mlkem_decaps(dk, ct, level)
        t_dec = (time.perf_counter() - t2) * 1000.0
        assert ss1 == ss2
        kem_rows.append({
            "param_set": level,
            "ek_bytes": len(ek),
            "ct_bytes": len(ct),
            "keygen_ms": round(t_kg, 3),
            "encaps_ms": round(t_enc, 3),
            "decaps_ms": round(t_dec, 3),
        })

    # Constant-time FO implicit-rejection timing diagnostic on ML-KEM-768 (40 valid vs 40 corrupted ciphertexts)
    ek768, dk768 = mlkem_keygen("ML-KEM-768")
    ss_ok, ct_ok = mlkem_encaps(ek768, "ML-KEM-768")
    ct_bad = bytearray(ct_ok)
    ct_bad[42] ^= 0x80
    ct_bad_b = bytes(ct_bad)

    valid_ms: List[float] = []
    bad_ms: List[float] = []
    for _ in range(40):
        ta = time.perf_counter()
        s_a = mlkem_decaps(dk768, ct_ok, "ML-KEM-768")
        valid_ms.append((time.perf_counter() - ta) * 1000.0)
        assert s_a == ss_ok
        tb = time.perf_counter()
        s_b = mlkem_decaps(dk768, ct_bad_b, "ML-KEM-768")
        bad_ms.append((time.perf_counter() - tb) * 1000.0)
        assert s_b != ss_ok

    dsa_rows = []
    msg = b"QuantumVista-v4.2-Signed-Job-Receipt-Benchmark"
    for level in ("ML-DSA-44", "ML-DSA-65"):
        t0 = time.perf_counter()
        pk, sk = mldsa_keygen(level)
        t_kg = (time.perf_counter() - t0) * 1000.0
        t1 = time.perf_counter()
        sig, attempts = mldsa_sign(sk, msg, level)
        t_sg = (time.perf_counter() - t1) * 1000.0
        t2 = time.perf_counter()
        ok = mldsa_verify(pk, msg, sig, level)
        t_vf = (time.perf_counter() - t2) * 1000.0
        assert ok
        dsa_rows.append({
            "param_set": level,
            "pk_bytes": len(pk),
            "sig_bytes": len(sig),
            "rejection_attempts": attempts,
            "keygen_ms": round(t_kg, 3),
            "sign_ms": round(t_sg, 3),
            "verify_ms": round(t_vf, 3),
        })

    hybrid = run_hybrid_qkd_pqc_session(kem_variant="ML-KEM-768", dsa_variant="ML-DSA-44")
    ntt_16k = benchmark_pqc_ntt_cpp(num_polys=16000, seed=2026)
    print(f"    C++20 16,000-poly NTT: ML-KEM={ntt_16k['ml_kem_q3329']['throughput_poly_muls_per_sec']:,d} poly/s ({ntt_16k['ml_kem_q3329']['speedup_vs_python']}x), "
          f"ML-DSA={ntt_16k['ml_dsa_q8380417']['throughput_poly_muls_per_sec']:,d} poly/s ({ntt_16k['ml_dsa_q8380417']['speedup_vs_python']}x)")

    return {
        "ml_kem": kem_rows,
        "ml_dsa": dsa_rows,
        "fo_implicit_rejection_timing": {
            "trials_each": 40,
            "valid_median_ms": round(statistics.median(valid_ms), 3),
            "tampered_median_ms": round(statistics.median(bad_ms), 3),
            "relative_delta_pct": round(abs(statistics.median(valid_ms) - statistics.median(bad_ms)) / max(1e-6, statistics.median(valid_ms)) * 100.0, 2),
        },
        "hybrid_qkd_pqc_ms": hybrid["total_elapsed_ms"],
        "cpp20_ntt_16k": ntt_16k,
    }


def bench_verticals_and_compiler() -> Dict[str, Any]:
    print("[8/8] Verticals (H2 PES, QAOA, QML, Barren Plateau, ZNE+PEC) + SABRE Matrix + Live Bridge...")
    bond_grid = (0.35, 0.45, 0.55, 0.65, 0.735, 0.85, 1.00, 1.20, 1.40, 1.60, 1.85, 2.10, 2.35, 2.60, 3.00)
    pes = compute_h2_dissociation_pes(bond_lengths=bond_grid)
    qaoa_8q = solve_weighted_maxcut_qaoa(num_nodes=8, depths=(1, 2, 3), seed=2026)

    # 10-node weighted cubic+chord graph for heavier QAOA benchmark
    edges_10q = [
        (0, 1, 1.4), (1, 2, 1.8), (2, 3, 1.1), (3, 4, 1.9), (4, 5, 1.3),
        (5, 6, 1.7), (6, 7, 1.2), (7, 8, 1.6), (8, 9, 1.5), (9, 0, 1.0),
        (0, 5, 2.0), (1, 6, 1.5), (2, 7, 1.8), (3, 8, 1.4), (4, 9, 1.7),
    ]
    qaoa_10q = solve_weighted_maxcut_qaoa(num_nodes=10, edges=edges_10q, depths=(1, 2, 3), seed=2026)

    qml = train_data_reuploading_vqc(num_layers=4, epochs=28, n_train=64, n_test=36, seed=2026)
    bp = analyze_barren_plateau_scaling(qubit_counts=(2, 4, 6, 8, 10), layers=3, num_samples=20, seed=2026)
    qem = run_error_mitigation_comparison(depolarizing_p=0.025, pec_samples=800, seed=42)
    qpe = run_qpe_eigenphase(target_phase=5 / 16, counting_qubits=5)
    hhl = run_hhl_linear_solver(clock_qubits=3)
    xeb = run_linear_xeb_benchmark(num_qubits=5, depth=6, depolarizing_p=0.006, shots=1500, seed=42)
    sabre = run_compiler_benchmark_matrix()
    bridge = dispatch_circuit_to_qcontrolos(shots=512, seed=2026)

    print(f"    H2 PES (15 pts): max err={pes['max_adapt_error_across_curve_mha']} mHa | RHF err@3A={pes['dissociation_rhf_breakdown_mha']} mHa")
    print(f"    QAOA 8Q p=1..3: {[d['approximation_ratio'] for d in qaoa_8q['depth_scaling']]} | 10Q: {[d['approximation_ratio'] for d in qaoa_10q['depth_scaling']]}")
    print(f"    QML Re-Uploading: L1={qml['shallow_L1_baseline']['test_accuracy']*100:.1f}% -> L4={qml['deep_reuploading']['test_accuracy']*100:.1f}%")
    print(f"    SABRE O3 avg fidelity gain: +{sabre['avg_o3_fidelity_gain_pct']}% | Bridge mode: {bridge['bridge_mode']}")

    sc = bp["scaling_curve"]
    return {
        "h2_pes_15pt": {
            "num_points": len(pes["curve"]),
            "equilibrium_r_angstrom": pes["equilibrium_bond_length_angstrom"],
            "equilibrium_fci_ha": pes["equilibrium_fci_ha"],
            "max_adapt_error_mha": pes["max_adapt_error_across_curve_mha"],
            "rhf_breakdown_3a_mha": pes["dissociation_rhf_breakdown_mha"],
            "elapsed_ms": pes["elapsed_ms"],
        },
        "qaoa_8q": {
            "exact_max_cut": qaoa_8q["exact_max_cut"],
            "elapsed_ms": qaoa_8q["elapsed_ms"],
            "depths": [{"p": d["depth_p"], "approx_ratio": d["approximation_ratio"], "optimal_bitstring_prob": d["optimal_solution_prob"]} for d in qaoa_8q["depth_scaling"]],
        },
        "qaoa_10q": {
            "exact_max_cut": qaoa_10q["exact_max_cut"],
            "elapsed_ms": qaoa_10q["elapsed_ms"],
            "depths": [{"p": d["depth_p"], "approx_ratio": d["approximation_ratio"], "optimal_bitstring_prob": d["optimal_solution_prob"]} for d in qaoa_10q["depth_scaling"]],
        },
        "qml_reuploading": {
            "l1_test_acc": qml["shallow_L1_baseline"]["test_accuracy"],
            "l4_test_acc": qml["deep_reuploading"]["test_accuracy"],
            "l4_train_acc": qml["deep_reuploading"]["train_accuracy"],
            "elapsed_ms": qml["elapsed_ms"],
        },
        "barren_plateau": {
            "qubit_counts": [r["num_qubits"] for r in sc],
            "global_grad_vars": [r["global_cost_grad_var"] for r in sc],
            "local_grad_vars": [r["local_cost_grad_var"] for r in sc],
            "global_log2_slope_per_qubit": bp["global_log2_slope_per_qubit"],
            "decay_ratio_2q_to_10q": round(sc[0]["global_cost_grad_var"] / max(1e-12, sc[-1]["global_cost_grad_var"]), 2),
        },
        "error_mitigation": {
            "ideal": qem["ideal_expectation"],
            "raw_noisy": qem["raw_noisy_expectation"],
            "raw_abs_error": qem["raw_abs_error"],
            "zne_richardson_abs_error": qem["zne"]["richardson_abs_error"],
            "pec_abs_error": qem["pec"]["abs_error"],
            "pec_error_reduction_factor": round(qem["raw_abs_error"] / max(1e-9, qem["pec"]["abs_error"]), 1),
        },
        "qpe_5_16_error": qpe["phase_error"],
        "hhl_fidelity": hhl["state_fidelity"],
        "linear_xeb_normalized": xeb["normalized_xeb_fidelity"],
        "sabre_compiler_matrix": sabre,
        "qcontrolos_bridge": {
            "bridge_mode": bridge["bridge_mode"],
            "elapsed_ms": bridge.get("total_elapsed_ms", bridge["qcontrolos_hil_vm"]["elapsed_ms"]),
            "fpga_cycles": bridge["qcontrolos_hil_vm"]["executed_cycles"],
        },
    }


def bench_v45_to_v56_cpp20_engines() -> Dict[str, Any]:
    print("[9/10] C++20 Engines #8-#20 (qLDPC Gross, VQA, 24Q MPO, Pauli RC, 32Q TEBD, 14Q Lanczos, MSD/Color, GKP/Cat, Rydberg, Hubbard, DTC, QBM, Boson 18x18)...")
    qldpc = run_qldpc_bposd_study(error_rates=(0.01, 0.02, 0.03, 0.05), trials_per_point=800)
    tfim8: Dict[str, float] = {}
    for i in range(8):
        s_zz = ["I"] * 8
        s_zz[i] = "Z"
        s_zz[(i + 1) % 8] = "Z"
        tfim8["".join(s_zz)] = -1.0
        s_x = ["I"] * 8
        s_x[i] = "X"
        tfim8["".join(s_x)] = -0.75
    vqa = run_vqa_vqe_adam_cpp(num_qubits=8, pauli_hamiltonian=tfim8, num_layers=3, max_iters=100)
    mpo = benchmark_mpo_noisy_cpp(num_qubits=24, depth=2, chi_max=16)
    rc = run_pauli_twirling_and_rc_cpp()
    tebd = run_tebd_32q_lightcone_cpp(num_qubits=32, num_steps=35)
    lan = benchmark_lanczos_14q_and_8q_validation()
    msd = run_magic_state_15to1_and_color_code_cpp(trials_per_point=120000, seed=2026)
    gkp = run_bosonic_gkp_cat_wigner_cpp(state_mode="gkp_zero", param_val=0.32, grid_n=45)
    cat = run_bosonic_gkp_cat_wigner_cpp(state_mode="kerr_cat_4", param_val=2.0, grid_n=45)
    ryd = run_rydberg_neutral_atom_udmis_cpp()
    hub = run_fermi_hubbard_12q_mott_quench_cpp()
    dtc = run_floquet_dtc_12q_cpp()
    qbm = run_quantum_gibbs_qbm_cpp()
    bos = run_photonic_boson_sampling_cpp(max_perm_n=18, seed=2026)
    maj = run_majorana_topological_braiding_cpp()
    i2d = run_2d_ising_4x4_phase_transition_cpp(max_krylov=28)
    lih = run_lih_8q_uccsd_pes_cpp(max_iters=180)
    siq = run_soft_iq_llr_qec_decoder_cpp(p_data_per_round=0.015, trials_per_point=20000, seed=2026)
    cda = run_quantum_annealing_cd_12q_cpp()

    print(f"    VQA 8Q={vqa['circuits_per_sec']:,d} circ/s | 24Q MPO={mpo['main_run']['elapsed_ms']} ms | 32Q TEBD={tebd['elapsed_ms']} ms | 14Q Lanczos={lan['lanczos_14q']['elapsed_ms']} ms")
    print(f"    MSD/Color={msd['trials_per_sec']:,d} trials/s | GKP={gkp['elapsed_ms']} ms | Rydberg MIS={ryd['udmis_10atom']['exact_mis_ground_prob']:.4f} | Hubbard={hub['mott_doublon_suppression_ratio']}x")
    print(f"    DTC lock={dtc['subharmonic_spectral_lock_ratio']}x | QBM KL={qbm['kl_reduction_factor']}x | Boson 18x18={bos['permanent_scaling'][-1]['elapsed_ms']} ms ({bos['max_n_glynn_gops']} GOPS)")
    print(f"    Majorana 12-MZM gain={maj['kpis']['topo_protection_gain_at_2p5um']}x ({maj['elapsed_ms']} ms) | 16Q 2D Ising QPT={i2d['elapsed_ms']} ms | 8Q LiH UCCSD max err={lih['kpis']['max_uccsd_error_mha']} mHa ({lih['elapsed_ms']} ms)")
    print(f"    Soft-IQ LLR QEC peak={siq['kpis']['peak_suppression_factor']}x ({siq['shots_per_sec']:,d} shots/s, {siq['elapsed_ms']} ms) | 12Q CD Annealing T=1.0 gain={cda['kpis']['t1p0_cd_probability_gain']}x ({cda['elapsed_ms']} ms)")

    return {
        "qldpc_gross_144_12_12": {
            "elapsed_ms": qldpc.get("elapsed_ms"),
            "encoding_rate_vs_surface_code": qldpc.get("encoding_rate_gain_vs_surface"),
            "code_params": "[[144, 12, 12]]",
        },
        "vqa_8q_openmp_vqe": {
            "elapsed_ms": vqa["elapsed_ms"],
            "circuits_per_sec": vqa["circuits_per_sec"],
            "optimized_energy": vqa["optimized_energy"],
        },
        "mpo_24q_noisy_tensor": {
            "elapsed_ms": mpo["main_run"]["elapsed_ms"],
            "purity": mpo["main_run"]["purity"],
            "exact_6q_max_z_err": mpo["exact_6q_validation"]["max_z_abs_error"],
        },
        "pauli_twirling_rc": {
            "elapsed_ms": rc["elapsed_ms"],
            "bare_offdiag_frob": rc["ptm_analysis"]["bare_offdiag_frobenius"],
            "twirled_offdiag_frob": rc["ptm_analysis"]["twirled_offdiag_frobenius"],
            "deepest_tvd_reduction_factor": rc["depth_scaling"]["deepest_tvd_reduction_factor"],
        },
        "tebd_32q_lightcone": {
            "elapsed_ms": tebd["elapsed_ms"],
            "lieb_robinson_velocity": tebd["lieb_robinson_velocity_sites_per_t"],
            "magnetization_conservation_err": tebd["magnetization_conservation_err"],
            "svd_fidelity_bound": tebd["svd_fidelity_bound"],
        },
        "lanczos_14q_matrix_free_fci": {
            "elapsed_ms": lan["lanczos_14q"]["elapsed_ms"],
            "ground_energy_e0": lan["lanczos_14q"]["ground_energy_e0"],
            "eigenpair_residual_norm": lan["lanczos_14q"]["eigenpair_residual_norm"],
            "dense_eigh_ram_gb": lan["lanczos_14q"]["dense_eigh_ram_gb"],
            "matrix_free_ram_mb": lan["lanczos_14q"]["matrix_free_ram_mb"],
            "exact_8q_err": lan["exact_8q_validation"]["abs_error_e0"],
        },
        "magic_state_15to1_and_color_d5": {
            "elapsed_ms": msd["elapsed_ms"],
            "total_mc_trials": msd["total_mc_trials"],
            "trials_per_sec": msd["trials_per_sec"],
            "msd_suppression_at_1pct": msd["magic_state_15to1"]["suppression_at_p_0p01_factor"],
            "color_d5_verified": msd["color_code_2d"]["d5_distance5_verified"],
            "color_d5_vs_d3_at_1pct": msd["color_code_2d"]["d5_vs_d3_suppression_at_p_0p01"],
        },
        "bosonic_gkp_and_kerr_cat": {
            "gkp_elapsed_ms": gkp["elapsed_ms"],
            "gkp_squeezing_db": gkp["gkp_squeezing_db"],
            "gkp_wigner_min": gkp["wigner_min"],
            "gkp_negativity_vol": gkp["wigner_negativity_volume"],
            "cat_elapsed_ms": cat["elapsed_ms"],
            "cat_wigner_norm": cat["wigner_integral_norm"],
            "cat_negativity_vol": cat["wigner_negativity_volume"],
            "cat_bosonic_gain_at_0p005": cat["kerr_cat_loss_sweep"][2]["bosonic_gain_factor"],
        },
        "rydberg_neutral_atom_udmis": {
            "elapsed_ms": ryd["elapsed_ms"],
            "blockade_radius_um": ryd["udmis_10atom"]["blockade_radius_rb_um"],
            "valid_independent_set_prob": ryd["udmis_10atom"]["valid_independent_set_prob"],
            "exact_mis_ground_prob": ryd["udmis_10atom"]["exact_mis_ground_prob"],
            "unitary_norm_err": ryd["udmis_10atom"]["unitary_norm_err"],
            "peak_z2_order": ryd["z2_phase_transition_9atom"]["peak_z2_order"],
        },
        "fermi_hubbard_12q_mott_quench": {
            "elapsed_ms": hub["elapsed_ms"],
            "mott_doublon_suppression_ratio": hub["mott_doublon_suppression_ratio"],
            "max_unitary_norm_err": hub["max_unitary_norm_err"],
            "max_n_up_err": hub["max_n_up_conservation_err"],
        },
        "floquet_12q_discrete_time_crystal": {
            "elapsed_ms": dtc["elapsed_ms"],
            "dtc_late_subharmonic_order": dtc["dtc_late_subharmonic_order"],
            "clean_late_abs_order": dtc["clean_late_abs_order"],
            "subharmonic_spectral_lock_ratio": dtc["subharmonic_spectral_lock_ratio"],
            "dtc_phase_verified": dtc["dtc_phase_verified"],
        },
        "quantum_gibbs_tfd_qbm": {
            "elapsed_ms": qbm["elapsed_ms"],
            "kl_initial": qbm["kl_initial"],
            "kl_final": qbm["kl_final"],
            "kl_reduction_factor": qbm["kl_reduction_factor"],
            "tvd_final": qbm["tvd_final"],
            "tfd_max_entanglement_bits": qbm["tfd_max_entanglement_bits"],
            "peak_specific_heat_cv": qbm["peak_specific_heat_cv"],
        },
        "photonic_boson_sampling_18x18": {
            "elapsed_ms": bos["elapsed_ms"],
            "n18_permanent_ms": bos["permanent_scaling"][-1]["elapsed_ms"],
            "max_n_glynn_gops": bos["max_n_glynn_gops"],
            "boson_prob_sum_err": bos["boson_prob_sum_err"],
            "glynn_vs_ryser_n10_rel_err": bos["glynn_vs_ryser_n10_rel_err"],
            "bunching_enhancement_ratio": bos["bunching_enhancement_ratio"],
            "tvd_boson_vs_classical": bos["tvd_boson_vs_classical"],
            "hom_2photon_coincidence_boson": bos["hom_2photon_coincidence_boson"],
        },
        "majorana_12mzm_braiding": {
            "elapsed_ms": maj["elapsed_ms"],
            **maj["kpis"],
            "verified": maj["non_abelian_braiding_verified"],
        },
        "ising_2d_4x4_16q_qpt_lanczos": {
            "elapsed_ms": i2d["elapsed_ms"],
            "dense_equivalent_gb": i2d["dense_matrix_equivalent_gb"],
            "matrix_free_ram_mb": i2d["matrix_free_ram_mb"],
            **i2d["kpis"],
            "verified": i2d["phase_transition_verified"],
        },
        "lih_8q_givens_uccsd_pes": {
            "elapsed_ms": lih["elapsed_ms"],
            **lih["kpis"],
            "verified": lih["chemical_accuracy_verified"],
        },
        "soft_iq_llr_spacetime_qec": {
            "elapsed_ms": siq["elapsed_ms"],
            "total_shots": siq["total_shots"],
            "shots_per_sec": siq["shots_per_sec"],
            **siq["kpis"],
            "verified": siq["soft_iq_advantage_verified"],
        },
        "counterdiabatic_anneal_12q_spin_glass": {
            "elapsed_ms": cda["elapsed_ms"],
            "num_qubits": cda["num_qubits"],
            "hilbert_dim": cda["hilbert_dim"],
            **cda["kpis"],
            "verified": cda["cd_speedup_verified"],
        },
    }


def bench_v45_to_v56_frontier_algorithms() -> Dict[str, Any]:
    print("[10/10] Frontier Compilers & Verticals (ZX, Clifford+T, Lattice Surgery, QSVT, Shor 15/21, IQAE, VQD, 400km Repeater, CVaR-VRP, QFT-PDE)...")
    heh = compute_heh_plus_sto3g_scf_and_pes()
    qsvt = run_qsvt_hamiltonian_and_matrix_demo()
    sk = run_clifford_t_synthesis_benchmark()
    pp = run_phase_polynomial_t_benchmark()
    ftqc = run_ftqc_portfolio_comparison()
    qite = run_qite_ground_state_cooling()
    walks = run_quantum_walk_and_spatial_search()
    shor = run_shor_suite_15_and_21()
    cdr = run_clifford_data_regression_mitigation()
    shd = run_classical_shadows_benchmark()
    iqae = run_iqae_european_option_pricing()
    rep = run_quantum_repeater_network_simulation()
    zx = run_zx_calculus_benchmark_suite()
    vqd = run_vqd_excited_states_h2()
    surg = run_lattice_surgery_benchmark_suite()
    vrp = solve_quantum_warehouse_vrp_cvar_qaoa()
    pde = solve_quantum_qft_spectral_pde_benchmark()
    pf = solve_quantum_protein_folding_qaoa()
    tourn = run_qec_decoder_tournament(p_phys=0.01, trials=8000, seed=2026)
    xzzx = run_xzzx_biased_noise_benchmark(distance=7, bias_eta=100.0, trials=8000, seed=2026)

    print(f"    ZX=-{zx['overall_gate_reduction_pct']}% | VQD err={vqd.get('max_abs_error_all_states_ha')} Ha | IQAE={iqae.get('quantum_query_speedup_factor')}x | XZZX p=10%={xzzx['p0p10_suppression_factor']}x")
    print(f"    QFT-PDE F={pde['qft_spectral_pde']['quantum_state_fidelity']} (L2={pde['qft_spectral_pde']['quantum_l2_error']}) | Protein CVaR={pf['cvar_amplification_vs_random']}x | QEC Tournament={tourn['elapsed_ms']} ms")

    return {
        "heh_plus_sto3g_pes": {"elapsed_ms": heh.get("elapsed_ms"), "max_uccsd_err_mha": heh.get("max_uccsd_error_mha", heh.get("max_vqe_error_mha"))},
        "qsp_qsvt_matrix": {"qsp_max_err": qsvt["qsp_synthesis"]["max_abs_error"], "qsvt_4x4_frob_err": qsvt["matrix_4x4_qsvt"]["frobenius_error"]},
        "clifford_t_solovay_kitaev": {
            "sk_final_op_err": sk.get("final_operator_error"),
            "phase_poly_t_reduction_pct": pp.get("overall_t_reduction_pct"),
        },
        "ftqc_surface_vs_gross": {"avg_qldpc_qubit_savings_factor": ftqc.get("avg_qldpc_qubit_savings_factor")},
        "qite_and_quantum_walks": {
            "qite_ground_fidelity": qite.get("final_ground_state_fidelity"),
            "walk_1d_ballistic_ratio": walks["walk_1d"]["ballistic_vs_diffusive_ratio"],
            "walk_2d_search_amp": walks["spatial_search_2d"]["amplification_vs_uniform"],
        },
        "shor_15_and_21": {
            "n15_factors": shor["n15_12q"]["factors_found"],
            "n21_factors": shor["n21_15q"]["factors_found"],
            "total_elapsed_ms": shor["total_elapsed_ms"],
        },
        "clifford_data_regression": {
            "train_r2": cdr["learned_cdr_model"]["train_r2"],
            "error_reduction_factor": cdr["error_reduction_factor"],
        },
        "classical_shadows_6q": {
            "num_observables": shd["num_simultaneous_observables"],
            "final_rmse": shd["final_rmse"],
            "sample_savings_factor": shd["sample_complexity_savings_factor"],
        },
        "iqae_european_option": {
            "summary": {k: v for k, v in iqae.items() if not isinstance(v, (list, dict))},
        },
        "quantum_repeater_400km": {
            "summary": {k: v for k, v in rep.items() if not isinstance(v, (list, dict))},
        },
        "zx_calculus_optimizer": {
            "elapsed_ms": zx["elapsed_ms"],
            "overall_gate_reduction_pct": zx["overall_gate_reduction_pct"],
            "overall_2q_reduction_pct": zx["overall_2q_reduction_pct"],
            "overall_t_reduction_pct": zx["overall_t_reduction_pct"],
            "all_unitaries_verified_exact": zx["all_unitaries_verified_exact"],
        },
        "vqd_h2_excited_states": {
            "summary": {k: v for k, v in vqd.items() if not isinstance(v, (list, dict))},
        },
        "litinski_lattice_surgery": {
            "summary": {k: v for k, v in surg.items() if not isinstance(v, (list, dict))},
        },
        "cvar_qaoa_warehouse_vrp": {
            "elapsed_ms": vrp["elapsed_ms"],
            "optimal_travel_cost_sec": vrp["exact_global_optimum"]["optimal_travel_cost_sec"],
            "std_qaoa_opt_prob": vrp["standard_qaoa_p2"]["exact_optimal_prob"],
            "cvar_qaoa_opt_prob": vrp["cvar_qaoa_p2"]["exact_optimal_prob"],
        },
        "quantum_qft_spectral_pde_and_burgers": {
            "elapsed_ms": pde["elapsed_ms"],
            "qft_circuit_gates": pde["qft_spectral_pde"]["total_circuit_gates"],
            "qft_cpp20_sim_ms": pde["qft_spectral_pde"]["cpp20_sim_ms"],
            "qft_state_fidelity": pde["qft_spectral_pde"]["quantum_state_fidelity"],
            "qft_l2_error": pde["qft_spectral_pde"]["quantum_l2_error"],
            "fd2_l2_error": pde["qft_spectral_pde"]["classical_fd2_l2_error"],
            "burgers_carleman_k1_to_k3_reduction": pde["burgers_carleman_fluid"]["k1_to_k3_error_reduction_factor"],
        },
        "protein_folding_hp_cvar_qaoa": {
            "elapsed_ms": pf["elapsed_ms"],
            "min_energy": pf["exact_native_ground_state"]["min_energy"],
            "cvar_native_prob": pf["cvar_qaoa_p2"]["native_fold_prob"],
            "std_native_prob": pf["standard_qaoa_p2"]["native_fold_prob"],
            "cvar_amplification_vs_random": pf["cvar_amplification_vs_random"],
            "found_exact_native_fold": pf["cvar_qaoa_p2"]["found_exact_native_fold"],
        },
        "qec_decoder_tournament_4family": {
            "elapsed_ms": tourn["elapsed_ms"],
            "fastest_decoder": tourn["fastest_decoder"],
            "highest_rate_code": tourn["highest_rate_code"],
            "leaderboard": tourn["leaderboard"],
        },
        "xzzx_biased_noise_qec": {
            "elapsed_ms": xzzx["elapsed_ms"],
            "distance": xzzx["distance"],
            "bias_eta": xzzx["bias_eta"],
            "p0p10_css_ler": xzzx["p0p10_css_ler"],
            "p0p10_xzzx_ler": xzzx["p0p10_xzzx_ler"],
            "p0p10_suppression_factor": xzzx["p0p10_suppression_factor"],
            "above_css_threshold_p0p14": xzzx["above_css_threshold_p0p14"],
            "verified": xzzx["xzzx_advantage_verified"],
        },
    }


def main() -> None:
    t_start = time.perf_counter()
    report: Dict[str, Any] = {
        "suite": "QuantumVista Cloud Enterprise v6.0 — Complete 25-Engine 20-Core Scientific Benchmark Suite",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hardware": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_count_logical": os.cpu_count(),
            "python_version": platform.python_version(),
            "cpp_core_info": cpp_core_info(),
        },
        "statevector_scaling": bench_statevector(),
        "stabilizer_scaling": bench_stabilizer(),
        "mps_scaling": bench_mps(),
        "density_matrix_scaling": bench_density_matrix(),
        "surface_code_2d_threshold": bench_surface_code_threshold(),
        "surface_code_circuit_level": bench_circuit_level_qec(),
        "pqc_and_cpp20_ntt": bench_pqc_and_ntt(),
        "verticals_and_compiler": bench_verticals_and_compiler(),
        "cpp20_engines_8_to_20": bench_v45_to_v56_cpp20_engines(),
        "frontier_verticals_and_compilers": bench_v45_to_v56_frontier_algorithms(),
    }
    report["total_suite_wall_sec"] = round(time.perf_counter() - t_start, 2)

    out_path = REPO_ROOT / "benchmarks" / "results_20core.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[DONE] QuantumVista v6.0 25-Engine 20-Core Benchmark saved to {out_path} ({report['total_suite_wall_sec']} s)")


if __name__ == "__main__":
    main()
