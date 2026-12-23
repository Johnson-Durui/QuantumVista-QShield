"""Union-Find decoder for a single syndrome of the surface code (Delfosse and Nickerson, Quantum 5, 595, 2021).

1. Clusters grow by half an edge per round around every defect and merge when they touch, until each cluster
   holds an even number of defects or reaches the boundary.
2. A spanning forest of the grown edges is peeled from the leaves inwards; an edge below a leaf with a defect
   becomes part of the correction.

Faster than matching in a good implementation, but slightly less accurate. This version is in Python, for
single shots with all details; the native library has its own for Monte Carlo runs.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict, List, Set, Tuple

import numpy as np

from .surface_code import DecodingGraph, RotatedSurfaceCode


class _DisjointSet:
    def __init__(self, n: int, syndrome: np.ndarray, boundary_node: int) -> None:
        self.parent = list(range(n))
        self.rank = [0] * n
        self.parity = [int(syndrome[i]) if i < len(syndrome) else 0 for i in range(n)]
        self.touches_boundary = [i == boundary_node for i in range(n)]

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> int:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return ra
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        self.parity[ra] ^= self.parity[rb]
        self.touches_boundary[ra] = self.touches_boundary[ra] or self.touches_boundary[rb]
        return ra

    def is_odd_cluster(self, root: int) -> bool:
        return (self.parity[root] == 1) and (not self.touches_boundary[root])


def decode_graph_union_find(syndrome: np.ndarray, graph: DecodingGraph, num_data: int) -> Dict[str, Any]:
    """Decode one kind of check (Z checks find X errors, X checks find Z errors)."""
    t0 = time.perf_counter()
    defects = [int(i) for i in range(len(syndrome)) if int(syndrome[i]) == 1]
    if not defects:
        return {
            "defects": [],
            "clusters_grown_rounds": 0,
            "erasure_edges": [],
            "correction": np.zeros(num_data, dtype=np.uint8),
            "elapsed_us": round((time.perf_counter() - t0) * 1e6, 2),
        }

    total_v = graph.num_stabs + 1
    b_node = graph.boundary_node
    dsu = _DisjointSet(total_v, syndrome, b_node)

    # Edge growth state: 0 = unvisited, 1 = half-grown, 2 = fully grown (in erasure forest)
    edge_state: Dict[int, int] = {q: 0 for _, _, q in graph.edges}
    erasure_adj: Dict[int, List[Tuple[int, int]]] = {u: [] for u in range(total_v)}
    # Active vertices per cluster root
    cluster_nodes: Dict[int, Set[int]] = {u: {u} for u in defects}
    odd_roots: Set[int] = set(defects)

    rounds = 0
    while odd_roots and rounds < total_v * 2:
        rounds += 1
        # Collect all boundary half-edges incident to currently odd clusters
        edges_to_grow: List[Tuple[int, int, int]] = []
        seen_q: Set[int] = set()
        for r in list(odd_roots):
            if not dsu.is_odd_cluster(dsu.find(r)):
                continue
            for u in cluster_nodes.get(r, ()):
                for v, q in graph.adj[u]:
                    if edge_state[q] < 2 and q not in seen_q:
                        # Grow if at least one endpoint is in an odd cluster
                        ru, rv = dsu.find(u), dsu.find(v)
                        inc = (1 if dsu.is_odd_cluster(ru) else 0) + (1 if dsu.is_odd_cluster(rv) else 0)
                        if inc > 0:
                            seen_q.add(q)
                            edges_to_grow.append((u, v, q))

        if not edges_to_grow:
            break

        newly_full: List[Tuple[int, int, int]] = []
        for u, v, q in edges_to_grow:
            ru, rv = dsu.find(u), dsu.find(v)
            step = (1 if dsu.is_odd_cluster(ru) else 0) + (1 if dsu.is_odd_cluster(rv) else 0)
            edge_state[q] = min(2, edge_state[q] + step)
            if edge_state[q] == 2:
                newly_full.append((u, v, q))

        # Fuse clusters across newly full edges
        for u, v, q in newly_full:
            erasure_adj[u].append((v, q))
            erasure_adj[v].append((u, q))
            ru, rv = dsu.find(u), dsu.find(v)
            nodes_u = cluster_nodes.pop(ru, {ru})
            nodes_v = cluster_nodes.pop(rv, {rv})
            new_r = dsu.union(ru, rv)
            merged = nodes_u | nodes_v | {u, v}
            cluster_nodes[new_r] = merged

        # Refresh odd roots set
        odd_roots = {dsu.find(r) for r in list(cluster_nodes.keys()) if dsu.is_odd_cluster(dsu.find(r))}

    # Second stage: peel a spanning forest of the grown edges.
    syn_work = [int(syndrome[i]) if i < len(syndrome) else 0 for i in range(total_v)]
    visited = [False] * total_v
    correction = np.zeros(num_data, dtype=np.uint8)
    erasure_qubits = [q for q, st in edge_state.items() if st == 2]

    # Trees that reach the boundary are rooted there, so that a leftover defect ends on the boundary.
    seed_order = [b_node] + defects
    for root in seed_order:
        if visited[root] or not erasure_adj[root]:
            continue
        # BFS to build spanning tree rooted at `root`
        order: List[int] = []
        parent_map: Dict[int, Tuple[int, int]] = {}
        dq: deque[int] = deque([root])
        visited[root] = True
        while dq:
            u = dq.popleft()
            order.append(u)
            for v, q in erasure_adj[u]:
                if not visited[v]:
                    visited[v] = True
                    parent_map[v] = (u, q)
                    dq.append(v)

        # Peel leaves in reverse BFS order (bottom-up)
        for u in reversed(order):
            if u == root:
                continue
            if syn_work[u] == 1:
                pu, eq = parent_map[u]
                correction[eq] ^= 1
                syn_work[u] ^= 1
                syn_work[pu] ^= 1

    elapsed_us = (time.perf_counter() - t0) * 1e6
    return {
        "defects": defects,
        "clusters_grown_rounds": rounds,
        "erasure_edges": erasure_qubits,
        "correction": correction,
        "elapsed_us": round(elapsed_us, 2),
    }


def decode_surface_code_union_find(
    code: RotatedSurfaceCode,
    z_syndrome: np.ndarray,
    x_syndrome: np.ndarray,
) -> Dict[str, Any]:
    """Decode both kinds of check, each on its own graph."""
    x_dec = decode_graph_union_find(z_syndrome, code.z_graph, code.num_data)
    z_dec = decode_graph_union_find(x_syndrome, code.x_graph, code.num_data)
    return {
        "decoder": "Union-Find",
        "x_correction": x_dec["correction"],
        "z_correction": z_dec["correction"],
        "x_erasure_qubits": x_dec["erasure_edges"],
        "z_erasure_qubits": z_dec["erasure_edges"],
        "x_defects": x_dec["defects"],
        "z_defects": z_dec["defects"],
        "clusters_grown_rounds": x_dec["clusters_grown_rounds"] + z_dec["clusters_grown_rounds"],
        "elapsed_us": round(x_dec["elapsed_us"] + z_dec["elapsed_us"], 2),
    }
