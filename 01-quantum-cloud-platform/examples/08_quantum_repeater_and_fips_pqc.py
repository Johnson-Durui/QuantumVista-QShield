"""Example 08: Quantum Internet & Post-Quantum Defense-in-Depth —
400 km Multi-Hop Quantum Repeater (DEJMPS), NIST FIPS 203/204 PQC & 16k-Poly NTT.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantumvista.security import run_hybrid_qkd_pqc_session, run_quantum_repeater_network_simulation
from quantumvista.simulators.cpp_engine import benchmark_pqc_ntt_cpp


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 80)
    print("  QuantumVista v5.6 Example 08: 400 km Quantum Repeater & NIST FIPS 203/204")
    print("=" * 80)

    rep = run_quantum_repeater_network_simulation()
    print(f"[1] 400 km 8-Hop Quantum Repeater (DEJMPS): elapsed={rep['elapsed_ms']} ms | keys={list(rep.keys())[:6]}")

    hyb = run_hybrid_qkd_pqc_session(seed=2026)
    print(f"[2] Hybrid E91 QKD + ML-KEM-768 + ML-DSA-44: {hyb['verdict']} ({hyb['total_elapsed_ms']} ms)")

    ntt = benchmark_pqc_ntt_cpp(num_polys=8000, seed=2026)
    print(f"[3] C++20 OpenMP NTT: ML-KEM={ntt['ml_kem_q3329']['throughput_poly_muls_per_sec']:,} poly/s | ML-DSA={ntt['ml_dsa_q8380417']['throughput_poly_muls_per_sec']:,} poly/s")


if __name__ == "__main__":
    main()
