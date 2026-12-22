"""Example 14: QuantumVista Studio v9.0 — Shor Elliptic-Curve Discrete Logarithm (ECDLP),
Grover Bitcoin PoW Preimage Search & 256-Bit secp256k1 FTQC Mempool-Window Analysis.

Demonstrates the 26th native C++20 AVX2/OpenMP engine (`shor_ecdlp_grover_engine.cpp`):
  1. Exact 12-qubit (4,096-dim) & 15-qubit (32,768-dim) statevector Shor ECDLP over finite-field
     Bitcoin `secp256k1` family curves y^2 = x^3 + 7 (mod p) with 2D Inverse QFT key recovery.
  2. Exact 12-qubit & 16-qubit statevector Grover search over a bijective ARX micro-hash PoW oracle
     matching theoretical sin^2((2k + 1) * theta) to machine precision (< 1e-13).
  3. Peer-reviewed 256-bit Bitcoin `secp256k1` FTQC resource & runtime comparison across 4 QEC
     architectures (`surface_2d`, `xzzx_biased`, `litinski_active_volume`, `ibm_gross_qldpc`)
     against Bitcoin's 600s 10-minute mempool window & 3600s congestion window.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantumvista.cli import run_doctor_check
from quantumvista.verticals.shor_ecdlp_bitcoin import (
    estimate_ftqc_bitcoin_cryptanalysis,
    run_grover_bitcoin_pow_search,
    run_shor_ecdlp_cryptanalysis,
)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 90)
    print("  QuantumVista Studio v9.0 — Shor ECDLP, Grover Bitcoin PoW & FTQC Mempool Horizon")
    print("=" * 90)

    doc = run_doctor_check()
    print(
        f"[0] Native Core Health: {doc['platform']} | "
        f"Engines={doc['cpp20_source_engines']} | Symbols={doc['exported_kernel_symbols']} | "
        f"AVX2={doc['cpp_core_info']['avx2_fma']} | OpenMP={doc['cpp_core_info']['openmp']}"
    )
    assert doc["cpp20_source_engines"] == 26
    assert doc["exported_kernel_symbols"] == "26/26"

    # 1. Exact Statevector Shor ECDLP over Bitcoin secp256k1 Finite-Field Family
    for preset_id, secret_d in (
        ("secp256k1_fp11", 5),
        ("secp256k1_fp13", 4),
        ("secp256k1_fp17", 11),
        ("cyclic_z8_fp7", 6),
    ):
        shor = run_shor_ecdlp_cryptanalysis(
            preset_id=preset_id,
            secret_d=secret_d,
            noise_prob=0.0,
            explicit_fields=frozenset({"secret_d", "noise_prob"}),
        )
        c = shor["curve"]
        qc = shor["quantum_circuit"]
        top_valid = next((pk for pk in shor["top_peaks"] if pk["valid_key"]), None)
        print(
            f"[1] Shor ECDLP [{preset_id:14s}] {c['equation']:26s} | r={c['subgroup_order_r']:2d} | "
            f"{qc['total_qubits']:2d}Q ({qc['hilbert_dim']:6,d}-dim) | "
            f"d={shor['secret_d']:2d} -> recovered={shor['recovered_d']:2d} (verified={shor['verified']}) | "
            f"P_succ={shor['success_probability']:.4f} | {shor['elapsed_ms']:.2f} ms"
        )
        assert shor["verified"] is True
        assert shor["recovered_d"] == secret_d
        assert top_valid is not None

    # 2. Exact Statevector Grover Search for Bitcoin PoW Leading-Zero Preimages
    for nq, dz, k_max in ((12, 8, 28), (16, 12, 64)):
        grov = run_grover_bitcoin_pow_search(
            n_qubits=nq,
            difficulty_zero_bits=dz,
            header_seed=20261209,
            max_iterations=k_max,
        )
        best_w = grov["winning_nonces"][0] if grov["winning_nonces"] else {}
        print(
            f"[2] Grover PoW {nq:2d}Q (N={grov['search_space_N']:6,d}, >= {dz:2d} zero bits): "
            f"M={grov['matching_solutions_M']:2d} solutions | k_opt={grov['optimal_iterations']:2d} | "
            f"P_peak={grov['quantum_peak_prob']:.5f} ({grov['quadratic_speedup_factor']:.2f}x speedup) | "
            f"sin^2 err={grov['max_sin2_theory_deviation']:.2e} | "
            f"top_nonce={best_w.get('nonce_hex')} ({best_w.get('digest_bits')}) | {grov['elapsed_ms']:.2f} ms"
        )
        assert grov["matching_solutions_M"] >= 1
        assert grov["quantum_peak_prob"] > 0.94
        assert grov["max_sin2_theory_deviation"] < 1e-11

    # 3. 256-Bit Bitcoin secp256k1 FTQC Resource & 600s Mempool-Window Analysis
    ftqc = estimate_ftqc_bitcoin_cryptanalysis(
        physical_error_rate=0.0005,
        cycle_time_ns=400.0,
        target_logical_failure=0.05,
    )
    print("[3] 256-Bit Bitcoin secp256k1 FTQC Architecture Comparison (p_phys=5e-4, tau=400 ns):")
    for arch in ftqc["architectures"]:
        print(
            f"    - {arch['arch_id']:22s} | d={arch['code_distance_d']:2d} | "
            f"phys_qubits={arch['physical_qubits']:9,d} | "
            f"break={arch['break_time_sec']:7.1f} s ({arch['break_time_hours']:.3f} h) | "
            f"<600s_mempool={arch['breaks_mempool_600s']} | <3600s={arch['breaks_congestion_3600s']}"
        )
    assert len(ftqc["architectures"]) == 4
    assert any(a["breaks_mempool_600s"] for a in ftqc["architectures"])

    print("=" * 90)
    print("  ALL QUANTUMVISTA STUDIO v9.0 SHOR ECDLP, GROVER POW & FTQC WORKFLOWS PASSED")
    print("=" * 90)


if __name__ == "__main__":
    main()
