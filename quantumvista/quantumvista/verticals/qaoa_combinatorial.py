"""Weighted Max-Cut with the quantum approximate optimisation algorithm (QAOA; Farhi, Goldstone and Gutmann, 2014).

The circuit runs on the state-vector engine, so the expected cut is exact (no sampling noise). Its angles
are found by a derivative-free pattern search from several starting points. The optimum itself comes from
trying all 2^n cuts: this is a study of QAOA on small graphs, not a way to solve Max-Cut faster.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..simulators.cpp_engine import run_statevector_cpp
from ..statevector import QuantumCircuit

DEFAULT_WEIGHTED_GRAPH_8Q: List[Tuple[int, int, float]] = [
    (0, 1, 1.5), (1, 2, 1.2), (2, 3, 1.8), (3, 4, 1.0),
    (4, 5, 1.6), (5, 6, 1.3), (6, 7, 1.7), (7, 0, 1.1),
    (0, 4, 2.0), (1, 5, 1.4), (2, 6, 1.9), (3, 7, 1.5),
]


def _cut_values_vector(num_nodes: int, edges: Sequence[Tuple[int, int, float]]) -> np.ndarray:
    """Weight of the cut for every one of the 2^n bit strings (bit q = side of vertex q)."""
    dim = 1 << num_nodes
    idx = np.arange(dim, dtype=np.int64)
    vals = np.zeros(dim, dtype=np.float64)
    for u, v, w in edges:
        bu = (idx >> u) & 1
        bv = (idx >> v) & 1
        vals += float(w) * (bu ^ bv)
    return vals


def _qaoa_expectation(
    num_nodes: int,
    edges: Sequence[Tuple[int, int, float]],
    cut_vals: np.ndarray,
    gammas: Sequence[float],
    betas: Sequence[float],
) -> Tuple[float, np.ndarray]:
    """Expected cut and outcome probabilities of the QAOA circuit."""
    qc = QuantumCircuit(num_nodes, name="qaoa_maxcut")
    for q in range(num_nodes):
        qc.h(q)
    for gamma, beta in zip(gammas, betas):
        for u, v, w in edges:
            # C = sum w (1 - Z_u Z_v) / 2 and exp(+i gamma C) = RZZ(gamma w) up to a global phase; the sign of
            # gamma is a convention that the angle search absorbs.
            qc.rzz(float(gamma) * float(w), u, v)
        for q in range(num_nodes):
            qc.rx(2.0 * float(beta), q)

    res = run_statevector_cpp(qc)
    probs = res["re"] ** 2 + res["im"] ** 2
    return float(np.dot(probs, cut_vals)), probs


def _coordinate_pattern_search(
    objective_fn,
    x0: np.ndarray,
    step_init: float = 0.25,
    max_evals: int = 80,
) -> Tuple[np.ndarray, float]:
    """Maximise by trying a step in each direction and shrinking the step when nothing improves."""
    x = x0.astype(np.float64).copy()
    best_f = float(objective_fn(x))
    step = step_init
    evals = 1
    n = len(x)

    while evals < max_evals and step > 0.012:
        improved = False
        for i in range(n):
            for sign in (+1.0, -1.0):
                if evals >= max_evals:
                    break
                cand = x.copy()
                cand[i] += sign * step
                val = float(objective_fn(cand))
                evals += 1
                if val > best_f + 1e-9:
                    best_f = val
                    x = cand
                    improved = True
                    break
        if not improved:
            step *= 0.52
    return x, best_f


def solve_weighted_maxcut_qaoa(
    num_nodes: int = 8,
    edges: Optional[Sequence[Tuple[int, int, float]]] = None,
    depths: Sequence[int] = (1, 2, 3),
    seed: int = 2026,
) -> Dict[str, Any]:
    """
    QAOA for depths p = 1..5 on a graph of 2 to 14 vertices; `edges` = [(u, v, weight >= 0), ...].

    Deeper circuits also start from the angles found for the depth before, stretched to the new depth
    (the INTERP rule of Zhou et al., PRX 10, 021067, 2020). Without `edges` a fixed example graph is used.
    """
    t0 = time.perf_counter()
    n = int(num_nodes)
    if not 2 <= n <= 14:
        raise ValueError("num_nodes must be 2 to 14")
    if not depths or any(not 1 <= int(p) <= 5 for p in depths):
        raise ValueError("depths must be between 1 and 5")
    if edges is not None:
        edge_list = [(int(u), int(v), float(w)) for u, v, w in edges]
        if not edge_list:
            raise ValueError("the graph has no edges")
        for u, v, w in edge_list:
            if not (0 <= u < n and 0 <= v < n and u != v):
                raise ValueError(f"edge ({u}, {v}) needs two different vertices from 0 to {n - 1}")
            if not (math.isfinite(w) and w >= 0.0):
                raise ValueError(f"edge ({u}, {v}) needs a finite weight >= 0")
    elif n == 8:
        edge_list = list(DEFAULT_WEIGHTED_GRAPH_8Q)
    else:
        # Example graph: a weighted ring with chords across it.
        edge_list = [(i, (i + 1) % n, round(1.0 + 0.15 * ((i * 3) % 5), 2)) for i in range(n if n > 2 else 1)]
        half = n // 2
        for i in range(half):
            j = (i + half) % n
            if i != j and (i, j) not in {(u, v) for u, v, _ in edge_list} and (j, i) not in {(u, v) for u, v, _ in edge_list}:
                edge_list.append((i, j, round(1.4 + 0.2 * (i % 3), 2)))
    cut_vals = _cut_values_vector(n, edge_list)
    exact_max_cut = float(np.max(cut_vals))
    if exact_max_cut <= 0.0:
        raise ValueError("every cut has weight 0, so there is nothing to optimise")
    random_expected_cut = float(np.mean(cut_vals))
    opt_mask = np.abs(cut_vals - exact_max_cut) < 1e-9
    opt_bitstrings = [format(int(i), f"0{n}b") for i in np.where(opt_mask)[0][:4]]

    rng = np.random.default_rng(seed)
    depth_results: List[Dict[str, Any]] = []
    prev_gammas: List[float] = []
    prev_betas: List[float] = []

    for p in depths:
        p_int = int(p)
        candidates: List[np.ndarray] = []
        if prev_gammas:
            g_interp = np.interp(np.linspace(0, 1, p_int), np.linspace(0, 1, len(prev_gammas)), prev_gammas)
            b_interp = np.interp(np.linspace(0, 1, p_int), np.linspace(0, 1, len(prev_betas)), prev_betas)
            candidates.append(np.concatenate([g_interp, b_interp]))
        # A linear ramp (gamma rising, beta falling), as in annealing.
        ramp_g = np.linspace(0.22, 0.65, p_int)
        ramp_b = np.linspace(0.45, 0.18, p_int)
        candidates.append(np.concatenate([ramp_g, ramp_b]))
        for _ in range(2):
            candidates.append(
                np.concatenate([rng.uniform(0.1, 1.1, size=p_int), rng.uniform(0.1, 0.7, size=p_int)])
            )

        def eval_vec(vec: np.ndarray) -> float:
            val, _ = _qaoa_expectation(n, edge_list, cut_vals, vec[:p_int], vec[p_int:])
            return val

        best_vec = candidates[0]
        best_val = -1.0
        for init_v in candidates:
            v_opt, f_opt = _coordinate_pattern_search(eval_vec, init_v, step_init=0.22, max_evals=55 + 15 * p_int)
            if f_opt > best_val:
                best_val = f_opt
                best_vec = v_opt

        prev_gammas = best_vec[:p_int].tolist()
        prev_betas = best_vec[p_int:].tolist()
        exp_cut, probs = _qaoa_expectation(n, edge_list, cut_vals, prev_gammas, prev_betas)
        top_idx = int(np.argmax(probs))
        opt_hit_prob = float(np.sum(probs[opt_mask]))

        depth_results.append(
            {
                "depth_p": p_int,
                "expected_cut": exp_cut,
                "approximation_ratio": exp_cut / exact_max_cut,
                "optimal_solution_prob": opt_hit_prob,
                "most_probable_bitstring": format(top_idx, f"0{n}b"),
                "most_probable_cut": float(cut_vals[top_idx]),
                "gammas": list(prev_gammas),
                "betas": list(prev_betas),
            }
        )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "problem": f"weighted Max-Cut, {n} vertices, {len(edge_list)} edges",
        "num_nodes": n,
        "num_edges": len(edge_list),
        "edges": [[u, v, w] for u, v, w in edge_list],
        "exact_max_cut": exact_max_cut,
        "num_optimal_cuts": int(np.sum(opt_mask)),
        "optimal_bitstrings": opt_bitstrings,  # at most four of them
        "random_cut_ratio": random_expected_cut / exact_max_cut,
        "depth_results": depth_results,
        "best_approximation_ratio": max(r["approximation_ratio"] for r in depth_results),
        "engine": "native_statevector",
        "elapsed_ms": round(elapsed_ms, 3),
    }
