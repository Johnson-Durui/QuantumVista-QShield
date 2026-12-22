"""Example 09: Full-Stack Vertical Integration —
QuantumVista ZX-Calculus + SABRE O3 -> Live QControlOS 250 MHz FPGA HIL VM.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantumvista.dag_compiler import run_zx_calculus_benchmark_suite
from quantumvista.hardware import dispatch_circuit_to_qcontrolos
from quantumvista.verticals import solve_quantum_warehouse_vrp_cvar_qaoa


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 80)
    print("  QuantumVista v5.6 Example 09: ZX-Calculus, CVaR-VRP & Live FPGA Bridge")
    print("=" * 80)

    zx = run_zx_calculus_benchmark_suite()
    print(f"[1] ZX-Calculus Optimizer: -{zx['overall_gate_reduction_pct']}% gates, -{zx['overall_t_reduction_pct']}% T-count | exact={zx['all_unitaries_verified_exact']}")

    vrp = solve_quantum_warehouse_vrp_cvar_qaoa(cvar_alpha=0.20, seed=2026)
    print(f"[2] 2-Robot Warehouse VRP CVaR-QAOA: opt={vrp['exact_global_optimum']['optimal_travel_cost_sec']} s | P_opt={vrp['cvar_qaoa_p2']['exact_optimal_prob']:.4f} vs Std {vrp['standard_qaoa_p2']['exact_optimal_prob']:.4f}")

    br = dispatch_circuit_to_qcontrolos(shots=512, seed=2026)
    print(f"[3] Cloud -> QControlOS Live Bridge: mode={br['bridge_mode']} | cycles={br['qcontrolos_hil_vm']['executed_cycles']} | zero_hazard={br['qcontrolos_fpga_compiler']['zero_hazard_verified']}")


if __name__ == "__main__":
    main()
