"""One-qubit gates: Euler angles and the native gates RZ, SX and X.

A run of one-qubit gates on the same qubit is multiplied into a single 2 x 2 matrix, split into Euler angles
U = e^(ia) Rz(b) Ry(g) Rz(d), and written with at most two SX pulses, since

    Ry(g) = SX Rz(pi - g) SX Rz(-pi)   up to a global phase.

RZ is a change of the reference frame and needs no pulse. Rotations by g = pi/2 (such as H) need one SX, by
g = pi one X, by g = 0 no pulse at all. Angles within 1e-10 of these special values are rounded to them.
"""

from __future__ import annotations

import cmath
import math
from typing import List, Sequence, Tuple

from ..statevector import GateOp, QuantumCircuit, gate_matrix_2x2

Mat2 = Tuple[Tuple[complex, complex], Tuple[complex, complex]]


def matmul_2x2(a: Mat2, b: Mat2) -> Mat2:
    return (
        (a[0][0] * b[0][0] + a[0][1] * b[1][0], a[0][0] * b[0][1] + a[0][1] * b[1][1]),
        (a[1][0] * b[0][0] + a[1][1] * b[1][0], a[1][0] * b[0][1] + a[1][1] * b[1][1]),
    )


def _wrap_angle(rad: float) -> float:
    """The same angle in (-pi, pi]."""
    val = math.fmod(rad + math.pi, 2.0 * math.pi)
    if val <= 0.0:
        val += 2.0 * math.pi
    return val - math.pi


def zyz_decomposition(u: Mat2) -> Tuple[float, float, float, float]:
    """(a, b, g, d) with U = e^(ia) Rz(b) Ry(g) Rz(d); in a circuit Rz(d) comes first.

    The angles are wrapped to (-pi, pi], which can change the sign of the product, so `a` is only right up
    to a multiple of pi.
    """
    det = u[0][0] * u[1][1] - u[0][1] * u[1][0]
    global_phase = 0.5 * cmath.phase(det)
    phase_corr = cmath.exp(-1j * global_phase)

    # V = e^(-ia) U has determinant 1.
    v00 = u[0][0] * phase_corr
    v10 = u[1][0] * phase_corr
    v11 = u[1][1] * phase_corr

    # V = [[e^{-i(b+d)/2} cos(g/2), -e^{-i(b-d)/2} sin(g/2)],
    #      [e^{ i(b-d)/2} sin(g/2),  e^{ i(b+d)/2} cos(g/2)]]
    cos_half = min(1.0, max(0.0, abs(v00)))
    sin_half = min(1.0, max(0.0, abs(v10)))
    gamma = 2.0 * math.atan2(sin_half, cos_half)

    if sin_half < 1e-11:
        # gamma = 0: only beta + delta matters
        beta_plus_delta = 2.0 * cmath.phase(v11)
        return (global_phase, _wrap_angle(beta_plus_delta), 0.0, 0.0)

    if cos_half < 1e-11:
        # gamma = pi: only beta - delta matters
        beta_minus_delta = 2.0 * cmath.phase(v10)
        return (global_phase, _wrap_angle(beta_minus_delta), math.pi, 0.0)

    sum_half = cmath.phase(v11)     # (beta + delta) / 2
    diff_half = cmath.phase(v10)    # (beta - delta) / 2
    beta = sum_half + diff_half
    delta = sum_half - diff_half
    return (global_phase, _wrap_angle(beta), gamma, _wrap_angle(delta))


def synthesize_1q_to_native(u: Mat2, qubit: int) -> List[GateOp]:
    """Native gates (first gate first) that apply U to the qubit, up to a global phase."""
    _, beta, gamma, delta = zyz_decomposition(u)
    ops: List[GateOp] = []

    def emit_rz(ang: float) -> None:
        w = _wrap_angle(ang)
        if abs(w) > 1e-10:
            ops.append(GateOp("rz", (qubit,), (), (w,)))

    if abs(gamma) < 1e-10:
        emit_rz(beta + delta)
        return ops

    if abs(gamma - math.pi) < 1e-10:
        # Ry(pi) = Rz(-pi/2) X Rz(pi/2) up to a phase.
        emit_rz(delta + 0.5 * math.pi)
        ops.append(GateOp("x", (qubit,)))
        emit_rz(beta - 0.5 * math.pi)
        return ops

    if abs(gamma - 0.5 * math.pi) < 1e-10:
        # Ry(pi/2) = Rz(pi/2) SX Rz(-pi/2) up to a phase.
        emit_rz(delta - 0.5 * math.pi)
        ops.append(GateOp("sx", (qubit,)))
        emit_rz(beta + 0.5 * math.pi)
        return ops

    # Ry(g) = SX Rz(pi - g) SX Rz(-pi) up to a phase.
    emit_rz(delta - math.pi)
    ops.append(GateOp("sx", (qubit,)))
    emit_rz(math.pi - gamma)
    ops.append(GateOp("sx", (qubit,)))
    emit_rz(beta)
    return ops


def fuse_and_lower_1q_runs(circuit: QuantumCircuit) -> QuantumCircuit:
    """Multiply runs of one-qubit gates and write each run as RZ, SX and X. Gates on more qubits stay as they are."""
    n = circuit.num_qubits
    ident: Mat2 = ((1.0 + 0j, 0j), (0j, 1.0 + 0j))
    buffers: List[Mat2] = [ident for _ in range(n)]
    has_buf: List[bool] = [False] * n
    out = QuantumCircuit(n, name=f"{circuit.name}_native")

    def flush_qubit(q: int) -> None:
        if has_buf[q]:
            out.ops.extend(synthesize_1q_to_native(buffers[q], q))
            buffers[q] = ident
            has_buf[q] = False

    for op in circuit.ops:
        if not op.controls and len(op.targets) == 1:
            q = op.targets[0]
            m = gate_matrix_2x2(op.name, op.params)
            buffers[q] = matmul_2x2(m, buffers[q])
            has_buf[q] = True
        else:
            for q in list(op.controls) + list(op.targets):
                flush_qubit(q)
            out.ops.append(op)

    for q in range(n):
        flush_qubit(q)

    return out
