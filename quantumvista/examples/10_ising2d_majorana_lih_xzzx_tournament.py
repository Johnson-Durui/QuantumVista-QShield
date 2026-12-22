"""
Example 10 — QuantumVista Cloud Enterprise v6.0 Frontier Showcase:
  1. 12-Majorana Zero-Mode Non-Abelian Topological Braiding (Engine #21)
  2. 16Q (65,536-dim) 2D 4x4 Torus Ising Critical QPT Matrix-Free Lanczos (Engine #22)
  3. 8Q LiH Active-Space Particle-Conserving Givens UCCSD vs FCI PES (Engine #23)
  4. Multi-Family 4-Decoder QEC Tournament & XZZX Biased-Noise Surface Code (eta=100)
  5. Analog Soft-IQ LLR MAP Spacetime QEC (Engine #24) & 12Q Counterdiabatic Spin-Glass Annealing (Engine #25)
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quantumvista.qec import run_qec_decoder_tournament, run_xzzx_biased_noise_benchmark
from quantumvista.simulators.cpp_engine import (
    run_2d_ising_4x4_phase_transition_cpp,
    run_lih_8q_uccsd_pes_cpp,
    run_majorana_topological_braiding_cpp,
    run_quantum_annealing_cd_12q_cpp,
    run_soft_iq_llr_qec_decoder_cpp,
)
from quantumvista.verticals import solve_quantum_protein_folding_qaoa


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 84)
    print("  QuantumVista Cloud Enterprise v6.0 — 25-Engine Frontier Physics & FTQC Showcase")
    print("=" * 84)

    maj = run_majorana_topological_braiding_cpp()
    print(f"\n[1/5] 12-Majorana Non-Abelian Braiding ({maj['elapsed_ms']} ms):")
    print(
        f"  Yang-Baxter err={maj['kpis']['yang_baxter_frobenius_err']} | ||[B0,B1]||={maj['kpis']['non_abelian_commutator_norm']} | "
        f"Bell={maj['kpis']['topo_bell_stabilizer_witness']} | L=2.5um protection={maj['kpis']['topo_protection_gain_at_2p5um']:.2e}x"
    )

    i2d = run_2d_ising_4x4_phase_transition_cpp(max_krylov=28)
    print(f"\n[2/5] 16Q (65,536-dim) 2D 4x4 Torus Ising QPT Matrix-Free Lanczos ({i2d['elapsed_ms']} ms):")
    print(
        f"  14.5 MB vs 32 GB dense | residual={i2d['kpis']['max_eigenpair_residual']} | "
        f"M_Z^2: {i2d['kpis']['ferro_mz2_at_g1']} -> {i2d['kpis']['para_mz2_at_g5']} ({i2d['kpis']['order_suppression_ratio']}x) | "
        f"Plaquette S_vN peak={i2d['kpis']['peak_plaquette_entropy_bits']} bits"
    )

    lih = run_lih_8q_uccsd_pes_cpp(max_iters=180)
    print(f"\n[3/5] 8Q LiH Active-Space Givens-UCCSD vs Sector FCI PES ({lih['elapsed_ms']} ms):")
    print(
        f"  R_eq={lih['kpis']['equilibrium_r_angstrom']} A (E_FCI={lih['kpis']['equilibrium_fci_ha']} Ha) | "
        f"Max UCCSD err={lih['kpis']['max_uccsd_error_mha']} mHa | RHF 3.2A breakdown=+{lih['kpis']['rhf_breakdown_at_3p2a_mha']} mHa | "
        f"N_up err={lih['kpis']['max_n_up_conservation_err']}"
    )

    tourn = run_qec_decoder_tournament(p_phys=0.01, trials=6000, seed=2026)
    print(f"\n[4/5] 4-Family C++20 QEC Decoder Tournament @ p=1% ({tourn['elapsed_ms']} ms):")
    for row in tourn["leaderboard"]:
        print(
            f"  - {row['family']:44s} | n/k={row['phys_per_logical']:4.1f} | LER={row['ler_at_p_0p01']:.2e} | "
            f"{row['avg_decode_us']:.4f} us ({row['throughput_shots_per_sec']:,} shots/s)"
        )

    xzzx = run_xzzx_biased_noise_benchmark(distance=7, bias_eta=100.0, trials=4000, seed=2026)
    pf = solve_quantum_protein_folding_qaoa()
    print(f"\n[5/5] XZZX Biased-Noise QEC (eta=100) & 2D HP Protein Folding CVaR-QAOA:")
    print(
        f"  XZZX @ p=10%: CSS={xzzx['p0p10_css_ler']} -> XZZX={xzzx['p0p10_xzzx_ler']} ({xzzx['p0p10_suppression_factor']}x) | "
        f"Above CSS threshold (p=14%): d7={xzzx['above_css_threshold_p0p14']['xzzx_d7_ler']} < d5={xzzx['above_css_threshold_p0p14']['xzzx_d5_ler']}"
    )
    print(
        f"  Protein HPPHH CVaR-QAOA: E_min={pf['exact_native_ground_state']['min_energy']} | "
        f"Native fold amp={pf['cvar_amplification_vs_random']}x | Verified={pf['cvar_qaoa_p2']['found_exact_native_fold']}"
    )

    siq = run_soft_iq_llr_qec_decoder_cpp(trials_per_point=12000, seed=2026)
    cda = run_quantum_annealing_cd_12q_cpp()
    print(f"\n[6/6] Analog Soft-IQ LLR MAP QEC ({siq['elapsed_ms']} ms) & 12Q Counterdiabatic Annealing ({cda['elapsed_ms']} ms):")
    print(
        f"  Soft-IQ LLR QEC: SNR=1.8 hard={siq['kpis']['snr_1p8_ler_hard']} -> soft={siq['kpis']['snr_1p8_ler_soft']} "
        f"({siq['kpis']['snr_1p8_suppression_factor']}x, peak={siq['kpis']['peak_suppression_factor']}x, {siq['shots_per_sec']:,} shots/s)"
    )
    print(
        f"  12Q CD Spin-Glass (4,096-dim): T=1.0 P_GS adiabatic={cda['kpis']['t1p0_ground_prob_adiabatic']} -> "
        f"CD={cda['kpis']['t1p0_ground_prob_cd']} ({cda['kpis']['t1p0_cd_probability_gain']}x gain, norm err={cda['kpis']['max_unitary_norm_err']})"
    )
    print("=" * 84)


if __name__ == "__main__":
    main()
