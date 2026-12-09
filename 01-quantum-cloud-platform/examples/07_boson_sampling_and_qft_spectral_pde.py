"""Example 07: Photonic Boson Sampling (18x18 #P-Hard Glynn Permanent),
Gate-Level 6Q QFT Spectral Quantum PDE & Carleman Nonlinear Burgers Fluid Solver.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantumvista.simulators.cpp_engine import run_photonic_boson_sampling_cpp
from quantumvista.verticals import solve_quantum_qft_spectral_pde_benchmark


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 80)
    print("  QuantumVista v5.6 Example 07: 18x18 Boson Sampling & Gate-Level QFT PDE")
    print("=" * 80)

    bos = run_photonic_boson_sampling_cpp(max_perm_n=18, seed=2026)
    print(f"[1] 18x18 Glynn Permanent: {bos['permanent_scaling'][-1]['elapsed_ms']} ms ({bos['max_n_glynn_gops']} GOPS) | Ryser err={bos['glynn_vs_ryser_n10_rel_err']}")
    print(f"    4-Photon/6-Mode Fock norm err={bos['boson_prob_sum_err']} | Bunching={bos['bunching_enhancement_ratio']}x | HOM P(1,1)={bos['hom_2photon_coincidence_boson']}")

    pde = solve_quantum_qft_spectral_pde_benchmark(num_qubits=6)
    qft = pde["qft_spectral_pde"]
    print(f"[2] 6Q Gate-Level QFT Spectral PDE ({qft['total_circuit_gates']} gates, {qft['cpp20_sim_ms']} ms): Fidelity={qft['quantum_state_fidelity']} | L2={qft['quantum_l2_error']}")
    print(f"[3] 1D Viscous Burgers Carleman (K=1->3): {pde['burgers_carleman_fluid']['k1_to_k3_error_reduction_factor']}x error reduction vs Cole-Hopf")


if __name__ == "__main__":
    main()
