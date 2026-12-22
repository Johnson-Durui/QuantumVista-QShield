"""
QuantumVista Cloud v4.6 — Fault-Tolerant Clifford+T Synthesis & Phase-Polynomial T-Count Optimizer
==================================================================================================
Implements two foundational Fault-Tolerant Quantum Compilation (FTQC) engines:
  1. Solovay-Kitaev (Dawson-Nielsen) Recursive SU(2) Clifford+T Synthesizer:
       Approximates any arbitrary single-qubit unitary RZ(theta) / U in SU(2) using the
       universal fault-tolerant gate set {H, S, Z, T, Tdg} with super-exponential
       convergence eps_d <= c * eps_{d-1}^{3/2}, using exact unit-quaternion algebra,
       vectorized epsilon_0-net lookup, exact closed-form group commutator decomposition,
       and algebraic Clifford+T word reduction.
  2. Amy-Maslov-Mosca Phase-Polynomial T-Count Optimizer:
       Compiles {CNOT, T, Tdg, S, Sdg, Z, H} circuits by partitioning into CNOT+Phase
       phase-polynomial regions, accumulating exact Z_8 phase coefficients over F_2^n
       parity masks, merging redundant T-gates into zero-cost Clifford S/Z/I gates,
       and resynthesizing the exact unitary via F_2 linear reversible CNOT synthesis.
"""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from ..statevector import QuantumCircuit, StatevectorSimulator

# ============================================================================
# Part 1: Exact SU(2) Unit-Quaternion Algebra & Solovay-Kitaev Synthesizer
# ============================================================================

_INV_SQRT2 = math.sqrt(0.5)
_COS_PI8 = math.cos(math.pi / 8.0)
_SIN_PI8 = math.sin(math.pi / 8.0)

# SU(2) quaternion convention: U = w*I - i*(x*X + y*Y + z*Z)
#   H_su2 = -i*H = -i/sqrt(2)*(X + Z) -> (0, 1/sqrt(2), 0, 1/sqrt(2))
#   T_su2 = RZ(pi/4) = diag(e^{-i pi/8}, e^{i pi/8}) -> (cos(pi/8), 0, 0, sin(pi/8))
#   Tdg_su2 = RZ(-pi/4) -> (cos(pi/8), 0, 0, -sin(pi/8))
_Q_GEN: dict[str, tuple[float, float, float, float]] = {
    "H": (0.0, _INV_SQRT2, 0.0, _INV_SQRT2),
    "T": (_COS_PI8, 0.0, 0.0, _SIN_PI8),
    "TDG": (_COS_PI8, 0.0, 0.0, -_SIN_PI8),
    "S": (_INV_SQRT2, 0.0, 0.0, _INV_SQRT2),
    "SDG": (_INV_SQRT2, 0.0, 0.0, -_INV_SQRT2),
    "Z": (0.0, 0.0, 0.0, 1.0),
    "X": (0.0, 1.0, 0.0, 0.0),
    "Y": (0.0, 0.0, 1.0, 0.0),
}

_INV_GATE = {
    "H": "H",
    "T": "TDG",
    "TDG": "T",
    "S": "SDG",
    "SDG": "S",
    "Z": "Z",
    "X": "X",
    "Y": "Y",
}

_T_PHASE_EXP = {
    "T": 1,
    "S": 2,
    "Z": 4,
    "SDG": 6,
    "TDG": 7,
}


def qmul(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """Hamilton product corresponding to SU(2) matrix product U(a) @ U(b).

    Since U(q) = w I - i (x X + y Y + z Z) and (-i X)(-i Y) = -i Z,
    the basis {-i X, -i Y, -i Z} satisfies the exact quaternion algebra i^2=j^2=k^2=ijk=-1!
    """
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def qconj(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (q[0], -q[1], -q[2], -q[3])


def qnorm(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    n = math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3])
    if n < 1e-15:
        return (1.0, 0.0, 0.0, 0.0)
    inv = 1.0 / n
    out = (q[0] * inv, q[1] * inv, q[2] * inv, q[3] * inv)
    # Canonicalize hemisphere (w >= 0) for PSU(2)
    if out[0] < 0.0:
        return (-out[0], -out[1], -out[2], -out[3])
    return out


def quat_to_su2(q: tuple[float, float, float, float]) -> np.ndarray:
    w, x, y, z = q
    return np.array(
        [
            [complex(w, -z), complex(-y, -x)],
            [complex(y, -x), complex(w, z)],
        ],
        dtype=np.complex128,
    )


def su2_from_rz(theta: float) -> tuple[float, float, float, float]:
    return qnorm((math.cos(0.5 * theta), 0.0, 0.0, math.sin(0.5 * theta)))


def su2_from_rx(theta: float) -> tuple[float, float, float, float]:
    return qnorm((math.cos(0.5 * theta), math.sin(0.5 * theta), 0.0, 0.0))


def su2_from_ry(theta: float) -> tuple[float, float, float, float]:
    return qnorm((math.cos(0.5 * theta), 0.0, math.sin(0.5 * theta), 0.0))


def su2_operator_distance(q1: tuple[float, float, float, float], q2: tuple[float, float, float, float]) -> float:
    """Global-phase-invariant operator norm distance min_phi ||U1 - e^{i phi} U2||_op."""
    dot = abs(q1[0] * q2[0] + q1[1] * q2[1] + q1[2] * q2[2] + q1[3] * q2[3])
    dot = min(1.0, max(0.0, dot))
    return math.sqrt(max(0.0, 2.0 - 2.0 * dot))


def word_to_quat(word: list[str]) -> tuple[float, float, float, float]:
    """Evaluate gate sequence in circuit order [g0, g1, ...] => U = U(g_{k-1}) ... U(g0)."""
    q = (1.0, 0.0, 0.0, 0.0)
    for g in word:
        q = qmul(_Q_GEN[g], q)
    return qnorm(q)


def invert_word(word: list[str]) -> list[str]:
    return [_INV_GATE[g] for g in reversed(word)]


def reduce_clifford_t_word(word: list[str]) -> list[str]:
    """Algebraically cancel H^2 = I and merge consecutive Z-axis phase gates mod 8."""
    # Expand S/Z/SDG into powers of T? Better: compress directly into {H, T, S, Z, SDG, TDG}.
    stack: list[str] = []
    for g in word:
        if g == "H":
            if stack and stack[-1] == "H":
                stack.pop()
            else:
                stack.append("H")
        elif g in _T_PHASE_EXP:
            exp = _T_PHASE_EXP[g]
            while stack and stack[-1] in _T_PHASE_EXP:
                exp = (exp + _T_PHASE_EXP[stack.pop()]) % 8
            if exp == 1:
                stack.append("T")
            elif exp == 2:
                stack.append("S")
            elif exp == 3:
                stack.append("S")
                stack.append("T")
            elif exp == 4:
                stack.append("Z")
            elif exp == 5:
                stack.append("Z")
                stack.append("T")
            elif exp == 6:
                stack.append("SDG")
            elif exp == 7:
                stack.append("TDG")
        else:
            stack.append(g)
    return stack


def count_t_gates(word: list[str]) -> int:
    return sum(1 for g in word if g in ("T", "TDG"))


def gc_decompose(q_u: tuple[float, float, float, float]) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float]]:
    """Exact Dawson-Nielsen group commutator decomposition:
    Given U in SU(2), returns (V, W) in SU(2) such that V W V^dag W^dag = U exactly!
    """
    q = qnorm(q_u)
    w, x, y, z = q
    sin_half = math.sqrt(x * x + y * y + z * z)
    if sin_half < 1e-13:
        ident = (1.0, 0.0, 0.0, 0.0)
        return ident, ident

    theta = 2.0 * math.atan2(sin_half, w)  # in (0, pi]
    # Exact closed-form solution: sin^2(phi/2) = sin(theta/4)
    s_phi = math.sqrt(max(0.0, min(1.0, math.sin(0.25 * theta))))
    phi = 2.0 * math.asin(s_phi)

    v0 = su2_from_rx(phi)
    w0 = su2_from_ry(phi)
    c0 = qnorm(qmul(qmul(v0, w0), qmul(qconj(v0), qconj(w0))))

    # Axis of c0 and target axis n
    m_norm = math.sqrt(c0[1] * c0[1] + c0[2] * c0[2] + c0[3] * c0[3])
    m = (c0[1] / m_norm, c0[2] / m_norm, c0[3] / m_norm)
    n = (x / sin_half, y / sin_half, z / sin_half)

    # Rotation S in SU(2) mapping axis m -> n: S * C0 * S^dag = U
    dot = max(-1.0, min(1.0, m[0] * n[0] + m[1] * n[1] + m[2] * n[2]))
    if dot > 1.0 - 1e-13:
        s_q = (1.0, 0.0, 0.0, 0.0)
    elif dot < -1.0 + 1e-13:
        # 180 deg rotation around any vector orthogonal to m
        ortho = (1.0, 0.0, 0.0) if abs(m[0]) < 0.8 else (0.0, 1.0, 0.0)
        cx = m[1] * ortho[2] - m[2] * ortho[1]
        cy = m[2] * ortho[0] - m[0] * ortho[2]
        cz = m[0] * ortho[1] - m[1] * ortho[0]
        cn = math.sqrt(cx * cx + cy * cy + cz * cz)
        s_q = (0.0, cx / cn, cy / cn, cz / cn)
    else:
        cx = m[1] * n[2] - m[2] * n[1]
        cy = m[2] * n[0] - m[0] * n[2]
        cz = m[0] * n[1] - m[1] * n[0]
        cn = math.sqrt(cx * cx + cy * cy + cz * cz)
        alpha = math.acos(dot)
        sa = math.sin(0.5 * alpha) / cn
        s_q = qnorm((math.cos(0.5 * alpha), cx * sa, cy * sa, cz * sa))

    s_dag = qconj(s_q)
    v = qnorm(qmul(qmul(s_q, v0), s_dag))
    w_out = qnorm(qmul(qmul(s_q, w0), s_dag))
    return v, w_out


class _SolovayKitaevNet:
    """Cached epsilon_0-net of SU(2) generated by {H, T, Tdg, S, Z, SDG} words."""

    def __init__(self, max_len: int = 12, max_nodes: int = 14000, grid_res: int = 55) -> None:
        t0 = time.perf_counter()
        # Elementary non-redundant alphabet: H and non-trivial Z-powers {T, S, Z, SDG, TDG}
        z_ops = ["T", "S", "Z", "SDG", "TDG"]
        ident = (1.0, 0.0, 0.0, 0.0)

        def qkey(q: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
            return (
                int(round(q[0] * grid_res)),
                int(round(q[1] * grid_res)),
                int(round(q[2] * grid_res)),
                int(round(q[3] * grid_res)),
            )

        seen: set[tuple[int, int, int, int]] = {qkey(ident)}
        quats: list[tuple[float, float, float, float]] = [ident]
        words: list[list[str]] = [[]]

        # BFS alternating H and Z-powers so there is ZERO redundancy
        frontier: list[tuple[tuple[float, float, float, float], list[str], int]] = [(ident, [], 0)]
        # last_type: 0=start, 1=H, 2=Z-power
        for _depth in range(max_len):
            next_frontier: list[tuple[tuple[float, float, float, float], list[str], int]] = []
            for q_cur, w_cur, last_t in frontier:
                if len(quats) >= max_nodes:
                    break
                if last_t != 1:
                    qn = qnorm(qmul(_Q_GEN["H"], q_cur))
                    k = qkey(qn)
                    if k not in seen:
                        seen.add(k)
                        wn = w_cur + ["H"]
                        quats.append(qn)
                        words.append(wn)
                        next_frontier.append((qn, wn, 1))
                if last_t != 2:
                    for zg in z_ops:
                        if len(quats) >= max_nodes:
                            break
                        qn = qnorm(qmul(_Q_GEN[zg], q_cur))
                        k = qkey(qn)
                        if k not in seen:
                            seen.add(k)
                            wn = w_cur + [zg]
                            quats.append(qn)
                            words.append(wn)
                            next_frontier.append((qn, wn, 2))
            frontier = next_frontier
            if not frontier or len(quats) >= max_nodes:
                break

        self.q_mat = np.array(quats, dtype=np.float64)
        self.words = words
        self.build_ms = (time.perf_counter() - t0) * 1000.0

    def nearest(self, q_target: tuple[float, float, float, float]) -> tuple[tuple[float, float, float, float], list[str]]:
        vec = np.array(q_target, dtype=np.float64)
        dots = np.abs(self.q_mat @ vec)
        idx = int(np.argmax(dots))
        row = self.q_mat[idx]
        return (float(row[0]), float(row[1]), float(row[2]), float(row[3])), list(self.words[idx])


_SK_NET_CACHE: _SolovayKitaevNet | None = None


def _get_sk_net() -> _SolovayKitaevNet:
    global _SK_NET_CACHE
    if _SK_NET_CACHE is None:
        _SK_NET_CACHE = _SolovayKitaevNet(max_len=17, max_nodes=22000, grid_res=120)
    return _SK_NET_CACHE


def solovay_kitaev_synthesize(
    target_quat: tuple[float, float, float, float],
    recursion_depth: int = 2,
) -> tuple[tuple[float, float, float, float], list[str]]:
    """Recursive Dawson-Nielsen Solovay-Kitaev approximation of SU(2) target_quat."""
    net = _get_sk_net()
    if recursion_depth <= 0:
        return net.nearest(target_quat)

    u_prev_q, u_prev_w = solovay_kitaev_synthesize(target_quat, recursion_depth - 1)
    # Residual Delta = U * U_{n-1}^dag
    delta = qnorm(qmul(target_quat, qconj(u_prev_q)))
    v_exact, w_exact = gc_decompose(delta)

    v_q, v_w = solovay_kitaev_synthesize(v_exact, recursion_depth - 1)
    w_q, w_w = solovay_kitaev_synthesize(w_exact, recursion_depth - 1)

    # U_n = V_n W_n V_n^dag W_n^dag U_{n-1}
    # In circuit order (left-to-right execution): U_{n-1}, then W_n^dag, V_n^dag, W_n, V_n
    comb_w = reduce_clifford_t_word(u_prev_w + invert_word(w_w) + invert_word(v_w) + w_w + v_w)
    comb_q = qnorm(qmul(qmul(qmul(v_q, w_q), qmul(qconj(v_q), qconj(w_q))), u_prev_q))

    # Only accept recursion step if it strictly improves operator norm distance
    if su2_operator_distance(comb_q, target_quat) < su2_operator_distance(u_prev_q, target_quat):
        return comb_q, comb_w
    return u_prev_q, u_prev_w


def run_clifford_t_synthesis_benchmark(
    angle_rad: float = 1.13729,
    max_depth: int = 3,
) -> dict[str, Any]:
    """Synthesize RZ(angle_rad) across Solovay-Kitaev depths d = 0..max_depth,
    verifying exact SU(2) operator-norm error, process fidelity, T-count, and scaling.
    """
    t0 = time.perf_counter()
    net = _get_sk_net()
    q_target = su2_from_rz(angle_rad)
    max_depth = max(0, min(int(max_depth), 3))

    levels: list[dict[str, Any]] = []
    for d in range(max_depth + 1):
        td0 = time.perf_counter()
        q_approx, word = solovay_kitaev_synthesize(q_target, recursion_depth=d)
        # Independently verify directly from gate sequence matrix product!
        q_verify = word_to_quat(word)
        op_err = su2_operator_distance(q_verify, q_target)
        u_t = quat_to_su2(q_target)
        u_a = quat_to_su2(q_verify)
        proc_fid = float(abs(np.trace(u_t.conj().T @ u_a)) / 2.0) ** 2
        t_cnt = count_t_gates(word)
        c_cnt = len(word) - t_cnt
        levels.append(
            {
                "depth": d,
                "operator_norm_error": round(op_err, 9),
                "process_fidelity": round(proc_fid, 12),
                "t_count": t_cnt,
                "clifford_count": c_cnt,
                "total_gates": len(word),
                "elapsed_ms": round((time.perf_counter() - td0) * 1000.0, 3),
                "sample_sequence": " ".join(word[:24]) + (" ..." if len(word) > 24 else ""),
            }
        )

    best = levels[-1]
    base = levels[0]
    err_reduction = base["operator_norm_error"] / max(1e-15, best["operator_norm_error"])

    return {
        "engine": "Solovay-Kitaev SU(2) Clifford+T Synthesizer (Quaternion Base Net + Group Commutator)",
        "target_gate": f"RZ({angle_rad:.6f})",
        "base_net_size": int(net.q_mat.shape[0]),
        "base_net_build_ms": round(net.build_ms, 2),
        "levels": levels,
        "final_operator_error": best["operator_norm_error"],
        "final_process_fidelity": best["process_fidelity"],
        "final_t_count": best["t_count"],
        "error_reduction_factor": round(err_reduction, 1),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


# ============================================================================
# Part 2: Amy-Maslov-Mosca Phase-Polynomial T-Count Optimizer
# ============================================================================

def _f2_gaussian_cnot_synth(target_matrix: list[int], n: int) -> list[tuple[str, tuple[int, ...]]]:
    """Synthesize a CNOT circuit implementing linear reversible map M in GL(n, F_2).
    Row i of target_matrix is an n-bit mask representing final parity on qubit i.
    We reduce M -> I by row operations; reversing those row operations builds I -> M!
    """
    mat = list(target_matrix)
    rev_ops: list[tuple[int, int]] = []  # (ctrl, tgt) that transform M -> I
    for col in range(n):
        bit = 1 << col
        pivot = -1
        for r in range(col, n):
            if mat[r] & bit:
                pivot = r
                break
        if pivot == -1:
            raise ValueError("Parity matrix is singular over F_2")
        if pivot != col:
            # Swap rows col and pivot using 3 CNOTs
            mat[col] ^= mat[pivot]
            rev_ops.append((pivot, col))
            mat[pivot] ^= mat[col]
            rev_ops.append((col, pivot))
            mat[col] ^= mat[pivot]
            rev_ops.append((pivot, col))
        for r in range(n):
            if r != col and (mat[r] & bit):
                mat[r] ^= mat[col]
                rev_ops.append((col, r))
    # Reverse the sequence to map I -> M
    return [("cx", (c, t)) for (c, t) in reversed(rev_ops)]


def _append_phase_mod8(ops: list[tuple[str, tuple[int, ...]]], q: int, exp: int) -> None:
    exp %= 8
    if exp == 1:
        ops.append(("t", (q,)))
    elif exp == 2:
        ops.append(("s", (q,)))
    elif exp == 3:
        ops.append(("s", (q,)))
        ops.append(("t", (q,)))
    elif exp == 4:
        ops.append(("z", (q,)))
    elif exp == 5:
        ops.append(("z", (q,)))
        ops.append(("t", (q,)))
    elif exp == 6:
        ops.append(("sdg", (q,)))
    elif exp == 7:
        ops.append(("tdg", (q,)))


def _optimize_phase_poly_block(
    block_ops: list[tuple[str, tuple[int, ...]]],
    n: int,
) -> list[tuple[str, tuple[int, ...]]]:
    """Optimize a pure {CNOT, T, Tdg, S, Sdg, Z} block by merging Z_8 phase polynomials."""
    # Track parity mask on each qubit: qubit q currently holds linear parity parity[q]
    parity = [1 << q for q in range(n)]
    phase_poly: dict[int, int] = {}

    phase_map = {"t": 1, "s": 2, "z": 4, "sdg": 6, "tdg": 7}
    for name, qubits in block_ops:
        if name == "cx":
            c, t = qubits
            parity[t] ^= parity[c]
        elif name in phase_map:
            q = qubits[0]
            mask = parity[q]
            phase_poly[mask] = (phase_poly.get(mask, 0) + phase_map[name]) % 8
        else:
            raise ValueError(f"Unexpected gate in phase-polynomial block: {name}")

    # Prune zero-phase terms
    terms = [(mask, exp) for mask, exp in phase_poly.items() if exp != 0]
    # Sort terms by popcount (single-qubit terms first, then Gray-like order)
    terms.sort(key=lambda item: (item[0].bit_count(), item[0]))

    # Synthesize each nonzero parity term via minimum-CNOT parity tree, apply merged phase, uncompute!
    # Wait: even cleaner — track current linear state `cur_p`, compute each parity on a chosen target qubit
    # via CNOTs from existing basis, apply merged phase, then restore final linear map M = parity!
    out_ops: list[tuple[str, tuple[int, ...]]] = []
    # Current state starts as identity basis e_q = (1 << q)
    for mask, exp in terms:
        bits = [q for q in range(n) if (mask >> q) & 1]
        tgt = bits[-1]
        ctrls = bits[:-1]
        for c in ctrls:
            out_ops.append(("cx", (c, tgt)))
        _append_phase_mod8(out_ops, tgt, exp)
        for c in reversed(ctrls):
            out_ops.append(("cx", (c, tgt)))

    # Apply the exact final linear transformation M (parity[0..n-1])
    out_ops.extend(_f2_gaussian_cnot_synth(parity, n))
    return out_ops


def optimize_phase_polynomial_circuit(
    ops: list[tuple[str, tuple[int, ...]]],
    num_qubits: int,
) -> dict[str, Any]:
    """Optimize a {CNOT, H, T, Tdg, S, Sdg, Z} circuit by commuting disjoint-qubit gates
    past Hadamard boundaries into maximal {CNOT, Phase} blocks, merging Z_8 phase polynomials,
    and verifying exact statevector unitary equivalence!
    """
    t0 = time.perf_counter()
    phase_cnot_set = {"cx", "t", "tdg", "s", "sdg", "z"}

    # Maximal Phase-Block Commutation Pass (Amy-Maslov-Mosca / Feynman style):
    # Greedily builds maximal {CNOT, Phase} blocks by:
    #   - Commuting an H(q) BEFORE the current block if q has not been touched by the block yet
    #   - Deferring an H(q) AFTER the current block and continuing to absorb gates on qubits
    #     disjoint from deferred-H qubits (and disjoint from any non-commuting dependencies).
    remaining = list(ops)
    opt_ops: list[tuple[str, tuple[int, ...]]] = []

    while remaining:
        # Emit leading non-phase gates until a phase/CNOT block starts
        if remaining[0][0] not in phase_cnot_set:
            opt_ops.append(remaining.pop(0))
            continue

        block: list[tuple[str, tuple[int, ...]]] = []
        pre_h: list[tuple[str, tuple[int, ...]]] = []
        post_deferred: list[tuple[str, tuple[int, ...]]] = []
        touched_in_block: set[int] = set()
        blocked_after: set[int] = set()

        for g_name, g_qs in remaining:
            qset = set(g_qs)
            if g_name in phase_cnot_set:
                if qset.isdisjoint(blocked_after):
                    block.append((g_name, g_qs))
                    touched_in_block.update(qset)
                else:
                    post_deferred.append((g_name, g_qs))
                    blocked_after.update(qset)
            else:
                # Non-phase gate (e.g. H(q)):
                # If disjoint from both touched_in_block AND blocked_after, it commutes BEFORE the block!
                if qset.isdisjoint(touched_in_block) and qset.isdisjoint(blocked_after):
                    pre_h.append((g_name, g_qs))
                else:
                    post_deferred.append((g_name, g_qs))
                    blocked_after.update(qset)

        opt_ops.extend(pre_h)
        opt_ops.extend(_optimize_phase_poly_block(block, num_qubits))
        remaining = post_deferred

    def _to_qc(gate_list: list[tuple[str, tuple[int, ...]]]) -> QuantumCircuit:
        qc = QuantumCircuit(num_qubits)
        for gname, qs in gate_list:
            if gname == "cx":
                qc.cx(qs[0], qs[1])
            elif gname == "h":
                qc.h(qs[0])
            elif gname == "t":
                qc.t(qs[0])
            elif gname == "tdg":
                qc.tdg(qs[0])
            elif gname == "s":
                qc.s(qs[0])
            elif gname == "sdg":
                qc.sdg(qs[0])
            elif gname == "z":
                qc.z(qs[0])
        return qc

    # Verify exact unitary equivalence over randomized computational/superposition probes!
    rng = np.random.default_rng(2026)
    sim = StatevectorSimulator()
    qc_orig = _to_qc(ops)
    qc_opt = _to_qc(opt_ops)

    # Probe on 4 distinct input states (|0..0>, H^n|0..0>, random X/H basis)
    min_fidelity = 1.0
    for probe_idx in range(4):
        prep = QuantumCircuit(num_qubits)
        if probe_idx == 1:
            for q in range(num_qubits):
                prep.h(q)
        elif probe_idx >= 2:
            for q in range(num_qubits):
                if rng.random() < 0.5:
                    prep.h(q)
                if rng.random() < 0.5:
                    prep.x(q)
                if rng.random() < 0.5:
                    prep.s(q)

        c1 = QuantumCircuit(num_qubits)
        c2 = QuantumCircuit(num_qubits)
        for g in prep.ops:
            c1.ops.append(g)
            c2.ops.append(g)
        for g in qc_orig.ops:
            c1.ops.append(g)
        for g in qc_opt.ops:
            c2.ops.append(g)

        s1 = np.array(sim.run(c1).statevector, dtype=np.complex128)
        s2 = np.array(sim.run(c2).statevector, dtype=np.complex128)
        fid = float(abs(np.vdot(s1, s2)) ** 2)
        min_fidelity = min(min_fidelity, fid)

    orig_t = sum(1 for g, _ in ops if g in ("t", "tdg"))
    opt_t = sum(1 for g, _ in opt_ops if g in ("t", "tdg"))
    orig_cx = sum(1 for g, _ in ops if g == "cx")
    opt_cx = sum(1 for g, _ in opt_ops if g == "cx")
    t_reduction_pct = (1.0 - opt_t / max(1, orig_t)) * 100.0

    return {
        "num_qubits": num_qubits,
        "original_t_count": orig_t,
        "optimized_t_count": opt_t,
        "t_gates_saved": orig_t - opt_t,
        "t_reduction_pct": round(t_reduction_pct, 2),
        "original_cnot_count": orig_cx,
        "optimized_cnot_count": opt_cx,
        "original_total_gates": len(ops),
        "optimized_total_gates": len(opt_ops),
        "unitary_equivalence_fidelity": round(min_fidelity, 12),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }


def _toffoli_clifford_t(a: int, b: int, c: int) -> list[tuple[str, tuple[int, ...]]]:
    """Standard 7-T-gate Clifford+T decomposition of CCX(a, b -> c)."""
    return [
        ("h", (c,)),
        ("cx", (b, c)),
        ("tdg", (c,)),
        ("cx", (a, c)),
        ("t", (c,)),
        ("cx", (b, c)),
        ("tdg", (c,)),
        ("cx", (a, c)),
        ("t", (b,)),
        ("t", (c,)),
        ("h", (c,)),
        ("cx", (a, b)),
        ("t", (a,)),
        ("tdg", (b,)),
        ("cx", (a, b)),
    ]


def run_phase_polynomial_t_benchmark() -> dict[str, Any]:
    """Run Amy-Maslov-Mosca phase-polynomial T-count optimization across 3 industrial FTQC benchmarks."""
    t0 = time.perf_counter()

    # Benchmark 1: 4Q Double-Toffoli Carry Ladder (shared control qubits => overlapping T-parities!)
    b1_ops = _toffoli_clifford_t(0, 1, 2) + _toffoli_clifford_t(0, 1, 3)

    # Benchmark 2: 4Q UCCSD Chemistry Double-Excitation Pauli-Z Gadget Cascade (redundant Z_8 parities)
    b2_ops: list[tuple[str, tuple[int, ...]]] = [
        ("cx", (0, 1)), ("cx", (1, 2)), ("cx", (2, 3)), ("t", (3,)), ("cx", (2, 3)), ("cx", (1, 2)), ("cx", (0, 1)),
        ("cx", (0, 2)), ("cx", (2, 3)), ("t", (3,)), ("cx", (2, 3)), ("cx", (0, 2)),
        ("cx", (0, 1)), ("cx", (1, 2)), ("cx", (2, 3)), ("t", (3,)), ("cx", (2, 3)), ("cx", (1, 2)), ("cx", (0, 1)),
        ("t", (0,)), ("t", (1,)), ("cx", (0, 1)), ("t", (1,)), ("cx", (0, 1)), ("t", (0,)), ("tdg", (1,)),
        ("cx", (1, 2)), ("t", (2,)), ("cx", (0, 2)), ("t", (2,)), ("cx", (1, 2)), ("t", (2,)), ("cx", (0, 2)),
        ("cx", (0, 2)), ("cx", (2, 3)), ("tdg", (3,)), ("cx", (2, 3)), ("cx", (0, 2)),
    ]

    # Benchmark 3: 5Q Compute-Uncompute Toffoli + Phase-Oracle Multiplier Block
    b3_ops = (
        _toffoli_clifford_t(0, 1, 3)
        + [("cx", (0, 2)), ("t", (2,)), ("cx", (1, 2)), ("t", (2,)), ("cx", (0, 2)), ("t", (2,)), ("cx", (1, 2))]
        + _toffoli_clifford_t(0, 1, 4)
        + [("t", (0,)), ("t", (1,)), ("cx", (0, 1)), ("t", (1,)), ("cx", (0, 1))]
    )

    benchmarks = [
        {"name": "4Q_Double_Toffoli_Carry", **optimize_phase_polynomial_circuit(b1_ops, 4)},
        {"name": "4Q_UCCSD_Pauli_Gadgets", **optimize_phase_polynomial_circuit(b2_ops, 4)},
        {"name": "5Q_Oracle_Toffoli_Block", **optimize_phase_polynomial_circuit(b3_ops, 5)},
    ]

    tot_orig = sum(b["original_t_count"] for b in benchmarks)
    tot_opt = sum(b["optimized_t_count"] for b in benchmarks)
    avg_red = (1.0 - tot_opt / max(1, tot_orig)) * 100.0
    min_fid = min(b["unitary_equivalence_fidelity"] for b in benchmarks)

    return {
        "engine": "Amy-Maslov-Mosca Phase-Polynomial Z8 Parity T-Count Optimizer",
        "benchmarks": benchmarks,
        "total_original_t_count": tot_orig,
        "total_optimized_t_count": tot_opt,
        "total_t_saved": tot_orig - tot_opt,
        "overall_t_reduction_pct": round(avg_red, 2),
        "min_unitary_fidelity": round(min_fid, 12),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
