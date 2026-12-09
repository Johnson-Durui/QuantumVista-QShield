"""
QuantumVista Cloud v4.0 QEC — Interactive Surface Code Error Injection,
                              MWPM vs Union-Find Benchmark & Threshold Crossing Suite
=====================================================================================
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .biased_noise_xzzx_code import run_xzzx_biased_noise_benchmark
from .circuit_level_dem import (
    export_stim_detector_error_model,
    run_circuit_level_threshold_sweep,
    simulate_circuit_level_surface_code,
)
from .ftqc_factory_estimator import (
    FTQC_WORKLOADS,
    estimate_ftqc_resources,
    run_ftqc_portfolio_comparison,
)
from .mwpm_decoder import decode_surface_code_mwpm
from .qec_decoder_tournament import run_qec_decoder_tournament
from .qec_lattice_surgery import compile_circuit_to_lattice_surgery, run_lattice_surgery_benchmark_suite
from .qldpc_bb_code import BB_CODE_SPECS, BivariateBicycleCode, get_bb_qldpc_code, run_qldpc_bposd_study
from .spacetime_qec import simulate_3d_spacetime_surface_code
from .surface_code import RotatedSurfaceCode
from .union_find_decoder import decode_surface_code_union_find

_CODE_CACHE: Dict[int, RotatedSurfaceCode] = {}


def get_surface_code(distance: int = 3) -> RotatedSurfaceCode:
    if distance not in _CODE_CACHE:
        _CODE_CACHE[distance] = RotatedSurfaceCode(distance=distance)
    return _CODE_CACHE[distance]


def simulate_surface_code_shot(
    distance: int = 3,
    injected_errors: Optional[Dict[int, str]] = None,
    decoder: str = "both",  # "mwpm" | "union_find" | "both"
) -> Dict[str, Any]:
    """
    在 d ∈ {3, 5, 7} 旋转表面码上注入指定泡利错误 (如 {4: 'Y', 1: 'X'})，
    提取完整 X/Z 伴随式，并同时对比 MWPM 与 Union-Find 两大解码器的修复链与逻辑保真结果！
    """
    code = get_surface_code(distance)
    x_err = np.zeros(code.num_data, dtype=np.uint8)
    z_err = np.zeros(code.num_data, dtype=np.uint8)

    clean_inj: Dict[int, str] = {}
    for q_raw, pauli in (injected_errors or {}).items():
        q = int(q_raw)
        if not (0 <= q < code.num_data):
            raise ValueError(f"数据比特下标 {q} 越界 (d={distance} 共 {code.num_data} 颗数据比特)")
        p = str(pauli).upper()
        if p == "X":
            x_err[q] ^= 1
            clean_inj[q] = "X"
        elif p == "Z":
            z_err[q] ^= 1
            clean_inj[q] = "Z"
        elif p == "Y":
            x_err[q] ^= 1
            z_err[q] ^= 1
            clean_inj[q] = "Y"

    z_syn, x_syn = code.extract_syndromes(x_err, z_err)

    def _format_res(dec: Dict[str, Any]) -> Dict[str, Any]:
        xc, zc = dec["x_correction"], dec["z_correction"]
        verdict = code.check_logical_error(x_err, z_err, xc, zc)
        return {
            "decoder": dec["decoder"],
            "elapsed_us": dec["elapsed_us"],
            "x_correction_qubits": [int(i) for i in range(code.num_data) if xc[i] == 1],
            "z_correction_qubits": [int(i) for i in range(code.num_data) if zc[i] == 1],
            "x_chains": dec.get("x_chains", []),
            "z_chains": dec.get("z_chains", []),
            "x_erasure_qubits": dec.get("x_erasure_qubits", []),
            "z_erasure_qubits": dec.get("z_erasure_qubits", []),
            **verdict,
        }

    results: Dict[str, Any] = {}
    if decoder in ("mwpm", "both"):
        results["mwpm"] = _format_res(decode_surface_code_mwpm(code, z_syn, x_syn))
    if decoder in ("union_find", "both"):
        results["union_find"] = _format_res(decode_surface_code_union_find(code, z_syn, x_syn))

    return {
        "layout": code.lattice_layout_dict(),
        "injected_errors": {str(k): v for k, v in clean_inj.items()},
        "triggered_z_stabilizers": [int(i) for i in range(len(z_syn)) if z_syn[i] == 1],
        "triggered_x_stabilizers": [int(i) for i in range(len(x_syn)) if x_syn[i] == 1],
        "decoders": results,
    }


def evaluate_surface_code_threshold(
    distances: Sequence[int] = (3, 5, 7),
    error_rates: Sequence[float] = (0.01, 0.03, 0.05, 0.08, 0.11, 0.14),
    trials_per_point: int = 400,
    seed: int = 2026,
) -> Dict[str, Any]:
    """
    蒙特卡洛评估旋转表面码在独立比特/相位翻转信道下的真实阈值交叉曲线 (d=3 vs d=5 vs d=7)，
    并同场量化对比 MWPM 与 Union-Find 解码器的逻辑错误率与平均解码微秒延迟！
    (独立 X/Z 信道理论阈值: MWPM p_th ≈ 10.3%, Union-Find p_th ≈ 9.9%)
    """
    rng = np.random.default_rng(seed)
    curves: Dict[str, Any] = {}

    for d in distances:
        code = get_surface_code(d)
        mwpm_ler: List[float] = []
        uf_ler: List[float] = []
        mwpm_lat_us: List[float] = []
        uf_lat_us: List[float] = []

        for p in error_rates:
            m_fail = 0
            u_fail = 0
            m_us = 0.0
            u_us = 0.0
            # Independent bit-flip (X) & phase-flip (Z) channel at probability p each
            x_trials = (rng.random((trials_per_point, code.num_data)) < p).astype(np.uint8)
            z_trials = (rng.random((trials_per_point, code.num_data)) < p).astype(np.uint8)

            for t in range(trials_per_point):
                xe, ze = x_trials[t], z_trials[t]
                zs, xs = code.extract_syndromes(xe, ze)

                dm = decode_surface_code_mwpm(code, zs, xs)
                m_us += dm["elapsed_us"]
                if not code.check_logical_error(xe, ze, dm["x_correction"], dm["z_correction"])["logical_preserved"]:
                    m_fail += 1

                du = decode_surface_code_union_find(code, zs, xs)
                u_us += du["elapsed_us"]
                if not code.check_logical_error(xe, ze, du["x_correction"], du["z_correction"])["logical_preserved"]:
                    u_fail += 1

            mwpm_ler.append(round(m_fail / trials_per_point, 5))
            uf_ler.append(round(u_fail / trials_per_point, 5))
            mwpm_lat_us.append(round(m_us / trials_per_point, 2))
            uf_lat_us.append(round(u_us / trials_per_point, 2))

        curves[f"d{d}"] = {
            "distance": d,
            "physical_qubits": code.num_data + len(code.z_plaquettes) + len(code.x_plaquettes),
            "mwpm_logical_error_rate": mwpm_ler,
            "union_find_logical_error_rate": uf_ler,
            "mwpm_avg_decode_us": mwpm_lat_us,
            "union_find_avg_decode_us": uf_lat_us,
        }

    return {
        "model": "2D Rotated Surface Code (Independent X/Z Code-Capacity Channel)",
        "trials_per_point": trials_per_point,
        "physical_error_rates": [float(p) for p in error_rates],
        "theoretical_mwpm_threshold": 0.103,
        "theoretical_uf_threshold": 0.099,
        "curves": curves,
    }


__all__ = [
    "RotatedSurfaceCode",
    "get_surface_code",
    "decode_surface_code_mwpm",
    "decode_surface_code_union_find",
    "simulate_surface_code_shot",
    "evaluate_surface_code_threshold",
    "simulate_3d_spacetime_surface_code",
    "export_stim_detector_error_model",
    "simulate_circuit_level_surface_code",
    "run_circuit_level_threshold_sweep",
    "BB_CODE_SPECS",
    "BivariateBicycleCode",
    "get_bb_qldpc_code",
    "run_qldpc_bposd_study",
    "run_qec_decoder_tournament",
    "run_xzzx_biased_noise_benchmark",
]
