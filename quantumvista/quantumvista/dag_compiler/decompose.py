"""Rewrite every gate as one-qubit gates and CX, the form the router works on."""

from __future__ import annotations

import cmath
import math
from typing import Callable, Dict

from ..statevector import GateOp, QuantumCircuit, gate_matrix_2x2
from .euler import matmul_2x2, zyz_decomposition


def _controlled_one_qubit(out: QuantumCircuit, op: GateOp) -> None:
    """Controlled U with two CX: U = e^(ia) Rz(b) Ry(g) Rz(d) = e^(ia) A X B X C with ABC = 1."""
    c, t = op.controls[0], op.targets[0]
    u = gate_matrix_2x2(op.name, op.params)
    _, beta, gamma, delta = zyz_decomposition(u)
    v = matmul_2x2(matmul_2x2(gate_matrix_2x2("rz", (beta,)), gate_matrix_2x2("ry", (gamma,))),
                   gate_matrix_2x2("rz", (delta,)))
    # The angles are only defined up to signs of the matrix, so the phase is read off the product itself.
    alpha = cmath.phase(sum(v[i][j].conjugate() * u[i][j] for i in range(2) for j in range(2)))
    out.rz((delta - beta) / 2.0, t).cx(c, t)
    out.rz(-(delta + beta) / 2.0, t).ry(-gamma / 2.0, t).cx(c, t)
    out.ry(gamma / 2.0, t).rz(beta, t).p(alpha, c)


def _toffoli(out: QuantumCircuit, a: int, b: int, t: int) -> None:
    out.h(t).cx(b, t).tdg(t).cx(a, t).t(t).cx(b, t).tdg(t).cx(a, t).t(b).t(t).h(t)
    out.cx(a, b).t(a).tdg(b).cx(a, b)


def _rzz(out: QuantumCircuit, theta: float, a: int, b: int) -> None:
    out.cx(a, b).rz(theta, b).cx(a, b)


def _rxx(out: QuantumCircuit, theta: float, a: int, b: int) -> None:
    out.h(a).h(b)
    _rzz(out, theta, a, b)
    out.h(a).h(b)


def _ryy(out: QuantumCircuit, theta: float, a: int, b: int) -> None:
    out.rx(math.pi / 2, a).rx(math.pi / 2, b)
    _rzz(out, theta, a, b)
    out.rx(-math.pi / 2, a).rx(-math.pi / 2, b)


_PAIR_ROTATIONS: Dict[str, Callable[[QuantumCircuit, float, int, int], None]] = {
    "rzz": _rzz, "rxx": _rxx, "ryy": _ryy,
}


def decompose_to_cx(circuit: QuantumCircuit) -> QuantumCircuit:
    """Same circuit (up to a global phase) from one-qubit gates and CX. ValueError for a gate it cannot rewrite."""
    out = QuantumCircuit(circuit.num_qubits, name=circuit.name)
    for op in circuit.ops:
        name, n_c, n_t = op.name.lower(), len(op.controls), len(op.targets)
        if n_c == 0 and n_t == 1:
            out.ops.append(op)
        elif name == "x" and n_c == 1 and n_t == 1:
            out.cx(op.controls[0], op.targets[0])
        elif name == "z" and n_c == 1 and n_t == 1:
            c, t = op.controls[0], op.targets[0]
            out.h(t).cx(c, t).h(t)
        elif name == "y" and n_c == 1 and n_t == 1:
            c, t = op.controls[0], op.targets[0]
            out.sdg(t).cx(c, t).s(t)
        elif n_c == 1 and n_t == 1:
            _controlled_one_qubit(out, op)
        elif name == "x" and n_c == 2 and n_t == 1:
            _toffoli(out, op.controls[0], op.controls[1], op.targets[0])
        elif name == "z" and n_c == 2 and n_t == 1:
            out.h(op.targets[0])
            _toffoli(out, op.controls[0], op.controls[1], op.targets[0])
            out.h(op.targets[0])
        elif name == "swap" and n_c == 0:
            a, b = op.targets
            out.cx(a, b).cx(b, a).cx(a, b)
        elif name == "swap" and n_c == 1:
            a, b = op.targets
            out.cx(b, a)
            _toffoli(out, op.controls[0], a, b)
            out.cx(b, a)
        elif name == "iswap" and n_c == 0:
            a, b = op.targets
            out.s(a).s(b).h(a).cx(a, b).cx(b, a).h(b)
        elif name in _PAIR_ROTATIONS and n_c == 0:
            _PAIR_ROTATIONS[name](out, float(op.params[0]), *op.targets)
        else:
            raise ValueError(f"no decomposition into CX for {op.name!r} with {n_c} control(s) and {n_t} target(s)")
    return out
