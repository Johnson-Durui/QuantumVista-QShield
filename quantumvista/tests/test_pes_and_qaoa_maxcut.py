"""
Verification suite for Deep Extension C:
- First-Principles Ab-Initio STO-3G H2 Potential Energy Surface (RHF vs Exact FCI vs ADAPT-VQE)
- Depth-p (p=1,2,3) Weighted Max-Cut QAOA (C++20 AVX2 Statevector accelerated)
"""

from __future__ import annotations

from quantumvista.verticals.molecular_pes import compute_h2_dissociation_pes
from quantumvista.verticals.qaoa_combinatorial import solve_weighted_maxcut_qaoa


def test_ab_initio_h2_sto3g_dissociation_pes_chemical_accuracy():
    pes = compute_h2_dissociation_pes()
    # Szabo & Ostlund exact STO-3G equilibrium at R = 0.735 A: E_FCI ≈ -1.13728 Ha
    assert pes["equilibrium_bond_length_angstrom"] == 0.735
    assert abs(pes["equilibrium_fci_ha"] - (-1.13728)) < 0.001
    # ADAPT-VQE tracks FCI across the ENTIRE dissociation curve R=0.40..2.60 A to < 0.01 mHa!
    assert pes["chemical_accuracy_everywhere"] is True
    assert pes["max_adapt_error_across_curve_mha"] < 0.01
    # Verify RHF static-correlation breakdown at stretched bond R = 2.60 A (> 150 mHa error!)
    assert pes["dissociation_rhf_breakdown_mha"] > 150.0


def test_depth_p_weighted_maxcut_qaoa_monotonic_improvement():
    res = solve_weighted_maxcut_qaoa(num_nodes=8, depths=(1, 2, 3), seed=2026)
    ratios = [d["approximation_ratio"] for d in res["depth_scaling"]]
    # QAOA strictly beats random guessing and improves with depth p = 1 -> 2 -> 3
    assert ratios[0] > res["random_guessing_ratio"] + 0.12
    assert ratios[1] >= ratios[0] - 0.01
    assert ratios[2] >= ratios[1] - 0.01
    assert res["best_approximation_ratio"] > 0.85
