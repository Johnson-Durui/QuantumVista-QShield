"""Quantum error correction: surface-code decoders and bivariate bicycle codes."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

from ..simulators.cpp_engine import run_surface_code_monte_carlo_cpp
from .mwpm_decoder import decode_surface_code_mwpm
from .phenomenological import run_phenomenological_study
from .qldpc_bb_code import BB_CODE_SPECS, BivariateBicycleCode, get_bb_qldpc_code, run_qldpc_bposd_study
from .surface_code import RotatedSurfaceCode, get_surface_code
from .union_find_decoder import decode_surface_code_union_find


def simulate_surface_code_shot(
    distance: int = 3,
    injected_errors: Optional[Mapping[int, str]] = None,
    decoder: str = "both",
) -> Dict[str, Any]:
    """Put Pauli errors on chosen data qubits, e.g. {4: "Y", 1: "X"}, and decode the syndrome.

    `decoder` is "mwpm", "union_find" or "both". The answer has the layout, the violated checks and, per
    decoder, the correction and whether the logical qubit survived.
    """
    if decoder not in ("mwpm", "union_find", "both"):
        raise ValueError('decoder must be "mwpm", "union_find" or "both"')
    code = get_surface_code(distance)
    x_err = np.zeros(code.num_data, dtype=np.uint8)
    z_err = np.zeros(code.num_data, dtype=np.uint8)
    injected: Dict[str, str] = {}
    for q_raw, pauli_raw in (injected_errors or {}).items():
        q, pauli = int(q_raw), str(pauli_raw).upper()
        if not 0 <= q < code.num_data:
            raise ValueError(f"data qubit {q} does not exist; distance {distance} has qubits 0 to {code.num_data - 1}")
        if pauli not in ("X", "Y", "Z"):
            raise ValueError(f"error on qubit {q} must be X, Y or Z, not {pauli_raw!r}")
        x_err[q] ^= pauli in ("X", "Y")
        z_err[q] ^= pauli in ("Z", "Y")
        injected[str(q)] = pauli

    z_syn, x_syn = code.extract_syndromes(x_err, z_err)

    def _report(dec: Dict[str, Any]) -> Dict[str, Any]:
        xc, zc = dec["x_correction"], dec["z_correction"]
        return {
            "decoder": dec["decoder"],
            "elapsed_us": dec["elapsed_us"],
            "x_correction_qubits": [int(i) for i in np.flatnonzero(xc)],
            "z_correction_qubits": [int(i) for i in np.flatnonzero(zc)],
            "x_chains": dec.get("x_chains", []),
            "z_chains": dec.get("z_chains", []),
            "x_erasure_qubits": dec.get("x_erasure_qubits", []),
            "z_erasure_qubits": dec.get("z_erasure_qubits", []),
            **code.check_logical_error(x_err, z_err, xc, zc),
        }

    results: Dict[str, Any] = {}
    if decoder in ("mwpm", "both"):
        results["mwpm"] = _report(decode_surface_code_mwpm(code, z_syn, x_syn))
    if decoder in ("union_find", "both"):
        results["union_find"] = _report(decode_surface_code_union_find(code, z_syn, x_syn))
    return {
        "layout": code.lattice_layout_dict(),
        "injected_errors": injected,
        "triggered_z_stabilizers": [int(i) for i in np.flatnonzero(z_syn)],
        "triggered_x_stabilizers": [int(i) for i in np.flatnonzero(x_syn)],
        "decoders": results,
    }


def evaluate_surface_code_threshold(
    distances: Sequence[int] = (3, 5, 7),
    error_rates: Sequence[float] = (0.01, 0.03, 0.05, 0.08, 0.11, 0.14),
    trials_per_point: int = 4000,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Logical error rate against physical error rate, for matching and Union-Find on the same errors.

    Code-capacity noise: independent X errors, perfect syndrome measurement. Z errors behave the same way on
    the other kind of check, so only one of the two is simulated.
    """
    if not distances or not error_rates:
        raise ValueError("give at least one distance and one error rate")
    curves: List[Dict[str, Any]] = []
    for d in distances:
        code = get_surface_code(int(d))
        logical = np.zeros(code.num_data, dtype=np.uint8)
        logical[list(code.logical_z_qubits)] = 1
        points = []
        for k, p in enumerate(error_rates):
            r = run_surface_code_monte_carlo_cpp(
                code.hz, logical, float(p), num_trials=trials_per_point, seed=int(seed) + 1000 * int(d) + k,
            )
            points.append({
                "p": float(p),
                "mwpm_failures": r["mwpm_failures"],
                "mwpm_logical_error_rate": r["mwpm_logical_error_rate"],
                "mwpm_ci95": r["mwpm_ci95"],
                "uf_failures": r["uf_failures"],
                "uf_logical_error_rate": r["uf_logical_error_rate"],
                "uf_ci95": r["uf_ci95"],
            })
        curves.append({
            "distance": int(d),
            "physical_qubits": code.num_data + len(code.z_plaquettes) + len(code.x_plaquettes),
            "points": points,
        })
    return {
        "engine": "native_surface_code_monte_carlo",
        "noise_model": "code capacity: independent X errors, perfect syndrome measurement",
        "trials_per_point": int(trials_per_point),
        "physical_error_rates": [float(p) for p in error_rates],
        "published_thresholds": {
            "mwpm": {"p": 0.103, "source": "Wang, Harrington and Preskill, Ann. Phys. 303, 31 (2003)"},
            "union_find": {"p": 0.099, "source": "Delfosse and Nickerson, Quantum 5, 595 (2021)"},
        },
        "curves": curves,
    }


__all__ = [
    "BB_CODE_SPECS",
    "BivariateBicycleCode",
    "RotatedSurfaceCode",
    "decode_surface_code_mwpm",
    "decode_surface_code_union_find",
    "evaluate_surface_code_threshold",
    "get_bb_qldpc_code",
    "get_surface_code",
    "run_phenomenological_study",
    "run_qldpc_bposd_study",
    "simulate_surface_code_shot",
]
