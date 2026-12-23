"""Rotated surface code [[d^2, 1, d]]: layout, check matrices, syndromes and decoding graphs.

  d = 3:  9 data qubits +  8 checks = 17 qubits, corrects any single error
  d = 5: 25 data qubits + 24 checks = 49 qubits, corrects any two errors
  d = 7: 49 data qubits + 48 checks = 97 qubits, corrects any three errors
  d = 9: 81 data qubits + 80 checks = 161 qubits, corrects any four errors

The constructor checks that X and Z checks commute, that the logical operators commute with every check, and
that they anticommute with each other. In the decoding graph of either kind of check every data qubit is one
edge: between the two checks it belongs to, or between its only check and the boundary node.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np


@dataclass(frozen=True)
class Plaquette:
    stab_id: int
    kind: str  # "Z" (detects X errors) or "X" (detects Z errors)
    row: float
    col: float
    qubits: Tuple[int, ...]
    is_boundary: bool


@dataclass
class DecodingGraph:
    kind: str  # "Z" or "X"
    num_stabs: int
    boundary_node: int  # == num_stabs
    # edges: list of (u, v, qubit_id)
    edges: List[Tuple[int, int, int]]
    # adj[u] = list of (v, qubit_id)
    adj: Dict[int, List[Tuple[int, int]]]
    # Precomputed shortest path distances & data-qubit edge paths between all stab pairs and boundary
    dist_matrix: List[List[int]]
    path_qubits: Dict[Tuple[int, int], Tuple[int, ...]]


class RotatedSurfaceCode:
    """Rotated surface code of odd distance 3 to 9."""

    def __init__(self, distance: int = 3) -> None:
        if distance < 3 or distance % 2 == 0 or distance > 9:
            raise ValueError(f"the distance must be 3, 5, 7 or 9, not {distance}")
        self.d = distance
        self.num_data = distance * distance
        self.z_plaquettes: List[Plaquette] = []
        self.x_plaquettes: List[Plaquette] = []
        self._build_lattice()

        # Logical X_L = top row (r=0, c=0..d-1); Logical Z_L = left col (r=0..d-1, c=0)
        self.logical_x_qubits: Tuple[int, ...] = tuple(self.qidx(0, c) for c in range(self.d))
        self.logical_z_qubits: Tuple[int, ...] = tuple(self.qidx(r, 0) for r in range(self.d))

        self.hx = self._build_parity_matrix(self.x_plaquettes)
        self.hz = self._build_parity_matrix(self.z_plaquettes)
        self._verify_css_invariants()

        # Z-stabilizers detect X errors -> z_graph decodes X errors
        # X-stabilizers detect Z errors -> x_graph decodes Z errors
        self.z_graph = self._build_decoding_graph("Z", self.z_plaquettes)
        self.x_graph = self._build_decoding_graph("X", self.x_plaquettes)

    def qidx(self, r: int, c: int) -> int:
        return r * self.d + c

    def qcoord(self, q: int) -> Tuple[int, int]:
        return divmod(q, self.d)

    def _build_lattice(self) -> None:
        d = self.d
        z_list: List[Plaquette] = []
        x_list: List[Plaquette] = []

        # 1. Bulk weight-4 plaquettes: r in [0..d-2], c in [0..d-2]
        for r in range(d - 1):
            for c in range(d - 1):
                qs = (self.qidx(r, c), self.qidx(r, c + 1), self.qidx(r + 1, c), self.qidx(r + 1, c + 1))
                if (r + c) % 2 == 0:
                    z_list.append(Plaquette(len(z_list), "Z", r + 0.5, c + 0.5, qs, False))
                else:
                    x_list.append(Plaquette(len(x_list), "X", r + 0.5, c + 0.5, qs, False))

        # 2. Top & Bottom weight-2 Z-boundary plaquettes
        for c in range(d - 1):
            if (-1 + c) % 2 == 0:  # odd c -> top Z boundary
                qs = (self.qidx(0, c), self.qidx(0, c + 1))
                z_list.append(Plaquette(len(z_list), "Z", -0.45, c + 0.5, qs, True))
            if (d - 1 + c) % 2 == 0:  # even c -> bottom Z boundary
                qs = (self.qidx(d - 1, c), self.qidx(d - 1, c + 1))
                z_list.append(Plaquette(len(z_list), "Z", d - 0.55, c + 0.5, qs, True))

        # 3. Left & Right weight-2 X-boundary plaquettes
        for r in range(d - 1):
            if (r - 1) % 2 == 1:  # even r -> left X boundary
                qs = (self.qidx(r, 0), self.qidx(r + 1, 0))
                x_list.append(Plaquette(len(x_list), "X", r + 0.5, -0.45, qs, True))
            if (r + d - 1) % 2 == 1:  # odd r -> right X boundary
                qs = (self.qidx(r, d - 1), self.qidx(r + 1, d - 1))
                x_list.append(Plaquette(len(x_list), "X", r + 0.5, d - 0.55, qs, True))

        self.z_plaquettes = z_list
        self.x_plaquettes = x_list

    def _build_parity_matrix(self, plaquettes: Sequence[Plaquette]) -> np.ndarray:
        mat = np.zeros((len(plaquettes), self.num_data), dtype=np.uint8)
        for p in plaquettes:
            for q in p.qubits:
                mat[p.stab_id, q] = 1
        return mat

    def _verify_css_invariants(self) -> None:
        # 1. H_X H_Z^T == 0 (mod 2)
        comm = (self.hx @ self.hz.T) % 2
        if int(np.sum(comm)) != 0:
            raise AssertionError("X and Z checks do not commute")
        # 2. Logical operators commute with stabilizers and anticommute with each other
        lx = np.zeros(self.num_data, dtype=np.uint8)
        lz = np.zeros(self.num_data, dtype=np.uint8)
        lx[list(self.logical_x_qubits)] = 1
        lz[list(self.logical_z_qubits)] = 1
        assert int(np.sum((self.hz @ lx) % 2)) == 0
        assert int(np.sum((self.hx @ lz) % 2)) == 0
        assert int(np.sum(lx * lz) % 2) == 1

    def _build_decoding_graph(self, kind: str, plaquettes: Sequence[Plaquette]) -> DecodingGraph:
        n_stabs = len(plaquettes)
        boundary = n_stabs
        q_to_stabs: Dict[int, List[int]] = {q: [] for q in range(self.num_data)}
        for p in plaquettes:
            for q in p.qubits:
                q_to_stabs[q].append(p.stab_id)

        edges: List[Tuple[int, int, int]] = []
        adj: Dict[int, List[Tuple[int, int]]] = {u: [] for u in range(n_stabs + 1)}
        for q, incident in q_to_stabs.items():
            if len(incident) == 2:
                u, v = incident[0], incident[1]
            elif len(incident) == 1:
                u, v = incident[0], boundary
            else:
                raise AssertionError(f"Data qubit {q} has {len(incident)} incident {kind}-plaquettes (expected 1 or 2)")
            edges.append((u, v, q))
            adj[u].append((v, q))
            adj[v].append((u, q))

        # Shortest paths between all pairs of nodes (every edge has length 1).
        total_v = n_stabs + 1
        dist_matrix = [[999] * total_v for _ in range(total_v)]
        path_qubits: Dict[Tuple[int, int], Tuple[int, ...]] = {}

        for src in range(total_v):
            dist = [-1] * total_v
            parent: Dict[int, Tuple[int, int]] = {}
            dist[src] = 0
            dq: deque[int] = deque([src])
            while dq:
                u = dq.popleft()
                for v, q in adj[u]:
                    if dist[v] == -1:
                        dist[v] = dist[u] + 1
                        parent[v] = (u, q)
                        dq.append(v)
            for dst in range(total_v):
                dist_matrix[src][dst] = dist[dst]
                if src != dst and dist[dst] > 0:
                    chain: List[int] = []
                    cur = dst
                    while cur != src:
                        pu, eq = parent[cur]
                        chain.append(eq)
                        cur = pu
                    chain.reverse()
                    path_qubits[(src, dst)] = tuple(chain)

        return DecodingGraph(
            kind=kind,
            num_stabs=n_stabs,
            boundary_node=boundary,
            edges=edges,
            adj=adj,
            dist_matrix=dist_matrix,
            path_qubits=path_qubits,
        )

    def extract_syndromes(self, x_err: np.ndarray, z_err: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Outcomes of the Z checks (which see X errors) and of the X checks (which see Z errors)."""
        z_syn = (self.hz @ x_err.astype(np.uint8)) % 2
        x_syn = (self.hx @ z_err.astype(np.uint8)) % 2
        return z_syn.astype(np.uint8), x_syn.astype(np.uint8)

    def check_logical_error(
        self,
        x_err: np.ndarray,
        z_err: np.ndarray,
        x_corr: np.ndarray,
        z_corr: np.ndarray,
    ) -> Dict[str, Any]:
        """Does the error times the correction leave the code space, or act as a logical X or Z?"""
        res_x = (x_err ^ x_corr) & 1
        res_z = (z_err ^ z_corr) & 1
        # A valid correction leaves no violated check.
        rem_z_syn, rem_x_syn = self.extract_syndromes(res_x, res_z)
        in_codespace = (int(np.sum(rem_z_syn)) == 0) and (int(np.sum(rem_x_syn)) == 0)

        logical_x_flip = bool(int(np.sum(res_x[list(self.logical_z_qubits)])) % 2 == 1)
        logical_z_flip = bool(int(np.sum(res_z[list(self.logical_x_qubits)])) % 2 == 1)
        return {
            "in_codespace": in_codespace,
            "logical_x_error": logical_x_flip,
            "logical_z_error": logical_z_flip,
            "logical_preserved": in_codespace and (not logical_x_flip) and (not logical_z_flip),
        }

    def lattice_layout_dict(self) -> Dict[str, Any]:
        """Positions of qubits and checks for drawing."""
        return {
            "distance": self.d,
            "num_data_qubits": self.num_data,
            "num_z_stabilizers": len(self.z_plaquettes),
            "num_x_stabilizers": len(self.x_plaquettes),
            "total_physical_qubits": self.num_data + len(self.z_plaquettes) + len(self.x_plaquettes),
            "correctable_errors_t": (self.d - 1) // 2,
            "data_qubits": [{"id": q, "row": q // self.d, "col": q % self.d} for q in range(self.num_data)],
            "z_plaquettes": [
                {"id": p.stab_id, "kind": "Z", "row": p.row, "col": p.col, "qubits": list(p.qubits), "is_boundary": p.is_boundary}
                for p in self.z_plaquettes
            ],
            "x_plaquettes": [
                {"id": p.stab_id, "kind": "X", "row": p.row, "col": p.col, "qubits": list(p.qubits), "is_boundary": p.is_boundary}
                for p in self.x_plaquettes
            ],
            "logical_x_qubits": list(self.logical_x_qubits),
            "logical_z_qubits": list(self.logical_z_qubits),
        }


@lru_cache(maxsize=None)
def get_surface_code(distance: int = 3) -> RotatedSurfaceCode:
    """The code of the given distance (built once, then shared; do not modify it)."""
    return RotatedSurfaceCode(distance=distance)
