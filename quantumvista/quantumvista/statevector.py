"""Circuits, and a small state-vector simulator in pure Python.

The simulator updates amplitudes in place, two at a time, without building 2^n x 2^n matrices. It needs no
compiled code and is meant for small circuits; `simulators.cpp_engine.run_statevector_cpp` is the fast one.

Qubit q is bit q of a basis index (little-endian, as in OpenQASM and Qiskit): for two qubits, index 2 = "10"
means q[1] = 1 and q[0] = 0.
"""

from __future__ import annotations

import cmath
import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


INV_SQRT2 = 1.0 / math.sqrt(2.0)


MAX_CIRCUIT_QUBITS = 2048  # the stabilizer engine's limit; every engine checks its own, lower limit


@dataclass(frozen=True)
class GateOp:
    """One gate: base name, target qubits, control qubits, parameters. `label` is the name for display."""

    name: str
    targets: Tuple[int, ...]
    controls: Tuple[int, ...] = ()
    params: Tuple[float, ...] = ()
    label: str = ""


def gate_matrix_2x2(name: str, params: Sequence[float] = ()) -> Tuple[Tuple[complex, complex], Tuple[complex, complex]]:
    """Matrix ((u00, u01), (u10, u11)) of a one-qubit gate."""
    op = name.lower()
    if op == "id" or op == "i":
        return ((1.0 + 0j, 0j), (0j, 1.0 + 0j))
    if op == "h":
        return ((INV_SQRT2 + 0j, INV_SQRT2 + 0j), (INV_SQRT2 + 0j, -INV_SQRT2 + 0j))
    if op == "x":
        return ((0j, 1.0 + 0j), (1.0 + 0j, 0j))
    if op == "y":
        return ((0j, -1.0j), (1.0j, 0j))
    if op == "z":
        return ((1.0 + 0j, 0j), (0j, -1.0 + 0j))
    if op == "s":
        return ((1.0 + 0j, 0j), (0j, 1.0j))
    if op == "sdg":
        return ((1.0 + 0j, 0j), (0j, -1.0j))
    if op == "t":
        return ((1.0 + 0j, 0j), (0j, cmath.exp(1j * math.pi / 4.0)))
    if op == "tdg":
        return ((1.0 + 0j, 0j), (0j, cmath.exp(-1j * math.pi / 4.0)))
    if op == "sx":
        return ((0.5 + 0.5j, 0.5 - 0.5j), (0.5 - 0.5j, 0.5 + 0.5j))
    if op == "sxdg":
        return ((0.5 - 0.5j, 0.5 + 0.5j), (0.5 + 0.5j, 0.5 - 0.5j))
    if op == "rx":
        theta = float(params[0])
        c = math.cos(theta / 2.0)
        s = -1.0j * math.sin(theta / 2.0)
        return ((c + 0j, s), (s, c + 0j))
    if op == "ry":
        theta = float(params[0])
        c = math.cos(theta / 2.0)
        s = math.sin(theta / 2.0)
        return ((c + 0j, -s + 0j), (s + 0j, c + 0j))
    if op == "rz":
        theta = float(params[0])
        return ((cmath.exp(-0.5j * theta), 0j), (0j, cmath.exp(0.5j * theta)))
    if op == "p" or op == "u1":
        lam = float(params[0])
        return ((1.0 + 0j, 0j), (0j, cmath.exp(1j * lam)))
    if op == "u2":
        return gate_matrix_2x2("u3", (math.pi / 2.0, float(params[0]), float(params[1])))
    if op == "u3" or op == "u":
        theta, phi, lam = float(params[0]), float(params[1]), float(params[2])
        c = math.cos(theta / 2.0)
        s = math.sin(theta / 2.0)
        return (
            (c + 0j, -cmath.exp(1j * lam) * s),
            (cmath.exp(1j * phi) * s, cmath.exp(1j * (phi + lam)) * c),
        )
    raise ValueError(f"Unsupported single-qubit gate: {name}")


class QuantumCircuit:
    """A list of gates on 1 to 24 qubits. Methods can be chained: QuantumCircuit(2).h(0).cx(0, 1)."""

    def __init__(self, num_qubits: int, name: str = "circuit") -> None:
        if not 1 <= num_qubits <= MAX_CIRCUIT_QUBITS:
            raise ValueError(f"a circuit has 1 to {MAX_CIRCUIT_QUBITS} qubits (each engine has its own, lower limit)")
        self.num_qubits = num_qubits
        self.name = name
        self.ops: List[GateOp] = []

    def copy(self) -> "QuantumCircuit":
        cloned = QuantumCircuit(self.num_qubits, name=self.name)
        cloned.ops = list(self.ops)
        return cloned

    def _validate_qubits(self, *qubits: int) -> None:
        if len(set(qubits)) != len(qubits):
            raise ValueError(f"Duplicate qubit indices in gate operation: {qubits}")
        for q in qubits:
            if q < 0 or q >= self.num_qubits:
                raise ValueError(f"Qubit index {q} out of range [0, {self.num_qubits - 1}]")

    # ---- one qubit ----
    def id(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("id", (q,)))
        return self

    def h(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("h", (q,)))
        return self

    def x(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("x", (q,)))
        return self

    def y(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("y", (q,)))
        return self

    def z(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("z", (q,)))
        return self

    def s(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("s", (q,)))
        return self

    def sdg(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("sdg", (q,)))
        return self

    def t(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("t", (q,)))
        return self

    def tdg(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("tdg", (q,)))
        return self

    def sx(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("sx", (q,)))
        return self

    # ---- one qubit with parameters ----
    def rx(self, theta: float, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("rx", (q,), params=(float(theta),)))
        return self

    def ry(self, theta: float, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("ry", (q,), params=(float(theta),)))
        return self

    def rz(self, theta: float, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("rz", (q,), params=(float(theta),)))
        return self

    def p(self, lam: float, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("p", (q,), params=(float(lam),)))
        return self

    def u1(self, lam: float, q: int) -> "QuantumCircuit":
        return self.p(lam, q)

    def u2(self, phi: float, lam: float, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("u2", (q,), params=(float(phi), float(lam))))
        return self

    def u3(self, theta: float, phi: float, lam: float, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("u3", (q,), params=(float(theta), float(phi), float(lam))))
        return self

    def sxdg(self, q: int) -> "QuantumCircuit":
        self._validate_qubits(q)
        self.ops.append(GateOp("sxdg", (q,)))
        return self

    # ---- two and three qubits ----
    def cx(self, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("x", (target,), controls=(control,), label="cx"))
        return self

    def cnot(self, control: int, target: int) -> "QuantumCircuit":
        return self.cx(control, target)

    def cy(self, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("y", (target,), controls=(control,), label="cy"))
        return self

    def cz(self, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("z", (target,), controls=(control,), label="cz"))
        return self

    def cp(self, lam: float, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("p", (target,), controls=(control,), params=(float(lam),), label="cp"))
        return self

    def cu1(self, lam: float, control: int, target: int) -> "QuantumCircuit":
        return self.cp(lam, control, target)

    def ch(self, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("h", (target,), controls=(control,), label="ch"))
        return self

    def crx(self, theta: float, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("rx", (target,), controls=(control,), params=(float(theta),), label="crx"))
        return self

    def cry(self, theta: float, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("ry", (target,), controls=(control,), params=(float(theta),), label="cry"))
        return self

    def crz(self, theta: float, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("rz", (target,), controls=(control,), params=(float(theta),), label="crz"))
        return self

    def cu3(self, theta: float, phi: float, lam: float, control: int, target: int) -> "QuantumCircuit":
        self._validate_qubits(control, target)
        self.ops.append(GateOp("u3", (target,), controls=(control,),
                               params=(float(theta), float(phi), float(lam)), label="cu3"))
        return self

    def swap(self, q1: int, q2: int) -> "QuantumCircuit":
        self._validate_qubits(q1, q2)
        self.ops.append(GateOp("swap", (q1, q2), label="swap"))
        return self

    def cswap(self, control: int, q1: int, q2: int) -> "QuantumCircuit":
        self._validate_qubits(control, q1, q2)
        self.ops.append(GateOp("swap", (q1, q2), controls=(control,), label="cswap"))
        return self

    def iswap(self, q1: int, q2: int) -> "QuantumCircuit":
        self._validate_qubits(q1, q2)
        self.ops.append(GateOp("iswap", (q1, q2), label="iswap"))
        return self

    def rzz(self, theta: float, q1: int, q2: int) -> "QuantumCircuit":
        self._validate_qubits(q1, q2)
        self.ops.append(GateOp("rzz", (q1, q2), params=(float(theta),), label="rzz"))
        return self

    def rxx(self, theta: float, q1: int, q2: int) -> "QuantumCircuit":
        self._validate_qubits(q1, q2)
        self.ops.append(GateOp("rxx", (q1, q2), params=(float(theta),), label="rxx"))
        return self

    def ryy(self, theta: float, q1: int, q2: int) -> "QuantumCircuit":
        self._validate_qubits(q1, q2)
        self.ops.append(GateOp("ryy", (q1, q2), params=(float(theta),), label="ryy"))
        return self

    def ccx(self, c1: int, c2: int, target: int) -> "QuantumCircuit":
        """Toffoli gate."""
        self._validate_qubits(c1, c2, target)
        self.ops.append(GateOp("x", (target,), controls=(c1, c2), label="ccx"))
        return self

    def depth(self) -> int:
        """Number of layers when every gate runs as early as possible."""
        qubit_layer = [0] * self.num_qubits
        for op in self.ops:
            involved = list(op.controls) + list(op.targets)
            layer = max(qubit_layer[q] for q in involved) + 1
            for q in involved:
                qubit_layer[q] = layer
        return max(qubit_layer, default=0)

    def gate_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for op in self.ops:
            key = op.label or op.name
            counts[key] = counts.get(key, 0) + 1
        return counts


@dataclass
class SimulationResult:
    """Final state of a run, with probabilities, samples, Bloch vectors and Pauli expectation values."""

    num_qubits: int
    statevector: List[complex]

    def probabilities(self) -> Dict[str, float]:
        """Probability of every outcome; the key lists qubit n-1 first and qubit 0 last."""
        probs: Dict[str, float] = {}
        for idx, amp in enumerate(self.statevector):
            bitstr = format(idx, f"0{self.num_qubits}b")
            probs[bitstr] = amp.real * amp.real + amp.imag * amp.imag
        return probs

    def sample(self, shots: int = 1024, seed: Optional[int] = None) -> Dict[str, int]:
        """Counts of `shots` simulated measurements of all qubits."""
        rng = random.Random(seed)
        weights = [a.real * a.real + a.imag * a.imag for a in self.statevector]
        population = list(range(len(self.statevector)))
        drawn = rng.choices(population, weights=weights, k=shots)
        counts: Dict[str, int] = {}
        for idx in drawn:
            b = format(idx, f"0{self.num_qubits}b")
            counts[b] = counts.get(b, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: kv[1], reverse=True))

    def bloch_vector(self, qubit: int) -> Tuple[float, float, float, float]:
        """(x, y, z, purity) of one qubit after tracing out the others.

        For a qubit that is maximally entangled with the rest the vector is zero and the purity 0.5.
        """
        mask = 1 << qubit
        rho00 = 0.0
        rho11 = 0.0
        rho01 = 0.0 + 0.0j
        for idx in range(len(self.statevector)):
            if (idx & mask) == 0:
                a0 = self.statevector[idx]
                a1 = self.statevector[idx | mask]
                rho00 += a0.real * a0.real + a0.imag * a0.imag
                rho11 += a1.real * a1.real + a1.imag * a1.imag
                rho01 += a0 * a1.conjugate()
        x = 2.0 * rho01.real
        y = -2.0 * rho01.imag
        z = rho00 - rho11
        purity = rho00 * rho00 + rho11 * rho11 + 2.0 * (rho01.real * rho01.real + rho01.imag * rho01.imag)
        return (x, y, z, purity)

    def expect_pauli(self, pauli_map: Dict[int, str]) -> float:
        """Expectation value of a product of Pauli matrices, e.g. {0: "Z", 1: "Z"} for <Z0 Z1>."""
        dim = len(self.statevector)
        total = 0.0 + 0.0j
        for idx in range(dim):
            amp = self.statevector[idx]
            if amp == 0j:
                continue
            col_idx = idx
            phase = 1.0 + 0.0j
            for q, p_char in pauli_map.items():
                bit = (idx >> q) & 1
                p = p_char.upper()
                if p == "I":
                    continue
                elif p == "X":
                    col_idx ^= 1 << q
                elif p == "Y":
                    col_idx ^= 1 << q
                    phase *= -1.0j if bit == 1 else 1.0j
                elif p == "Z":
                    if bit == 1:
                        phase *= -1.0
                else:
                    raise ValueError(f"Invalid Pauli operator: {p_char}")
            total += self.statevector[col_idx].conjugate() * (phase * amp)
        return total.real


class StatevectorSimulator:
    """State-vector simulator in pure Python."""

    @staticmethod
    def apply_op(state: List[complex], op: GateOp) -> None:
        """Update the state in place (pure Python, one gate)."""
        dim = len(state)
        ctrl_mask = 0
        for c in op.controls:
            ctrl_mask |= 1 << c

        if op.name in ("swap", "iswap"):
            q1, q2 = op.targets
            m1, m2 = 1 << q1, 1 << q2
            for i in range(dim):
                if (i & ctrl_mask) != ctrl_mask:
                    continue
                if not (i & m1) and (i & m2):
                    j = (i | m1) & ~m2
                    if op.name == "swap":
                        state[i], state[j] = state[j], state[i]
                    else:
                        state[i], state[j] = 1j * state[j], 1j * state[i]
            return

        if op.name in ("rzz", "rxx", "ryy"):
            if op.controls:
                raise ValueError(f"controlled {op.name} is not supported")
            q1, q2 = op.targets
            m1, m2 = 1 << q1, 1 << q2
            theta = float(op.params[0])
            c, s = math.cos(theta / 2.0), math.sin(theta / 2.0)
            if op.name == "rzz":
                for i in range(dim):
                    same = bool(i & m1) == bool(i & m2)
                    state[i] *= cmath.exp(-0.5j * theta) if same else cmath.exp(0.5j * theta)
                return
            for i in range(dim):
                if i & m1:
                    continue
                j = i ^ (m1 | m2)
                sign = -1.0 if (op.name == "ryy" and not (i & m2)) else 1.0
                a, b = state[i], state[j]
                state[i] = c * a - 1j * s * sign * b
                state[j] = c * b - 1j * s * sign * a
            return

        if len(op.targets) != 1:
            raise ValueError(f"gate {op.name} with targets {op.targets} is not supported")
        target = op.targets[0]
        t_mask = 1 << target
        (u00, u01), (u10, u11) = gate_matrix_2x2(op.name, op.params)

        for i0 in range(dim):
            if (i0 & t_mask) != 0:
                continue
            if (i0 & ctrl_mask) != ctrl_mask:
                continue
            i1 = i0 | t_mask
            a0 = state[i0]
            a1 = state[i1]
            state[i0] = u00 * a0 + u01 * a1
            state[i1] = u10 * a0 + u11 * a1

    @classmethod
    def run(
        cls,
        circuit: QuantumCircuit,
        initial_state: Optional[Sequence[complex]] = None,
    ) -> SimulationResult:
        if circuit.num_qubits > 24:
            raise ValueError("the state-vector simulators take at most 24 qubits")
        dim = 1 << circuit.num_qubits
        if initial_state is not None:
            if len(initial_state) != dim:
                raise ValueError("Initial state dimension mismatch.")
            state = [complex(v) for v in initial_state]
        else:
            state = [0.0 + 0.0j] * dim
            state[0] = 1.0 + 0.0j

        for op in circuit.ops:
            cls.apply_op(state, op)

        return SimulationResult(circuit.num_qubits, state)


def state_fidelity(psi: Sequence[complex], phi: Sequence[complex]) -> float:
    """|<psi|phi>|^2."""
    overlap = sum(a.conjugate() * b for a, b in zip(psi, phi))
    return overlap.real * overlap.real + overlap.imag * overlap.imag
