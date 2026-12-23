"""Minimum-weight perfect matching (MWPM) decoder for a single syndrome of the surface code.

Every defect (violated check) is paired with another defect or with the boundary so that the total length of
the connecting chains is as small as possible; the qubits on the chains are the correction. The matching is
exact (Edmonds' blossom algorithm in the native library), for any number of defects.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Tuple

import numpy as np

from ..simulators.cpp_engine import min_cost_perfect_matching_cpp
from .surface_code import DecodingGraph, RotatedSurfaceCode


def match_defects(defects: List[int], graph: DecodingGraph) -> Tuple[int, List[Tuple[int, int]]]:
    """Total weight and pairs of the best matching; a pair (u, boundary_node) connects u to the boundary."""
    k = len(defects)
    if k == 0:
        return 0, []
    b_node = graph.boundary_node
    dist = np.asarray(graph.dist_matrix, dtype=np.int64)
    idx = np.asarray(defects, dtype=np.int64)
    # Vertices 0..k-1 are the defects, k..2k-1 one private boundary copy each. Copies pair up for free.
    forbidden = 1 + 2 * k * int(dist.max())
    cost = np.full((2 * k, 2 * k), forbidden, dtype=np.int64)
    cost[:k, :k] = dist[np.ix_(idx, idx)]
    cost[k:, k:] = 0
    for i in range(k):
        cost[i, k + i] = cost[k + i, i] = dist[idx[i], b_node]
    partner, total = min_cost_perfect_matching_cpp(cost)
    pairs = [(defects[i], b_node if partner[i] >= k else defects[partner[i]])
             for i in range(k) if partner[i] >= k or i < partner[i]]
    return total, pairs


def decode_graph_mwpm(syndrome: np.ndarray, graph: DecodingGraph, num_data: int) -> Dict[str, Any]:
    """Decode one kind of check (Z checks find X errors, X checks find Z errors)."""
    t0 = time.perf_counter()
    defects = [int(i) for i in np.flatnonzero(np.asarray(syndrome))]
    weight, pairs = match_defects(defects, graph)
    correction = np.zeros(num_data, dtype=np.uint8)
    chains: List[Dict[str, Any]] = []
    for u, v in pairs:
        chain = graph.path_qubits[(u, v)]
        for q in chain:
            correction[q] ^= 1
        chains.append({
            "u": u,
            "v": v,
            "to_boundary": v == graph.boundary_node,
            "qubits": list(chain),
            "weight": len(chain),
        })
    return {
        "defects": defects,
        "total_weight": int(weight),
        "matched_chains": chains,
        "correction": correction,
        "elapsed_us": round((time.perf_counter() - t0) * 1e6, 2),
    }


def decode_surface_code_mwpm(
    code: RotatedSurfaceCode,
    z_syndrome: np.ndarray,
    x_syndrome: np.ndarray,
) -> Dict[str, Any]:
    """Decode both kinds of check, each on its own graph."""
    x_dec = decode_graph_mwpm(z_syndrome, code.z_graph, code.num_data)
    z_dec = decode_graph_mwpm(x_syndrome, code.x_graph, code.num_data)
    return {
        "decoder": "MWPM",
        "x_correction": x_dec["correction"],
        "z_correction": z_dec["correction"],
        "x_chains": x_dec["matched_chains"],
        "z_chains": z_dec["matched_chains"],
        "x_defects": x_dec["defects"],
        "z_defects": z_dec["defects"],
        "total_weight": x_dec["total_weight"] + z_dec["total_weight"],
        "elapsed_us": round(x_dec["elapsed_us"] + z_dec["elapsed_us"], 2),
    }
