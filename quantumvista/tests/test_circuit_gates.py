"""Circuit builder, pure-Python simulator and OpenQASM 2 text, compared with the independent NumPy reference."""

import math

import numpy as np
import pytest

from quantumvista.compiler import from_qasm2, to_qasm2
from quantumvista.statevector import QuantumCircuit, StatevectorSimulator

from numpy_reference import run_circuit


def textbook_qft(n: int, x: int) -> QuantumCircuit:
    """QFT of the basis state |x>, as drawn in every textbook: H, controlled phases, final swaps."""
    qc = QuantumCircuit(n)
    for q in range(n):
        if (x >> q) & 1:
            qc.x(q)
    for j in reversed(range(n)):
        qc.h(j)
        for k in reversed(range(j)):
            qc.cp(math.pi / 2 ** (j - k), k, j)
    for q in range(n // 2):
        qc.swap(q, n - 1 - q)
    return qc


def every_gate_circuit() -> QuantumCircuit:
    qc = QuantumCircuit(4)
    for q in range(4):
        qc.h(q)
    qc.id(0).x(1).y(2).z(3).s(0).sdg(1).t(2).tdg(3).sx(0).sxdg(1)
    qc.rx(0.4, 0).ry(0.9, 1).rz(-1.3, 2).p(0.7, 3).u1(-0.2, 0).u2(0.3, -0.7, 1).u3(0.8, 0.1, -0.6, 2)
    qc.cx(0, 1).cy(1, 2).cz(2, 3).ch(3, 0).cp(0.33, 0, 2).cu1(-1.2, 1, 3)
    qc.crx(0.4, 0, 3).cry(0.5, 3, 1).crz(1.1, 2, 0).cu3(0.3, 0.2, 0.1, 3, 0)
    qc.swap(0, 2).iswap(2, 3).rzz(0.7, 0, 2).rxx(0.9, 1, 3).ryy(1.3, 0, 1).cswap(0, 1, 3).ccx(1, 2, 0)
    return qc


@pytest.mark.parametrize("n,x", [(1, 1), (3, 5), (5, 5), (6, 41)])
def test_textbook_qft_gives_the_analytic_fourier_state(n, x):
    size = 1 << n
    psi = np.array(StatevectorSimulator.run(textbook_qft(n, x)).statevector)
    want = np.exp(2j * np.pi * x * np.arange(size) / size) / math.sqrt(size)
    assert np.max(np.abs(psi - want)) < 1e-13


def test_every_gate_of_the_builder_matches_its_textbook_matrix():
    qc = every_gate_circuit()
    psi = np.array(StatevectorSimulator.run(qc).statevector)
    assert np.max(np.abs(psi - run_circuit(qc))) < 1e-13


def test_openqasm2_round_trip_keeps_every_gate_and_every_digit():
    qc = every_gate_circuit()
    qc.rz(0.1 + 0.2, 0).rx(1e-9, 1).cp(math.pi / 3, 0, 1)
    back = from_qasm2(to_qasm2(qc))
    assert np.max(np.abs(run_circuit(back) - run_circuit(qc))) < 1e-15
