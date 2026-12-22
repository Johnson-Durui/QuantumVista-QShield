"""Example 13: QuantumVista Studio v8.0 Pure-Software Simulation, Multi-Framework Conversion & CSV Business Solvers.

Demonstrates end-to-end pure-software execution with zero hardware host dependency:
  1. 3-way Ideal Statevector vs Custom Kraus Density Matrix vs Unitary Gate-Folding ZNE
  2. Multi-framework conversion (OpenQASM 3.0 / Qiskit / Cirq / PennyLane) with exact state equivalence
  3. Real CSV Markowitz Portfolio QUBO/QAOA optimization + efficient frontier + CSV export
  4. Real CSV 2D Vehicle Routing (CVaR-QAOA) + savings vs greedy baseline
  5. Real CSV Weighted MaxCut QAOA + exact optimum verification
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantumvista.cloud_api.pure_software_v8 import (
    compare_noise_and_zne,
    convert_circuit_framework,
    solve_business_maxcut,
    solve_business_portfolio,
    solve_business_routing,
)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 84)
    print("  QuantumVista Studio v8.0 — Pure-Software 3-Way Noise/ZNE, Interop & CSV Solvers")
    print("=" * 84)

    ghz4_qasm = (
        'OPENQASM 2.0;\ninclude "qelib1.inc";\n'
        "qreg q[4];\ncreg c[4];\n"
        "h q[0];\ncx q[0],q[1];\ncx q[1],q[2];\ncx q[2],q[3];\n"
        "measure q[0] -> c[0];\nmeasure q[1] -> c[1];\n"
        "measure q[2] -> c[2];\nmeasure q[3] -> c[3];"
    )

    # 1. Ideal vs Custom Kraus Noise vs Gate-Folding ZNE
    cmp = compare_noise_and_zne(
        qasm=ghz4_qasm,
        shots=1024,
        t1_us=95.0,
        t2_us=65.0,
        gate_1q_error=0.001,
        gate_2q_error=0.018,
        readout_error=0.012,
        enable_zne=True,
    )
    m = cmp["metrics"]
    print(
        f"[1] 3-Way Noise/ZNE ({cmp['engine']}): "
        f"noisy_tvd={m['noisy_tvd']:.4f} -> zne_tvd={m['zne_tvd']:.4f} | "
        f"reduction={m['zne_error_reduction_factor']:.2f}x | "
        f"purity={m['noisy_purity']:.4f} | {cmp['elapsed_ms']:.2f} ms"
    )
    assert m["zne_tvd"] <= m["noisy_tvd"] + 1e-6

    # 2. Multi-framework conversion with exact statevector equivalence verification
    for target in ("openqasm3", "qiskit", "cirq", "pennylane"):
        conv = convert_circuit_framework(source_qasm=ghz4_qasm, target_format=target)
        assert conv["verified_equivalent"] is True
        assert conv["equivalence_fidelity"] > 0.999999
        print(
            f"[2] Convert -> {target:9s} ({conv['language']:9s}): "
            f"qubits={conv['num_qubits']} gates={conv['gate_count']} "
            f"fidelity={conv['equivalence_fidelity']:.6f}"
        )

    # 3. CSV Portfolio QUBO/QAOA
    portfolio_csv = (
        "symbol,expected_return,volatility\n"
        "NVDA,0.22,0.34\n"
        "MSFT,0.14,0.21\n"
        "TSM,0.17,0.28\n"
        "JNJ,0.08,0.14\n"
        "XOM,0.10,0.22\n"
        "BND,0.04,0.06\n"
    )
    port = solve_business_portfolio(csv_text=portfolio_csv, budget_k=3, risk_aversion=0.5, qaoa_layers=2)
    sel = port["selected_portfolio"]
    print(
        f"[3] Business Portfolio QAOA: selected={sel['symbols']} | "
        f"return={sel['expected_return']:.4f} risk={sel['portfolio_risk']:.4f} "
        f"sharpe={sel['sharpe_ratio']:.3f} | matches_exact={port['matches_exact_optimum']}"
    )
    assert len(sel["symbols"]) == 3
    assert len(port["efficient_frontier"]) >= 3

    # 4. CSV 2D Vehicle Routing CVaR-QAOA
    routing_csv = (
        "id,x,y,demand\n"
        "DEPOT,0,0,0\n"
        "HUB_A,2,5,4\n"
        "HUB_B,5,4,3\n"
        "HUB_C,6,-2,5\n"
        "HUB_D,-3,-4,2\n"
        "HUB_E,-4,3,3\n"
    )
    vrp = solve_business_routing(csv_text=routing_csv, num_vehicles=2, cvar_alpha=0.25)
    print(
        f"[4] Business 2D VRP CVaR-QAOA: total_dist={vrp['total_distance']:.3f} "
        f"(greedy={vrp['greedy_baseline_distance']:.3f}, savings={vrp['savings_pct']:.2f}%) | "
        f"vehicles={vrp['num_vehicles']}"
    )
    assert vrp["total_distance"] <= vrp["greedy_baseline_distance"] + 1e-6

    # 5. CSV Weighted MaxCut QAOA
    maxcut_csv = (
        "u,v,weight\n"
        "N0,N1,2.5\n"
        "N1,N2,1.8\n"
        "N2,N3,3.0\n"
        "N3,N4,2.2\n"
        "N4,N5,1.5\n"
        "N5,N0,2.7\n"
        "N0,N3,1.2\n"
        "N1,N4,2.1\n"
    )
    mc = solve_business_maxcut(csv_text=maxcut_csv, depths=(1, 2), seed=2026)
    print(
        f"[5] Business MaxCut QAOA: cut={mc['qaoa_cut_value']:.2f}/{mc['exact_max_cut']:.2f} "
        f"(approx_ratio={mc['approximation_ratio']:.4f}) | "
        f"A={mc['set_a']} vs B={mc['set_b']}"
    )
    assert mc["approximation_ratio"] >= 0.75
    print("=" * 84)
    print("  ALL 5 QUANTUMVISTA STUDIO v8.0 PURE-SOFTWARE WORKFLOWS PASSED")
    print("=" * 84)


if __name__ == "__main__":
    main()
