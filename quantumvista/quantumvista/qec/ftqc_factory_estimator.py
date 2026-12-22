"""
QuantumVista Cloud v4.7 — Fault-Tolerant Quantum Resource & Magic-State Factory Estimator
=========================================================================================
Implements end-to-end Fault-Tolerant Quantum Computing (FTQC) physical-resource estimation
combining:
  - Litinski (Quantum 3, 128, 2019) "A Game of Surface Codes" lattice-surgery & 15-to-1 /
    (15-to-1)^2 multi-level magic-state distillation factories
  - Beverland et al. (PRX Quantum 3, 040310, 2022) total error-budget partitioning
    (eps_alg = eps_memory + eps_distillation + eps_synthesis)
  - Bravyi et al. (Nature 627, 778, 2024) IBM Bivariate Bicycle Gross qLDPC logical memory
    ([[144, 12, 12]] / [[288, 12, 18]]) paired with surface-code magic-state factories

Compares physical qubit counts, code distances, distillation footprint, and wall-clock
runtime across flagship industrial applications (FeMoco Chemistry, 2D Fermi-Hubbard,
RSA-2048 Shor, AES-256 Grover) and hardware modalities (Superconducting, Trapped-Ion, Neutral-Atom).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass(frozen=True)
class FtqcWorkload:
    workload_id: str
    title: str
    domain: str
    logical_qubits: int
    t_count: float
    t_depth: float
    target_error_budget: float = 0.01


FTQC_WORKLOADS: Dict[str, FtqcWorkload] = {
    "fermi_hubbard_100q": FtqcWorkload(
        workload_id="fermi_hubbard_100q",
        title="2D Fermi-Hubbard 10x10 Lattice (Phase Estimation)",
        domain="Condensed Matter / Materials",
        logical_qubits=100,
        t_count=2.5e8,
        t_depth=1.8e7,
        target_error_budget=0.01,
    ),
    "femoco_chemistry_108q": FtqcWorkload(
        workload_id="femoco_chemistry_108q",
        title="FeMoco Nitrogenase Catalysis (Reiher/Lee Qubitization)",
        domain="Quantum Chemistry / Energy",
        logical_qubits=108,
        t_count=1.0e10,
        t_depth=5.0e8,
        target_error_budget=0.01,
    ),
    "rsa_2048_shor": FtqcWorkload(
        workload_id="rsa_2048_shor",
        title="RSA-2048 Cryptanalysis (Gidney-Ekera Windowed ModExp)",
        domain="Post-Quantum Cryptography Threat",
        logical_qubits=4098,
        t_count=1.08e10,
        t_depth=1.2e9,
        target_error_budget=0.01,
    ),
    "aes_256_grover": FtqcWorkload(
        workload_id="aes_256_grover",
        title="AES-256 Reduced-Depth Grover Key-Search Oracle",
        domain="Symmetric Cryptography",
        logical_qubits=1336,
        t_count=1.5e11,
        t_depth=2.0e10,
        target_error_budget=0.01,
    ),
}

HARDWARE_PROFILES: Dict[str, Dict[str, float]] = {
    "superconducting_heron_class": {"cycle_time_us": 1.0, "p_threshold": 0.01},
    "trapped_ion_h_series": {"cycle_time_us": 100.0, "p_threshold": 0.01},
    "neutral_atom_array": {"cycle_time_us": 500.0, "p_threshold": 0.01},
}


def _surface_logical_err_per_cycle(d: int, p_phys: float, p_th: float = 0.01) -> float:
    """Standard Fowler-Gidney rotated surface code logical error rate per QEC cycle."""
    if p_phys >= p_th:
        return 0.5
    return 0.03 * ((p_phys / p_th) ** ((d + 1) / 2.0))


def _size_magic_state_factory(p_phys: float, target_t_error: float, p_th: float = 0.01) -> Dict[str, Any]:
    """Design the minimum-footprint 1-level (15-to-1) or 2-level ((15-to-1)^2) Litinski
    magic-state distillation factory achieving output magic-state error <= target_t_error.
    """
    # Level-1 15-to-1 distillation: output error p_out ~ 35 * p_in^3 + Clifford_err
    # Physical qubit footprint of compact Litinski 15-to-1 factory: ~11 logical tiles of distance d1
    # Production time per magic state: ~11 * d1 QEC cycles (compact) or 6 * d1 (fast)
    p_l1_magic = 35.0 * (p_phys ** 3)
    if p_l1_magic <= 0.5 * target_t_error:
        # 1-level 15-to-1 is sufficient! Pick smallest odd d1 so Clifford error <= 0.5 * target_t_error
        d1 = 5
        while d1 < 51:
            # ~100 logical spacetime volumes inside 15-to-1 factory
            cliff_err = 100.0 * d1 * _surface_logical_err_per_cycle(d1, p_phys, p_th)
            if p_l1_magic + cliff_err <= target_t_error:
                break
            d1 += 2
        tiles = 11
        phys_per_factory = tiles * 2 * d1 * d1
        cycles_per_t = 11 * d1
        return {
            "factory_type": f"1-Level Litinski (15-to-1) d={d1}",
            "levels": 1,
            "d_l1": d1,
            "d_l2": 0,
            "output_t_error": float(f"{p_l1_magic + 100.0 * d1 * _surface_logical_err_per_cycle(d1, p_phys, p_th):.3e}"),
            "physical_qubits_per_factory": phys_per_factory,
            "cycles_per_magic_state": cycles_per_t,
        }

    # 2-level (15-to-1) -> (15-to-1) cascade: p_out ~ 35 * (35 * p_phys^3)^3
    d1 = 7
    while d1 < 35:
        p1 = 35.0 * (p_phys ** 3) + 100.0 * d1 * _surface_logical_err_per_cycle(d1, p_phys, p_th)
        if 35.0 * (p1 ** 3) <= 0.5 * target_t_error:
            break
        d1 += 2
    p1_out = 35.0 * (p_phys ** 3) + 100.0 * d1 * _surface_logical_err_per_cycle(d1, p_phys, p_th)
    p2_magic = 35.0 * (p1_out ** 3)

    d2 = max(d1 + 2, 13)
    while d2 < 55:
        cliff_err = 120.0 * d2 * _surface_logical_err_per_cycle(d2, p_phys, p_th)
        if p2_magic + cliff_err <= target_t_error:
            break
        d2 += 2

    # 16 Level-1 factories feeding 1 Level-2 factory (Litinski Fig. 19 compact pipeline)
    # Level-1 uses d1 (11 tiles each, pipelined across 4 parallel sub-factories -> 4 * 11 = 44 tiles at d1)
    # Level-2 uses 11 tiles at d2
    phys_l1 = 4 * 11 * 2 * d1 * d1
    phys_l2 = 11 * 2 * d2 * d2
    cycles_per_t = max(11 * d2, int(math.ceil(15.0 * 11 * d1 / 4.0)))
    return {
        "factory_type": f"2-Level Litinski (15-to-1)^2 d1={d1}->d2={d2}",
        "levels": 2,
        "d_l1": d1,
        "d_l2": d2,
        "output_t_error": float(f"{p2_magic + 120.0 * d2 * _surface_logical_err_per_cycle(d2, p_phys, p_th):.3e}"),
        "physical_qubits_per_factory": phys_l1 + phys_l2,
        "cycles_per_magic_state": cycles_per_t,
    }


def estimate_ftqc_resources(
    workload_id: str = "femoco_chemistry_108q",
    physical_error_rate: float = 0.001,
    hardware_profile: str = "superconducting_heron_class",
    factory_budget_fraction: float = 0.25,
) -> Dict[str, Any]:
    """Estimate complete FTQC physical resources comparing 2D Rotated Surface Code vs
    IBM Gross qLDPC Logical Memory + Surface-Code Magic-State Factory Architecture.
    """
    t0 = time.perf_counter()
    if workload_id not in FTQC_WORKLOADS:
        raise ValueError(f"Unknown workload '{workload_id}'. Choose from {list(FTQC_WORKLOADS.keys())}")
    if hardware_profile not in HARDWARE_PROFILES:
        raise ValueError(f"Unknown hardware profile '{hardware_profile}'.")

    wl = FTQC_WORKLOADS[workload_id]
    hw = HARDWARE_PROFILES[hardware_profile]
    p_phys = float(physical_error_rate)
    p_th = hw["p_threshold"]
    t_cyc_us = hw["cycle_time_us"]

    # Partition total algorithm error budget: 50% memory/routing, 50% magic-state distillation
    eps_mem = 0.5 * wl.target_error_budget
    eps_dist = 0.5 * wl.target_error_budget
    target_t_err = eps_dist / max(1.0, wl.t_count)

    factory = _size_magic_state_factory(p_phys, target_t_err, p_th)

    # ---- Architecture A: 2D Rotated Surface Code (Litinski Fast-Data Layout: 1.5x routing tiles) ----
    # Number of parallel factories chosen so factory qubits <= factory_budget_fraction * total (min 1)
    logical_tiles_sc = int(math.ceil(1.5 * wl.logical_qubits))

    # Iteratively find smallest odd code distance d_sc consistent with total runtime cycles!
    d_sc = 7
    num_factories_sc = 1
    total_cycles_sc = 0.0
    while d_sc <= 55:
        algo_phys_sc = logical_tiles_sc * 2 * d_sc * d_sc
        target_fac_phys = algo_phys_sc * (factory_budget_fraction / max(0.05, 1.0 - factory_budget_fraction))
        num_factories_sc = max(1, int(round(target_fac_phys / max(1, factory["physical_qubits_per_factory"]))))
        # Runtime bounded by max(magic-state consumption rate, T-depth * logical reaction time d_sc)
        cycles_magic = (wl.t_count * factory["cycles_per_magic_state"]) / num_factories_sc
        cycles_depth = wl.t_depth * d_sc
        total_cycles_sc = max(cycles_magic, cycles_depth)
        p_mem_fail = logical_tiles_sc * total_cycles_sc * _surface_logical_err_per_cycle(d_sc, p_phys, p_th)
        if p_mem_fail <= eps_mem:
            break
        d_sc += 2

    algo_phys_sc = logical_tiles_sc * 2 * d_sc * d_sc
    fac_phys_sc = num_factories_sc * factory["physical_qubits_per_factory"]
    total_phys_sc = algo_phys_sc + fac_phys_sc
    runtime_sec_sc = total_cycles_sc * t_cyc_us * 1e-6

    # ---- Architecture B: IBM Bivariate Bicycle Gross qLDPC Logical Memory + Surface T-Factory ----
    # Bravyi et al. Nature 2024:
    #   [[144, 12, 12]] Gross Code -> 288 physical qubits (144 data + 144 check) per 12 logical qubits = 24 phys/log!
    #   [[288, 12, 18]] BB-18 Code -> 576 physical qubits per 12 logical qubits = 48 phys/log!
    #   [[360, 12, 24]] BB-24 Code -> 720 physical qubits per 12 logical qubits = 60 phys/log!
    # Select smallest BB qLDPC family meeting logical memory error <= eps_mem:
    ldpc_families = [
        ("BB [[144,12,12]] Gross", 12, 12, 288, 1.15),
        ("BB [[288,12,18]]", 12, 18, 576, 1.20),
        ("BB [[360,12,24]]", 12, 24, 720, 1.25),
        ("BB [[756,16,34]]", 16, 34, 1512, 1.30),
    ]
    chosen_ldpc = ldpc_families[-1]
    num_factories_ldpc = max(1, num_factories_sc)
    total_cycles_ldpc = total_cycles_sc
    for fam_name, k_blk, d_ldpc, phys_blk, routing_mult in ldpc_families:
        n_blocks = int(math.ceil(wl.logical_qubits / k_blk))
        # LDPC syndrome cycle ~1.3x longer than SC (degree-6 checks), slightly higher effective threshold ~0.008
        eff_p_log = 0.04 * ((p_phys / 0.0085) ** ((d_ldpc + 1) / 2.0))
        # Match wall-clock runtime target with compact factory allocation
        algo_phys_try = int(math.ceil(n_blocks * phys_blk * routing_mult))
        fac_target = max(1, int(round((algo_phys_try * 0.45) / max(1, factory["physical_qubits_per_factory"]))))
        cyc_try = max((wl.t_count * factory["cycles_per_magic_state"]) / fac_target, wl.t_depth * d_ldpc)
        if wl.logical_qubits * cyc_try * eff_p_log <= eps_mem:
            chosen_ldpc = (fam_name, k_blk, d_ldpc, phys_blk, routing_mult)
            num_factories_ldpc = fac_target
            total_cycles_ldpc = cyc_try
            break

    fam_name, k_blk, d_ldpc, phys_blk, routing_mult = chosen_ldpc
    n_blocks = int(math.ceil(wl.logical_qubits / k_blk))
    algo_phys_ldpc = int(math.ceil(n_blocks * phys_blk * routing_mult))
    fac_phys_ldpc = num_factories_ldpc * factory["physical_qubits_per_factory"]
    total_phys_ldpc = algo_phys_ldpc + fac_phys_ldpc
    runtime_sec_ldpc = total_cycles_ldpc * 1.3 * t_cyc_us * 1e-6

    qubit_savings_ratio = total_phys_sc / max(1, total_phys_ldpc)

    return {
        "workload": {
            "id": wl.workload_id,
            "title": wl.title,
            "domain": wl.domain,
            "logical_qubits": wl.logical_qubits,
            "t_count": wl.t_count,
            "t_depth": wl.t_depth,
            "target_error_budget": wl.target_error_budget,
        },
        "hardware": {
            "profile": hardware_profile,
            "physical_error_rate": p_phys,
            "cycle_time_us": t_cyc_us,
        },
        "magic_state_factory": factory,
        "surface_code_2d": {
            "code_distance": d_sc,
            "logical_tiles_with_routing": logical_tiles_sc,
            "algorithm_physical_qubits": algo_phys_sc,
            "num_magic_factories": num_factories_sc,
            "factory_physical_qubits": fac_phys_sc,
            "total_physical_qubits": total_phys_sc,
            "runtime_hours": round(runtime_sec_sc / 3600.0, 3),
            "runtime_minutes": round(runtime_sec_sc / 60.0, 2),
        },
        "qldpc_gross_hybrid": {
            "code_family": fam_name,
            "code_distance": d_ldpc,
            "num_ldpc_blocks": n_blocks,
            "algorithm_physical_qubits": algo_phys_ldpc,
            "num_magic_factories": num_factories_ldpc,
            "factory_physical_qubits": fac_phys_ldpc,
            "total_physical_qubits": total_phys_ldpc,
            "runtime_hours": round(runtime_sec_ldpc / 3600.0, 3),
            "runtime_minutes": round(runtime_sec_ldpc / 60.0, 2),
        },
        "qldpc_physical_qubit_savings_factor": round(qubit_savings_ratio, 2),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }


def run_ftqc_portfolio_comparison(
    physical_error_rate: float = 0.001,
    hardware_profile: str = "superconducting_heron_class",
) -> Dict[str, Any]:
    """Compare Surface Code vs IBM Gross qLDPC across all 4 flagship industrial FTQC workloads
    plus physical error-rate sensitivity curve for FeMoco 108Q.
    """
    t0 = time.perf_counter()
    workloads = [
        estimate_ftqc_resources(wid, physical_error_rate=physical_error_rate, hardware_profile=hardware_profile)
        for wid in FTQC_WORKLOADS
    ]

    p_sweep = []
    for p in (0.0001, 0.0003, 0.0005, 0.001, 0.002, 0.003):
        r = estimate_ftqc_resources("rsa_2048_shor", physical_error_rate=p, hardware_profile=hardware_profile)
        p_sweep.append(
            {
                "physical_error_rate": p,
                "surface_code_qubits": r["surface_code_2d"]["total_physical_qubits"],
                "surface_code_distance": r["surface_code_2d"]["code_distance"],
                "qldpc_hybrid_qubits": r["qldpc_gross_hybrid"]["total_physical_qubits"],
                "qldpc_family": r["qldpc_gross_hybrid"]["code_family"],
                "savings_factor": r["qldpc_physical_qubit_savings_factor"],
                "surface_runtime_hours": r["surface_code_2d"]["runtime_hours"],
            }
        )

    avg_savings = sum(w["qldpc_physical_qubit_savings_factor"] for w in workloads) / len(workloads)
    return {
        "engine": "FTQC Magic-State Factory & qLDPC Resource Estimator (Litinski + Bravyi Gross Code)",
        "physical_error_rate": physical_error_rate,
        "hardware_profile": hardware_profile,
        "workloads": workloads,
        "rsa2048_error_rate_sweep": p_sweep,
        "avg_qldpc_qubit_savings_factor": round(avg_savings, 2),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }
