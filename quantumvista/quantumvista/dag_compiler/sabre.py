"""Initial layout by error rates, and SABRE routing.

Routing follows G. Li, Y. Ding and Y. Xie, "Tackling the qubit mapping problem for NISQ-era quantum
devices", ASPLOS 2019: SWAPs are chosen by the distance of the gates in the front layer plus a weighted
lookahead set, with a decay factor that keeps the same qubits from being swapped back and forth.

The layout pass grows connected sets of physical qubits and takes the one with the lowest summed readout and
coupler error rates.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from ..hardware.backends import VirtualQPU
from ..statevector import GateOp, QuantumCircuit
from .decompose import decompose_to_cx


def select_noise_aware_layout(circuit: QuantumCircuit, backend: VirtualQPU) -> List[int]:
    """Physical qubit for every logical qubit, chosen by the error rates of the device.

    Grows one connected set from every physical qubit, always adding the neighbour with the lowest error rates,
    keeps the best set, and puts the logical qubits with the most two-qubit gates on its best-connected members.
    """
    k = circuit.num_qubits
    if k > backend.num_qubits:
        raise ValueError(f"Circuit has {k} qubits, exceeding backend {backend.backend_id} ({backend.num_qubits}).")

    best_subgraph: List[int] = list(range(k))
    best_cost = float("inf")

    for seed_q in range(backend.num_qubits):
        chosen: List[int] = [seed_q]
        chosen_set: Set[int] = {seed_q}
        while len(chosen) < k:
            candidates: List[Tuple[float, int]] = []
            for u in chosen:
                for v in backend.adj[u]:
                    if v not in chosen_set:
                        qv = backend.qubits[v]
                        score = backend.coupler_error(u, v) * 4.0 + qv.readout_error_avg + qv.error_1q * 10.0
                        candidates.append((score, v))
            if not candidates:
                # Only possible on a disconnected device.
                remaining = [x for x in range(backend.num_qubits) if x not in chosen_set]
                chosen.append(remaining[0])
                chosen_set.add(remaining[0])
            else:
                candidates.sort()
                nxt = candidates[0][1]
                chosen.append(nxt)
                chosen_set.add(nxt)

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


def estimate_fidelity(circuit: QuantumCircuit, backend: VirtualQPU, measured: Sequence[int]) -> float:
    """Product of (1 - error rate) over the gates of a routed circuit and the readout of the measured qubits.

    RZ and P count as free. This is a figure of merit for comparing layouts, not the result of a simulation.
    """
    value = 1.0
    for op in circuit.ops:
        qubits = (*op.controls, *op.targets)
        if len(qubits) == 2:
            value *= 1.0 - backend.coupler_error(*qubits)
        elif op.name.lower() not in ("rz", "p", "u1", "id"):
            value *= 1.0 - backend.qubits[qubits[0]].error_1q
    for q in measured:
        value *= 1.0 - backend.qubits[q].readout_error_avg
    return value


@dataclass
class SabreRoutingResult:
    """A routed circuit and where the logical qubits started and ended."""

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
    """Insert SWAPs so that every CX acts on coupled qubits. The result is a circuit on all qubits of the device."""
    flat_ops: List[GateOp] = decompose_to_cx(circuit).ops

    k = circuit.num_qubits
    init_map = list(initial_layout) if initial_layout is not None else list(range(k))

    # log2phys[logical] = physical; phys2log[physical] = logical, or None if the qubit is not used.
    log2phys: List[int] = list(init_map)
    phys2log: Dict[int, Optional[int]] = {pq: None for pq in range(backend.num_qubits)}
    for lq, pq in enumerate(log2phys):
        phys2log[pq] = lq

    # Dependencies between the gates; the front layer holds the gates whose predecessors are done.
    n_ops = len(flat_ops)
    preds: List[Set[int]] = [set() for _ in range(n_ops)]
    succs: List[List[int]] = [[] for _ in range(n_ops)]
    last_on_lq: Dict[int, int] = {}
    for idx, op in enumerate(flat_ops):
        qs = list(op.controls) + list(op.targets)
        for q in qs:
            if q in last_on_lq and last_on_lq[q] not in preds[idx]:
                preds[idx].add(last_on_lq[q])
                succs[last_on_lq[q]].append(idx)
            last_on_lq[q] = idx

    rem_deg = [len(p) for p in preds]
    front_layer: List[int] = [i for i in range(n_ops) if rem_deg[i] == 0]
    executed_count = 0

    routed = QuantumCircuit(backend.num_qubits, name=f"{circuit.name}_sabre_{backend.backend_id}")
    decay = [1.0] * backend.num_qubits
    inserted_swaps = 0

    def apply_swap_phys(p1: int, p2: int) -> None:
        nonlocal inserted_swaps
        routed.cx(p1, p2).cx(p2, p1).cx(p1, p2)
        l1 = phys2log[p1]
        l2 = phys2log[p2]
        phys2log[p1], phys2log[p2] = l2, l1
        if l1 is not None:
            log2phys[l1] = p2
        if l2 is not None:
            log2phys[l2] = p1
        inserted_swaps += 1

    dist = backend.dist_matrix
    swaps_since_progress = 0

    while executed_count < n_ops:
        # Emit every gate of the front layer that can run where its qubits are now.
        progress = True
        while progress:
            progress = False
            still_blocked: List[int] = []
            for g_idx in front_layer:
                op = flat_ops[g_idx]
                if not op.controls:
                    pq = log2phys[op.targets[0]]
                    routed.ops.append(GateOp(op.name, (pq,), (), op.params, op.label))
                    executed_count += 1
                    progress = True
                    swaps_since_progress = 0
                    for s_idx in succs[g_idx]:
                        rem_deg[s_idx] -= 1
                        if rem_deg[s_idx] == 0:
                            still_blocked.append(s_idx)
                else:
                    pc = log2phys[op.controls[0]]
                    pt = log2phys[op.targets[0]]
                    if backend.is_adjacent(pc, pt):
                        routed.ops.append(GateOp(op.name, (pt,), (pc,), op.params, op.label))
                        executed_count += 1
                        progress = True
                        swaps_since_progress = 0
                        for s_idx in succs[g_idx]:
                            rem_deg[s_idx] -= 1
                            if rem_deg[s_idx] == 0:
                                still_blocked.append(s_idx)
                    else:
                        still_blocked.append(g_idx)
            front_layer = still_blocked

        if executed_count >= n_ops:
            break

        # The heuristic can run in circles. After many SWAPs without a gate, bring one blocked gate together directly.
        if swaps_since_progress >= 3 * backend.num_qubits:
            op = flat_ops[front_layer[0]]
            pc, pt = log2phys[op.controls[0]], log2phys[op.targets[0]]
            while dist[pc][pt] > 1:
                step = min(backend.adj[pc], key=lambda nb: (dist[nb][pt], nb))
                apply_swap_phys(pc, step)
                pc = step
            continue

        # Lookahead: the next CX gates behind the blocked ones, at most lookahead_size.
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

        # Candidate SWAPs: every coupling that touches a qubit of a blocked gate.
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

        # Score = decay * (mean distance in the front layer + weight * mean distance ahead + error rate of the SWAP).
        best_swap: Optional[Tuple[int, int]] = None
        best_score = float("inf")

        for p1, p2 in sorted(candidate_swaps):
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
        swaps_since_progress += 1
        # The decay keeps the same qubits from being swapped back and forth; it is reset every five SWAPs.
        if inserted_swaps % 5 == 0:
            decay = [1.0] * backend.num_qubits
        else:
            decay[sp1] += 0.001
            decay[sp2] += 0.001

    return SabreRoutingResult(
        routed_circuit=routed,
        initial_layout=init_map,
        final_layout=list(log2phys),
        inserted_swaps=inserted_swaps,
        estimated_fidelity=estimate_fidelity(routed, backend, log2phys),
    )
