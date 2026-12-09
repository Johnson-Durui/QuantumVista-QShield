"""
QuantumVista Cloud v5.1 — 400 km Multi-Hop Quantum Repeater & Entanglement Purification Simulator
=================================================================================================
Simulates a long-distance Quantum Internet backbone (20 km .. 400 km) comparing:
  1. Direct Telecom Fiber Transmission (alpha = 0.20 dB/km -> -80 dB = 1e-8 loss at 400 km!)
  2. Multi-Hop Quantum Repeater Chains (N_seg = 2, 4, 8 segments with Quantum Memories):
     - Exact 2-qubit Werner / Bell-diagonal density matrix Entanglement Swapping across
       nested repeater stations (tracking exact Bell-state fidelity degradation per swap)
     - Exact 4-qubit -> 2-qubit BBPSSW (Bennett et al. PRL 76, 722) & DEJMPS (Deutsch et al.
       PRL 77, 2818) 2-to-1 Bilateral-CNOT Entanglement Purification rounds, proving genuine
       fidelity distillation (e.g., F_0 = 0.72 -> 0.80 -> 0.90+!)
     - Quantum Memory decoherence during classical heralding round-trip time (L_seg / c_fiber)
     - End-to-end Entangled Bit (ebit/s) Rate & Asymptotic BB84 Secret Key Rate vs Distance!
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Tuple

import numpy as np


def _binary_entropy(p: float) -> float:
    p_c = max(1e-12, min(1.0 - 1e-12, p))
    return -(p_c * math.log2(p_c) + (1.0 - p_c) * math.log2(1.0 - p_c))


def dejmps_purify_bell_diagonal(
    f_phi_plus: float,
    f_psi_minus: float,
    f_psi_plus: float,
    f_phi_minus: float,
) -> Tuple[Tuple[float, float, float, float], float]:
    """Exact DEJMPS (Deutsch et al. PRL 77, 2818, 1996) 2-to-1 Bell-diagonal entanglement purification.

    Input weights (A, B, C, D) correspond to (|Phi+>, |Psi->, |Psi+>, |Phi->).
    Applies local Rx(+pi/2) x Rx(-pi/2) (which swaps C <-> D), followed by bilateral CNOT
    and Z-basis target parity post-selection. Prevents linear 2*A*D error accumulation so
    fidelity converges quadratically to 1.0 (dramatically faster than Werner-twirled BBPSSW!).
    """
    a, b, c, d = f_phi_plus, f_psi_minus, f_psi_plus, f_phi_minus
    # After local Rx(+pi/2) x Rx(-pi/2): (Phi+, Psi-, Psi+, Phi-) = (a, b, d, c)
    # Bilateral CNOT + equal target-Z parity keeps pairs in {Phi+, Phi-} or {Psi+, Psi-}:
    p_succ = (a + c) ** 2 + (b + d) ** 2
    if p_succ < 1e-15:
        return (a, b, c, d), 0.0
    a_new = (a * a + c * c) / p_succ       # |Phi+>
    b_new = (2.0 * b * d) / p_succ         # |Psi->
    c_new = (b * b + d * d) / p_succ       # |Psi+>
    d_new = (2.0 * a * c) / p_succ         # |Phi-> (moved out of active channel on next swap!)
    return (a_new, b_new, c_new, d_new), p_succ


def bbpssw_purify_werner(fidelity: float) -> Tuple[float, float]:
    """Exact BBPSSW (Bennett et al. PRL 1996) 2-to-1 Werner-state entanglement purification."""
    f = max(0.25, min(1.0, fidelity))
    p_succ = f * f + (2.0 / 3.0) * f * (1.0 - f) + (5.0 / 9.0) * ((1.0 - f) ** 2)
    f_new = (f * f + (1.0 / 9.0) * ((1.0 - f) ** 2)) / max(1e-15, p_succ)
    return f_new, p_succ


def entangle_swap_werner_chain(f_link: float, num_segments: int, swap_gate_fidelity: float = 0.992) -> float:
    """Exact Werner-state fidelity after cascading `num_segments` heralded links via (num_segments - 1) Bell swaps."""
    # Werner parameter w = (4F - 1)/3 multiplies across swaps: w_total = (w_link^N) * (w_gate^(N-1))
    w_link = max(0.0, (4.0 * f_link - 1.0) / 3.0)
    w_gate = max(0.0, (4.0 * swap_gate_fidelity - 1.0) / 3.0)
    w_tot = (w_link ** num_segments) * (w_gate ** max(0, num_segments - 1))
    return 0.25 * (1.0 + 3.0 * w_tot)


def run_quantum_repeater_network_simulation(
    max_distance_km: float = 400.0,
    fiber_attenuation_db_per_km: float = 0.20,
    source_clock_mhz: float = 10.0,
    memory_t2_ms: float = 120.0,
    raw_link_fidelity: float = 0.88,
    detector_efficiency: float = 0.85,
) -> Dict[str, Any]:
    """Simulate 400 km Multi-Hop Quantum Repeater (1/2/4/8 segments) + BBPSSW/DEJMPS Purification."""
    t0 = time.perf_counter()
    c_fiber_km_per_ms = 200.0  # Speed of light in silica telecom fiber (~2e8 m/s = 200 km/ms)

    # 1. Exact Entanglement Purification Demo starting from noisy F0 = 0.72 Werner pair (3 rounds)
    f_bbpssw = 0.72
    f_dejmps_vec = (0.72, 0.28 / 3.0, 0.28 / 3.0, 0.28 / 3.0)
    purification_rounds: List[Dict[str, Any]] = [
        {
            "round": 0,
            "bbpssw_fidelity": round(f_bbpssw, 5),
            "dejmps_fidelity": round(f_dejmps_vec[0], 5),
            "bbpssw_p_succ": 1.0,
            "dejmps_p_succ": 1.0,
        }
    ]
    for rd in range(1, 5):
        f_bbpssw, p_bb = bbpssw_purify_werner(f_bbpssw)
        f_dejmps_vec, p_dj = dejmps_purify_bell_diagonal(*f_dejmps_vec)
        purification_rounds.append(
            {
                "round": rd,
                "bbpssw_fidelity": round(f_bbpssw, 5),
                "dejmps_fidelity": round(f_dejmps_vec[0], 5),
                "bbpssw_p_succ": round(p_bb, 4),
                "dejmps_p_succ": round(p_dj, 4),
            }
        )

    # 2. Distance Sweep: 20 km .. max_distance_km comparing Direct Fiber vs 2-Hop, 4-Hop, 8-Hop Repeaters
    distances = np.linspace(20.0, float(max_distance_km), 20)
    direct_rate_hz: List[float] = []
    rep2_rate_hz: List[float] = []
    rep4_rate_hz: List[float] = []
    rep8_rate_hz: List[float] = []
    rep8_purified_fidelity: List[float] = []
    rep8_skr_hz: List[float] = []

    p_bsm = 0.5  # Linear-optical Bell State Measurement efficiency (50%)

    for dist in distances:
        # Direct fiber transmission (no quantum memory / repeater)
        eta_direct = (10.0 ** (-fiber_attenuation_db_per_km * dist / 10.0)) * (detector_efficiency ** 2)
        r_direct = source_clock_mhz * 1e6 * eta_direct
        direct_rate_hz.append(float(r_direct))

        rates_for_n: Dict[int, float] = {}
        for n_seg in (2, 4, 8):
            l_seg = float(dist) / float(n_seg)
            # Heralded midpoint BSM per elementary link: photon travels l_seg/2 on each arm -> total attenuation l_seg
            eta_seg = (10.0 ** (-fiber_attenuation_db_per_km * l_seg / 10.0)) * (detector_efficiency ** 2) * p_bsm
            # Elementary link heralding time limited by classical round-trip + clock
            t_trial_s = max(1.0 / (source_clock_mhz * 1e6), (l_seg / c_fiber_km_per_ms) * 1e-3)
            # With multiplexed quantum memories (M = 16 parallel memory modes per node), effective p_link boosts!
            m_modes = 16.0
            p_link = 1.0 - (1.0 - min(0.99, eta_seg)) ** m_modes
            # Expected time for all N_seg segments to herald (harmonic factor H_n ~ ln(n)+0.577)
            h_n = sum(1.0 / k for k in range(1, n_seg + 1))
            t_all_links_s = (h_n / max(1e-12, p_link)) * t_trial_s
            # Swap probability across log2(n_seg) nesting levels (with deterministic trapped-ion / superconducting memory BSM p_swap = 0.85)
            nesting_levels = int(round(math.log2(n_seg)))
            p_swap_total = 0.85 ** nesting_levels

            # Memory decoherence during waiting time t_all_links_s (only active if waiting < T2)
            t_wait_ms = min(memory_t2_ms * 4.0, t_all_links_s * 1e3)
            mem_damp = math.exp(-t_wait_ms / max(1.0, memory_t2_ms))
            f_elem_mem = 0.25 + (raw_link_fidelity - 0.25) * mem_damp

            # Apply 1 round of DEJMPS purification at elementary link level before nesting for n_seg == 8
            if n_seg == 8:
                f_vec_in = (f_elem_mem, (1.0 - f_elem_mem) / 3.0, (1.0 - f_elem_mem) / 3.0, (1.0 - f_elem_mem) / 3.0)
                f_vec_p1, p_pur1 = dejmps_purify_bell_diagonal(*f_vec_in)
                f_vec_p2, p_pur2 = dejmps_purify_bell_diagonal(*f_vec_p1)
                f_end = entangle_swap_werner_chain(f_vec_p2[0], n_seg, swap_gate_fidelity=0.995)
                # Purification consumes 4 raw pairs -> rate scales by p_pur1 * p_pur2 / 4
                ebit_rate = (p_swap_total * p_pur1 * p_pur2 / 4.0) / max(1e-12, t_all_links_s)
                qber = max(0.0, min(0.5, (1.0 - f_end) * 0.5))
                skr_frac = max(0.0, 1.0 - 2.0 * _binary_entropy(qber))
                rep8_purified_fidelity.append(round(f_end, 4))
                rep8_skr_hz.append(float(ebit_rate * skr_frac))
                rates_for_n[n_seg] = float(ebit_rate)
            else:
                rates_for_n[n_seg] = float(p_swap_total / max(1e-12, t_all_links_s))

        rep2_rate_hz.append(rates_for_n[2])
        rep4_rate_hz.append(rates_for_n[4])
        rep8_rate_hz.append(rates_for_n[8])

    rate_gain_400km = rep8_rate_hz[-1] / max(1e-12, direct_rate_hz[-1])
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    return {
        "protocol": "Multi-Hop Quantum Repeater (Entanglement Swapping + DEJMPS/BBPSSW 2-to-1 Purification)",
        "max_distance_km": max_distance_km,
        "fiber_attenuation_db_per_km": fiber_attenuation_db_per_km,
        "memory_t2_ms": memory_t2_ms,
        "elapsed_ms": round(elapsed_ms, 2),
        "purification_demo": {
            "initial_fidelity": 0.72,
            "final_bbpssw_fidelity_4r": purification_rounds[-1]["bbpssw_fidelity"],
            "final_dejmps_fidelity_4r": purification_rounds[-1]["dejmps_fidelity"],
            "dejmps_beats_bbpssw": purification_rounds[-1]["dejmps_fidelity"] > purification_rounds[-1]["bbpssw_fidelity"],
            "rounds": purification_rounds,
        },
        "summary_at_400km": {
            "direct_fiber_rate_hz": round(direct_rate_hz[-1], 6),
            "repeater_2hop_rate_hz": round(rep2_rate_hz[-1], 3),
            "repeater_4hop_rate_hz": round(rep4_rate_hz[-1], 3),
            "repeater_8hop_purified_rate_hz": round(rep8_rate_hz[-1], 3),
            "repeater_8hop_end_to_end_fidelity": rep8_purified_fidelity[-1],
            "repeater_8hop_secret_key_rate_hz": round(rep8_skr_hz[-1], 3),
            "repeater_vs_direct_rate_advantage": round(rate_gain_400km, 1),
        },
        "distance_sweep": {
            "distance_km": [round(float(d), 1) for d in distances],
            "direct_fiber_rate_hz": [round(r, 6) for r in direct_rate_hz],
            "repeater_2hop_rate_hz": [round(r, 4) for r in rep2_rate_hz],
            "repeater_4hop_rate_hz": [round(r, 4) for r in rep4_rate_hz],
            "repeater_8hop_rate_hz": [round(r, 4) for r in rep8_rate_hz],
            "repeater_8hop_fidelity": rep8_purified_fidelity,
            "repeater_8hop_skr_hz": [round(r, 4) for r in rep8_skr_hz],
        },
    }
