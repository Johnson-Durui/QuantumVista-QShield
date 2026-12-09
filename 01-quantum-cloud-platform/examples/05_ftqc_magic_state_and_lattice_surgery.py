"""Example 05: Fault-Tolerant Quantum Computing — 15-to-1 Magic-State Distillation,
[[19,1,5]] 2D Color Code, IBM [[144,12,12]] Gross qLDPC & Litinski Lattice Surgery.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantumvista.qec import run_ftqc_portfolio_comparison, run_lattice_surgery_benchmark_suite
from quantumvista.simulators.cpp_engine import run_magic_state_15to1_and_color_code_cpp


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 80)
    print("  QuantumVista v5.6 Example 05: FTQC Magic-State Factory & Lattice Surgery")
    print("=" * 80)

    msd = run_magic_state_15to1_and_color_code_cpp(trials_per_point=80000, seed=2026)
    print(f"[1] Bravyi-Kitaev [[15,1,3]] 15-to-1 MSD @ p=1%: {msd['magic_state_15to1']['suppression_at_p_0p01_factor']}x cubic suppression")
    print(f"    [[19,1,5]] d=5 Color Code verified={msd['color_code_2d']['d5_distance5_verified']} ({msd['trials_per_sec']:,} trials/s)")

    surg = run_lattice_surgery_benchmark_suite()
    print(f"[2] Litinski Lattice Surgery: {surg['clifford_gates_eliminated_zero_cost']} Clifford gates eliminated at 0 cost | speedup={surg['clifford_commutation_speedup_factor']}x | recommended d={surg['recommended_distance_d']}")

    ftqc = run_ftqc_portfolio_comparison(physical_error_rate=0.001)
    print(f"[3] FTQC Resource Comparison (Surface vs IBM Gross qLDPC): avg physical qubit savings = {ftqc['avg_qldpc_qubit_savings_factor']}x")


if __name__ == "__main__":
    main()
