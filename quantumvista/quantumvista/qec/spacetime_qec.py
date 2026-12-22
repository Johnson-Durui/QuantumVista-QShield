"""
QuantumVista Cloud v4.0 QEC — 3D Spacetime Multi-Round Fault-Tolerant Surface Code Simulator
============================================================================================

真实超导量子芯片在提取表面码伴随式时，辅助比特测量本身也会以概率 q 发生读出翻转 (Phenomenological Noise)。
若仅做单轮解码，一次测量错误就会误导解码器施加错误的数据比特翻转！
本模块实现完整的 R 轮三维时空伴随式差分图 (x, y, t)：
  - 轮次 t = 0..R-1：每轮先施加数据比特错误 (p)，提取稳定子伴随式并注入测量翻转噪声 (q)；
  - 最终轮 R：无噪完美读出以闭合时间边界；
  - 时空缺陷 (Detection Events): D[t] = S[t] XOR S[t-1]；
  - 3D 最小权完美匹配（空间距离 |Δx|+|Δy| + 时间距离 |Δt|）将时间轴上成对出现的测量错误消除，
    仅将空间链投影叠加至最终数据修正向量！
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Tuple

import numpy as np

from .surface_code import RotatedSurfaceCode


def _solve_3d_spacetime_matching(
    defects: List[Tuple[int, int]],  # (t_round, stab_id)
    dist_2d: List[List[int]],
    boundary_node: int,
) -> List[Tuple[Tuple[int, int], Tuple[int, int]]]:
    """在 3D 时空图 (t, stab_id) 上求解缺陷最小权完美匹配（空间边 + 时间边 + 空间边界）."""
    k = len(defects)
    if k == 0:
        return []

    def d3(a: Tuple[int, int], b: Tuple[int, int]) -> int:
        return abs(a[0] - b[0]) + dist_2d[a[1]][b[1]]

    b_costs = [dist_2d[s][boundary_node] for _, s in defects]

    if k <= 14:
        full = (1 << k) - 1
        INF = 10**9
        dp = [INF] * (1 << k)
        choice: List[Tuple[int, int]] = [(-1, -1)] * (1 << k)
        dp[0] = 0
        p_cost = [[d3(defects[i], defects[j]) for j in range(k)] for i in range(k)]
        for mask in range(1, full + 1):
            lsb = mask & -mask
            i = lsb.bit_length() - 1
            rem = mask ^ lsb
            best = dp[rem] + b_costs[i]
            bc = (i, -1)
            sub = rem
            while sub:
                bj = sub & -sub
                j = bj.bit_length() - 1
                sub ^= bj
                cand = dp[rem ^ bj] + p_cost[i][j]
                if cand < best:
                    best = cand
                    bc = (i, j)
            dp[mask] = best
            choice[mask] = bc

        pairs: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []
        cur = full
        while cur:
            i, j = choice[cur]
            if j == -1:
                pairs.append((defects[i], (defects[i][0], boundary_node)))
                cur ^= (1 << i)
            else:
                pairs.append((defects[i], defects[j]))
                cur ^= (1 << i) | (1 << j)
        return pairs

    # Greedy fallback for large burst defect counts
    cands: List[Tuple[int, int, int]] = []
    for i in range(k):
        cands.append((b_costs[i], i, -1))
        for j in range(i + 1, k):
            cands.append((d3(defects[i], defects[j]), i, j))
    cands.sort()
    used = set()
    pairs = []
    for _, i, j in cands:
        if i in used:
            continue
        if j == -1:
            used.add(i)
            pairs.append((defects[i], (defects[i][0], boundary_node)))
        elif j not in used:
            used.add(i)
            used.add(j)
            pairs.append((defects[i], defects[j]))
    return pairs


def simulate_3d_spacetime_surface_code(
    distance: int = 3,
    rounds: int = 3,
    data_error_rate: float = 0.015,
    meas_error_rate: float = 0.015,
    trials: int = 200,
    seed: int = 2026,
) -> Dict[str, Any]:
    """执行 R 轮含测量噪声的 3D 时空表面码容错纠错蒙特卡洛仿真."""
    t0 = time.perf_counter()
    code = RotatedSurfaceCode(distance=distance)
    rng = np.random.default_rng(seed)
    n_z = len(code.z_plaquettes)
    b_node = code.z_graph.boundary_node
    logical_failures = 0
    total_spacetime_defects = 0
    timelike_meas_matches = 0

    for _ in range(trials):
        cum_x = np.zeros(code.num_data, dtype=np.uint8)
        noisy_syns = np.zeros((rounds + 1, n_z), dtype=np.uint8)

        for r in range(rounds):
            # Per-round data X errors accumulate
            step_err = (rng.random(code.num_data) < data_error_rate).astype(np.uint8)
            cum_x ^= step_err
            true_syn = (code.hz @ cum_x) % 2
            meas_flip = (rng.random(n_z) < meas_error_rate).astype(np.uint8)
            noisy_syns[r] = true_syn ^ meas_flip

        # Final ideal readout closes spacetime boundary
        noisy_syns[rounds] = (code.hz @ cum_x) % 2

        # Extract 3D detection events: diff[r] = S[r] ^ S[r-1]
        defects: List[Tuple[int, int]] = []
        prev = np.zeros(n_z, dtype=np.uint8)
        for r in range(rounds + 1):
            diff = noisy_syns[r] ^ prev
            for s in range(n_z):
                if diff[s] == 1:
                    defects.append((r, s))
            prev = noisy_syns[r]
        total_spacetime_defects += len(defects)

        pairs = _solve_3d_spacetime_matching(defects, code.z_graph.dist_matrix, b_node)
        x_corr = np.zeros(code.num_data, dtype=np.uint8)
        for (t1, s1), (t2, s2) in pairs:
            if s1 == s2:
                # Pure timelike edge -> measurement error cancelled with ZERO data flip!
                timelike_meas_matches += 1
                continue
            for q in code.z_graph.path_qubits.get((s1, s2), ()):
                x_corr[q] ^= 1

        res = code.check_logical_error(cum_x, np.zeros(code.num_data, dtype=np.uint8), x_corr, np.zeros(code.num_data, dtype=np.uint8))
        if not res["logical_preserved"]:
            logical_failures += 1

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "model": "3D Spacetime Phenomenological Rotated Surface Code (Data + Measurement Noise)",
        "distance": distance,
        "syndrome_rounds": rounds,
        "data_error_rate": data_error_rate,
        "meas_error_rate": meas_error_rate,
        "trials": trials,
        "logical_error_rate": round(logical_failures / max(1, trials), 5),
        "avg_spacetime_defects_per_trial": round(total_spacetime_defects / max(1, trials), 2),
        "timelike_measurement_errors_filtered": timelike_meas_matches,
        "elapsed_ms": round(elapsed_ms, 2),
    }
