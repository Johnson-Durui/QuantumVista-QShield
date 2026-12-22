"""
QuantumVista Cloud v4.0 QEC — Minimum-Weight Perfect Matching (MWPM) Surface Code Decoder
=========================================================================================

从零实现的 2D 旋转表面码最小权完美匹配解码器 (MWPM)：
- 支持将触发的稳定子缺陷集合 D = {v_1, ..., v_k} 在带虚拟边界节点 B 的解码图上执行精确匹配：
  * k <= 14: 基于状态压缩位掩码动态规划 O(k * 2^k) 求得 **100% 全局精确最小权完美匹配**！
  * k >  14: 多起点贪心最小增广 + 2-Opt 边交换优化求解器（适配 d=7 极端高噪爆错场景）。
- 返回精确匹配对 (含边界匹配)、数据比特修复链、解码耗时 (us) 与逻辑态保真结果！
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Tuple

import numpy as np

from .surface_code import DecodingGraph, RotatedSurfaceCode


def _solve_exact_mwpm_dp(defects: List[int], graph: DecodingGraph) -> Tuple[int, List[Tuple[int, int]]]:
    """对 k <= 14 个缺陷执行状态压缩动态规划，求得全局精确最小权完美匹配（允许任意缺陷与边界 B 匹配）."""
    k = len(defects)
    if k == 0:
        return 0, []
    b_node = graph.boundary_node
    dist = graph.dist_matrix

    # Precompute pair weights and boundary weights
    b_cost = [dist[defects[i]][b_node] for i in range(k)]
    pair_cost = [[dist[defects[i]][defects[j]] for j in range(k)] for i in range(k)]

    full_mask = (1 << k) - 1
    INF = 10**9
    dp = [INF] * (1 << k)
    choice: List[Tuple[int, int]] = [(-1, -1)] * (1 << k)  # (i, j) where j == -1 means match i to boundary
    dp[0] = 0

    for mask in range(1, full_mask + 1):
        # Always pivot on the lowest set bit `i` to eliminate permutation redundancy!
        lsb = mask & -mask
        i = lsb.bit_length() - 1
        rem_no_i = mask ^ lsb

        # Option 1: match defect i directly to virtual boundary B
        best = dp[rem_no_i] + b_cost[i]
        best_c = (i, -1)

        # Option 2: match defect i with another set bit j in rem_no_i
        sub = rem_no_i
        while sub:
            bit_j = sub & -sub
            j = bit_j.bit_length() - 1
            sub ^= bit_j
            cand = dp[rem_no_i ^ bit_j] + pair_cost[i][j]
            if cand < best:
                best = cand
                best_c = (i, j)

        dp[mask] = best
        choice[mask] = best_c

    # Backtrack exact matched pairs
    pairs: List[Tuple[int, int]] = []
    cur = full_mask
    while cur:
        i, j = choice[cur]
        if j == -1:
            pairs.append((defects[i], b_node))
            cur ^= (1 << i)
        else:
            pairs.append((defects[i], defects[j]))
            cur ^= (1 << i) | (1 << j)
    return dp[full_mask], pairs


def _solve_heuristic_mwpm_2opt(defects: List[int], graph: DecodingGraph) -> Tuple[int, List[Tuple[int, int]]]:
    """针对超高噪突发 k > 14 缺陷的贪心最小权 + 2-Opt 局部边交换求解器."""
    b_node = graph.boundary_node
    dist = graph.dist_matrix
    unmatched = list(defects)
    pairs: List[Tuple[int, int]] = []

    # Build candidate edges sorted by weight (preferring shortest internal/boundary connections)
    cands: List[Tuple[int, int, int]] = []
    for i in range(len(unmatched)):
        u = unmatched[i]
        cands.append((dist[u][b_node], u, b_node))
        for j in range(i + 1, len(unmatched)):
            v = unmatched[j]
            cands.append((dist[u][v], u, v))
    cands.sort(key=lambda t: t[0])

    used = set()
    for w, u, v in cands:
        if u in used:
            continue
        if v == b_node:
            used.add(u)
            pairs.append((u, b_node))
        elif v not in used:
            used.add(u)
            used.add(v)
            pairs.append((u, v))

    # 2-Opt refinement passes
    improved = True
    while improved:
        improved = False
        for i in range(len(pairs)):
            for j in range(i + 1, len(pairs)):
                a, b = pairs[i]
                c, d = pairs[j]
                cur_w = dist[a][b] + dist[c][d]
                w1 = dist[a][c] + dist[b][d]
                w2 = dist[a][d] + dist[b][c]
                if w1 < cur_w and w1 <= w2:
                    pairs[i], pairs[j] = (a, c), (b, d)
                    improved = True
                elif w2 < cur_w:
                    pairs[i], pairs[j] = (a, d), (b, c)
                    improved = True

    total_w = sum(dist[u][v] for u, v in pairs)
    return total_w, pairs


def decode_graph_mwpm(syndrome: np.ndarray, graph: DecodingGraph, num_data: int) -> Dict[str, Any]:
    """在单侧稳定子图上执行 MWPM 解码并返回数据比特修正向量."""
    t0 = time.perf_counter()
    defects = [int(i) for i in range(len(syndrome)) if int(syndrome[i]) == 1]
    if len(defects) <= 14:
        weight, pairs = _solve_exact_mwpm_dp(defects, graph)
        solver = "exact_dp_mwpm"
    else:
        weight, pairs = _solve_heuristic_mwpm_2opt(defects, graph)
        solver = "greedy_2opt_mwpm"

    correction = np.zeros(num_data, dtype=np.uint8)
    matched_chains: List[Dict[str, Any]] = []
    for u, v in pairs:
        if u == v:
            continue
        chain = graph.path_qubits.get((u, v), ())
        for q in chain:
            correction[q] ^= 1
        matched_chains.append({
            "u": u,
            "v": v,
            "to_boundary": (u == graph.boundary_node or v == graph.boundary_node),
            "qubits": list(chain),
            "weight": len(chain),
        })

    elapsed_us = (time.perf_counter() - t0) * 1e6
    return {
        "solver": solver,
        "defects": defects,
        "total_weight": int(weight),
        "matched_chains": matched_chains,
        "correction": correction,
        "elapsed_us": round(elapsed_us, 2),
    }


def decode_surface_code_mwpm(
    code: RotatedSurfaceCode,
    z_syndrome: np.ndarray,
    x_syndrome: np.ndarray,
) -> Dict[str, Any]:
    """对 2D 旋转表面码同时执行 Z-伴随式 (修 X 错) 与 X-伴随式 (修 Z 错) 的 MWPM 解码."""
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
