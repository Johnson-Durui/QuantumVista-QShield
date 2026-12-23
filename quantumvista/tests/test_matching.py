"""Minimum-weight perfect matching, compared with an independent search over all matchings."""

import itertools

import numpy as np
import pytest

from quantumvista.native import NativeError
from quantumvista.qec.mwpm_decoder import match_defects
from quantumvista.qec.surface_code import get_surface_code
from quantumvista.simulators.cpp_engine import min_cost_perfect_matching_cpp, mwpm_decode_cpp


def best_matching(cost: np.ndarray, boundary=None) -> float:
    """Cheapest way to pair all vertices, by dynamic programming over subsets. With `boundary`, a vertex may
    also be paired with the boundary at that cost."""
    k = cost.shape[0]
    best = [float("inf")] * (1 << k)
    best[0] = 0
    for mask in range(1, 1 << k):
        i = (mask & -mask).bit_length() - 1
        rest = mask ^ (1 << i)
        value = best[rest] + boundary[i] if boundary is not None else float("inf")
        for j in range(i + 1, k):
            if rest >> j & 1:
                value = min(value, best[rest ^ (1 << j)] + cost[i][j])
        best[mask] = value
    return best[-1]


def logical_z(code) -> np.ndarray:
    row = np.zeros(code.num_data, dtype=np.uint8)
    row[list(code.logical_z_qubits)] = 1
    return row


@pytest.mark.parametrize("n,top", [(2, 9), (4, 3), (6, 2), (8, 5), (10, 1), (10, 1000), (12, 3), (14, 2_000_000)])
def test_blossom_finds_the_optimum_also_with_many_ties(n, top):
    rng = np.random.default_rng(n * 1000 + top)
    for _ in range(40 if n < 14 else 6):
        c = rng.integers(0, top + 1, (n, n))
        c = np.triu(c, 1) + np.triu(c, 1).T
        partner, total = min_cost_perfect_matching_cpp(c)
        assert all(partner[partner[i]] == i and partner[i] != i for i in range(n))
        assert total == sum(int(c[i, partner[i]]) for i in range(n)) // 2
        assert total == best_matching(c)


def test_blossom_on_300_points_in_the_plane_beats_pairwise_exchange():
    rng = np.random.default_rng(5)
    xy = rng.integers(0, 10_000, (300, 2))
    c = np.abs(xy[:, None, :] - xy[None, :, :]).sum(axis=2)
    partner, total = min_cost_perfect_matching_cpp(c)
    pairs = [(i, partner[i]) for i in range(300) if i < partner[i]]
    assert len(pairs) == 150 and total == sum(int(c[a, b]) for a, b in pairs)
    # No exchange between two pairs may improve an optimal matching.
    for (a, b), (x, y) in itertools.combinations(pairs, 2):
        assert c[a, b] + c[x, y] <= min(c[a, x] + c[b, y], c[a, y] + c[b, x])


def test_decoder_pairs_defects_optimally_with_the_boundary():
    rng = np.random.default_rng(11)
    for d in (3, 5, 7, 9):
        graph = get_surface_code(d).z_graph
        dist = np.array(graph.dist_matrix)
        for _ in range(12):
            k = int(rng.integers(1, min(graph.num_stabs, 12) + 1))
            defects = sorted(int(v) for v in rng.choice(graph.num_stabs, k, replace=False))
            weight, pairs = match_defects(defects, graph)
            assert sorted(v for pair in pairs for v in pair if v != graph.boundary_node) == defects
            assert weight == sum(dist[a][b] for a, b in pairs)
            assert weight == best_matching(dist[np.ix_(defects, defects)], dist[defects, graph.boundary_node])


@pytest.mark.parametrize("w_space,w_time", [(1.0, 1.0), (1.0, 2.5), (3.25, 1.0)])
def test_space_time_decoder_reaches_the_minimum_weight(w_space, w_time):
    code = get_surface_code(5)
    dist, b = np.array(code.z_graph.dist_matrix), code.z_graph.boundary_node
    rng = np.random.default_rng(3)
    events = (rng.random((60, 4, len(code.z_plaquettes))) < 0.12).astype(np.uint8)
    weight, _ = mwpm_decode_cpp(code.hz, logical_z(code), events, w_space, w_time)
    for shot in range(60):
        t, s = np.nonzero(events[shot])
        if len(t) > 13:
            continue
        cost = w_space * dist[np.ix_(s, s)] + w_time * np.abs(t[:, None] - t[None, :])
        assert weight[shot] == pytest.approx(best_matching(cost, w_space * dist[s, b]), abs=1e-4)


def test_logical_flip_agrees_with_the_error_when_the_error_is_correctable():
    code = get_surface_code(5)
    rng = np.random.default_rng(8)
    errors = np.zeros((200, code.num_data), dtype=np.uint8)
    for row in errors:
        row[rng.choice(code.num_data, 2, replace=False)] = 1  # distance 5 corrects any two errors
    _, flip = mwpm_decode_cpp(code.hz, logical_z(code), errors @ code.hz.T % 2)
    assert np.array_equal(flip, (errors @ logical_z(code) % 2).astype(bool))


def test_matching_refuses_what_it_cannot_solve():
    with pytest.raises(NativeError):
        min_cost_perfect_matching_cpp(np.zeros((3, 3), dtype=np.int64))  # odd
    with pytest.raises(NativeError):
        min_cost_perfect_matching_cpp(np.array([[0, -1], [-1, 0]]))
    three_checks_on_one_qubit = np.ones((3, 1), dtype=np.uint8)
    with pytest.raises(NativeError):
        mwpm_decode_cpp(three_checks_on_one_qubit, np.ones(1, dtype=np.uint8), np.zeros((1, 3), dtype=np.uint8))
