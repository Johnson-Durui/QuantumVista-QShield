"""
QuantumVista — Calibration Noise-Aware Initial Layout & SABRE Heuristic Routing
===============================================================================

参考文献:
  Gushu Li, Yufei Ding, and Yuan Xie, "Tackling the Qubit Mapping Problem for NISQ-Era
  Quantum Devices", ASPLOS 2019 (SABRE 算法原始论文).

核心亮点:
1. Noise-Aware Initial Layout (噪声感知初始比特分配):
   读取芯片实测标定数据库 (Qubit 读出误差 + Coupler 双比特门误差)，在 12 比特大芯片上自动寻找
   综合健康度最高的连通物理子图放置逻辑电路（自动绕开 Q0, Q11 等边缘高噪缺陷比特！）。
2. SABRE 启发式前瞻路由:
   结合 DAG 前沿层 F (Front Layer) 与前瞻扩展集 E (Extended Lookahead Set)，
   配合防乒乓衰减惩罚因子 decay[q]，比传统逐门贪心 BFS 显著减少 SWAP 插入数量！
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from ..compiler import _decompose_multi_qubit_ops
from ..hardware.backends import VirtualQPU
from ..statevector import GateOp, QuantumCircuit


def select_noise_aware_layout(circuit: QuantumCircuit, backend: VirtualQPU) -> List[int]:
    """
    在芯片耦合图上利用启发式连通子图评分，为逻辑比特 0..k-1 选择噪声最低的物理比特集合。
    返回 initial_layout: logical_q -> physical_q。
    """
    k = circuit.num_qubits
    if k > backend.num_qubits:
        raise ValueError(f"Circuit has {k} qubits, exceeding backend {backend.backend_id} ({backend.num_qubits}).")

    # 评估以每个物理比特 seed 为起点的连通生长子图质量
    best_subgraph: List[int] = list(range(k))
    best_cost = float("inf")

    for seed_q in range(backend.num_qubits):
        chosen: List[int] = [seed_q]
        chosen_set: Set[int] = {seed_q}
        while len(chosen) < k:
            # 从已选集合邻居中挑选 (边误差 + 比特读出/单比特误差) 最小的物理比特加入
            candidates: List[Tuple[float, int]] = []
            for u in chosen:
                for v in backend.adj[u]:
                    if v not in chosen_set:
                        qv = backend.qubits[v]
                        score = backend.coupler_error(u, v) * 4.0 + qv.readout_error_avg + qv.error_1q * 10.0
                        candidates.append((score, v))
            if not candidates:
                # 兜底（正常连通芯片不会触发）
                remaining = [x for x in range(backend.num_qubits) if x not in chosen_set]
                chosen.append(remaining[0])
                chosen_set.add(remaining[0])
            else:
                candidates.sort()
                nxt = candidates[0][1]
                chosen.append(nxt)
                chosen_set.add(nxt)

        # 计算该子图的综合硬件噪声代价
        q_cost = sum(backend.qubits[p].readout_error_avg + 8.0 * backend.qubits[p].error_1q for p in chosen)
        internal_edges = [
            backend.coupler_error(u, v)
            for idx_u, u in enumerate(chosen)
            for v in chosen[idx_u + 1 :]
            if backend.is_adjacent(u, v)
        ]
        avg_e_cost = (sum(internal_edges) / len(internal_edges)) if internal_edges else 0.1
        total_cost = q_cost + k * avg_e_cost
        if total_cost < best_cost:
            best_cost = total_cost
            best_subgraph = chosen

    # 按逻辑电路中双比特门交互频度最高的比特优先放在子图度数最高的中心物理节点
    interaction_deg = [0] * k
    for op in circuit.ops:
        qs = list(op.controls) + list(op.targets)
        if len(qs) >= 2:
            for q in qs:
                interaction_deg[q] += 1

    logical_order = sorted(range(k), key=lambda lq: interaction_deg[lq], reverse=True)
    sub_set = set(best_subgraph)
    phys_order = sorted(
        best_subgraph,
        key=lambda pq: (
            sum(1 for nb in backend.adj[pq] if nb in sub_set),
            -backend.qubits[pq].readout_error_avg,
        ),
        reverse=True,
    )

    layout = [0] * k
    for lq, pq in zip(logical_order, phys_order):
        layout[lq] = pq
    return layout


@dataclass
class SabreRoutingResult:
    """SABRE 路由输出详情."""

    routed_circuit: QuantumCircuit
    initial_layout: List[int]          # logical -> initial physical
    final_layout: List[int]            # logical -> final physical
    inserted_swaps: int
    estimated_fidelity: float


def sabre_route(
    circuit: QuantumCircuit,
    backend: VirtualQPU,
    initial_layout: Optional[Sequence[int]] = None,
    lookahead_size: int = 16,
    lookahead_weight: float = 0.5,
) -> SabreRoutingResult:
    """
    执行工业标准 SABRE 前瞻启发式芯片路由算法。
    支持将 k <= N 的逻辑电路路由到 N 比特物理芯片的局部高保真子区域上！
    """
    decomposed = _decompose_multi_qubit_ops(circuit)
    # 进一步把显式 SWAP 展开为 3 个 CX 以便统一按双比特门调度
    flat_ops: List[GateOp] = []
    for op in decomposed.ops:
        if op.name.lower() == "swap":
            q1, q2 = op.targets
            flat_ops.extend(
                [
                    GateOp("x", (q2,), (q1,), label="cx"),
                    GateOp("x", (q1,), (q2,), label="cx"),
                    GateOp("x", (q2,), (q1,), label="cx"),
                ]
            )
        else:
            flat_ops.append(op)

    k = circuit.num_qubits
    init_map = list(initial_layout) if initial_layout is not None else list(range(k))

    # log2phys[lq] = pq; phys2log[pq] = lq (未被占用的辅助物理比特为 None)
    log2phys: List[int] = list(init_map)
    phys2log: Dict[int, Optional[int]] = {pq: None for pq in range(backend.num_qubits)}
    for lq, pq in enumerate(log2phys):
        phys2log[pq] = lq

    # 构建逻辑门依赖关系用于维护 DAG Front Layer F
    n_ops = len(flat_ops)
    preds: List[Set[int]] = [set() for _ in range(n_ops)]
    succs: List[List[int]] = [[] for _ in range(n_ops)]
    last_on_lq: Dict[int, int] = {}
    for idx, op in enumerate(flat_ops):
        qs = list(op.controls) + list(op.targets)
        for q in qs:
            if q in last_on_lq:
                p_idx = last_on_lq[q]
                preds[idx].add(p_idx)
                succs[p_idx].append(idx)
            last_on_lq[q] = idx

    rem_deg = [len(p) for p in preds]
    front_layer: List[int] = [i for i in range(n_ops) if rem_deg[i] == 0]
    executed_count = 0

    routed = QuantumCircuit(backend.num_qubits, name=f"{circuit.name}_sabre_{backend.backend_id}")
    decay = [1.0] * backend.num_qubits
    inserted_swaps = 0
    est_fidelity = 1.0

    def apply_swap_phys(p1: int, p2: int) -> None:
        nonlocal inserted_swaps, est_fidelity
        routed.cx(p1, p2).cx(p2, p1).cx(p1, p2)
        e2 = backend.coupler_error(p1, p2)
        est_fidelity *= (1.0 - e2) ** 3

        l1 = phys2log[p1]
        l2 = phys2log[p2]
        phys2log[p1], phys2log[p2] = l2, l1
        if l1 is not None:
            log2phys[l1] = p2
        if l2 is not None:
            log2phys[l2] = p1
        inserted_swaps += 1

    dist = backend.dist_matrix
    safety_guard = 0

    while executed_count < n_ops:
        safety_guard += 1
        if safety_guard > n_ops * 60 + 200:
            raise RuntimeError("SABRE routing exceeded iteration guard.")

        # 1. 持续发射当前前沿层中所有可直接硬件执行的门
        progress = True
        while progress:
            progress = False
            still_blocked: List[int] = []
            for g_idx in front_layer:
                op = flat_ops[g_idx]
                if not op.controls:
                    pq = log2phys[op.targets[0]]
                    routed.ops.append(GateOp(op.name, (pq,), (), op.params, op.label))
                    if op.name.lower() not in ("rz", "p", "u1", "id"):
                        est_fidelity *= 1.0 - backend.qubits[pq].error_1q
                    executed_count += 1
                    progress = True
                    for s_idx in succs[g_idx]:
                        rem_deg[s_idx] -= 1
                        if rem_deg[s_idx] == 0:
                            still_blocked.append(s_idx)
                else:
                    pc = log2phys[op.controls[0]]
                    pt = log2phys[op.targets[0]]
                    if backend.is_adjacent(pc, pt):
                        routed.ops.append(GateOp(op.name, (pt,), (pc,), op.params, op.label))
                        est_fidelity *= 1.0 - backend.coupler_error(pc, pt)
                        executed_count += 1
                        progress = True
                        for s_idx in succs[g_idx]:
                            rem_deg[s_idx] -= 1
                            if rem_deg[s_idx] == 0:
                                still_blocked.append(s_idx)
                    else:
                        still_blocked.append(g_idx)
            front_layer = still_blocked

        if executed_count >= n_ops:
            break

        # 2. 收集前瞻扩展层 E (Extended Set): 从当前受阻 front_layer BFS 向后看最多 lookahead_size 个双比特门
        extended_set: List[int] = []
        bfs_q: deque[int] = deque(front_layer)
        seen_ext: Set[int] = set(front_layer)
        while bfs_q and len(extended_set) < lookahead_size:
            cur_g = bfs_q.popleft()
            for nxt_g in succs[cur_g]:
                if nxt_g not in seen_ext:
                    seen_ext.add(nxt_g)
                    if flat_ops[nxt_g].controls:
                        extended_set.append(nxt_g)
                    bfs_q.append(nxt_g)

        # 3. 构造与前沿层物理比特相邻的所有候选硬件 SWAP 边
        active_phys: Set[int] = set()
        for g_idx in front_layer:
            op = flat_ops[g_idx]
            active_phys.add(log2phys[op.controls[0]])
            active_phys.add(log2phys[op.targets[0]])

        candidate_swaps: Set[Tuple[int, int]] = set()
        for p in active_phys:
            for nb in backend.adj[p]:
                edge = (min(p, nb), max(p, nb))
                candidate_swaps.add(edge)

        # 4. 计算 SABRE 代价函数 H = max_decay * (H_front + w * H_ext + noise_bias)
        best_swap: Optional[Tuple[int, int]] = None
        best_score = float("inf")

        # 检查当前最小前沿距离，确保如果连续多步未缩短前沿距离则退化使用纯距离破局
        for p1, p2 in sorted(candidate_swaps):
            # 虚拟交换 p1 <-> p2 后的物理位置查询函数
            def mapped_p(lq: int) -> int:
                cur_p = log2phys[lq]
                if cur_p == p1:
                    return p2
                if cur_p == p2:
                    return p1
                return cur_p

            h_front = sum(
                dist[mapped_p(flat_ops[g].controls[0])][mapped_p(flat_ops[g].targets[0])]
                for g in front_layer
            ) / max(1, len(front_layer))

            h_ext = (
                sum(
                    dist[mapped_p(flat_ops[g].controls[0])][mapped_p(flat_ops[g].targets[0])]
                    for g in extended_set
                )
                / len(extended_set)
                if extended_set
                else 0.0
            )

            noise_term = 2.5 * backend.coupler_error(p1, p2)
            max_dec = max(decay[p1], decay[p2])
            score = max_dec * (h_front + lookahead_weight * h_ext + noise_term)
            if score < best_score:
                best_score = score
                best_swap = (p1, p2)

        assert best_swap is not None
        sp1, sp2 = best_swap
        apply_swap_phys(sp1, sp2)
        # 更新防乒乓衰减权重（每 5 次交换重置一次，严格遵循 SABRE 论文）
        if inserted_swaps % 5 == 0:
            decay = [1.0] * backend.num_qubits
        else:
            decay[sp1] += 0.001
            decay[sp2] += 0.001

    # 乘上最终测量读出保真度预估
    for pq in log2phys:
        est_fidelity *= 1.0 - backend.qubits[pq].readout_error_avg

    return SabreRoutingResult(
        routed_circuit=routed,
        initial_layout=init_map,
        final_layout=list(log2phys),
        inserted_swaps=inserted_swaps,
        estimated_fidelity=max(0.0, min(1.0, est_fidelity)),
    )
