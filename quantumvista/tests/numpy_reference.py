"""Independent NumPy reference for the native engines (tests only).

Gates are written down from their textbook matrices and applied with
tensordot on a state reshaped to one axis per qubit; nothing here calls the
library or shares code with it. Qubit q is bit q of the basis index
(little-endian), so axis n-1-q of the reshaped state belongs to qubit q.
For a gate on several qubits the matrix lists the first named qubit as the
most significant bit: CX on (control, target) is [[1,0,0,0],[0,1,0,0],[0,0,0,1],[0,0,1,0]].
"""

from __future__ import annotations

import math
from typing import Dict, Sequence

import numpy as np

I2 = np.eye(2, dtype=complex)
X = np.array([[0, 1], [1, 0]], dtype=complex)
Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
Z = np.array([[1, 0], [0, -1]], dtype=complex)
H = np.array([[1, 1], [1, -1]], dtype=complex) / math.sqrt(2)
S = np.diag([1, 1j])
T = np.diag([1, np.exp(1j * math.pi / 4)])
SX = 0.5 * np.array([[1 + 1j, 1 - 1j], [1 - 1j, 1 + 1j]])
PAULI = {"I": I2, "X": X, "Y": Y, "Z": Z}


def rx(t: float) -> np.ndarray:
    return np.array([[math.cos(t / 2), -1j * math.sin(t / 2)], [-1j * math.sin(t / 2), math.cos(t / 2)]])


def ry(t: float) -> np.ndarray:
    return np.array([[math.cos(t / 2), -math.sin(t / 2)], [math.sin(t / 2), math.cos(t / 2)]], dtype=complex)


def rz(t: float) -> np.ndarray:
    return np.diag([np.exp(-0.5j * t), np.exp(0.5j * t)])


def phase(lam: float) -> np.ndarray:
    return np.diag([1, np.exp(1j * lam)])


def u3(t: float, p: float, lam: float) -> np.ndarray:
    return np.array([[math.cos(t / 2), -np.exp(1j * lam) * math.sin(t / 2)],
                     [np.exp(1j * p) * math.sin(t / 2), np.exp(1j * (p + lam)) * math.cos(t / 2)]])


def one_qubit_matrix(name: str, params: Sequence[float] = ()) -> np.ndarray:
    fixed = {"id": I2, "i": I2, "x": X, "y": Y, "z": Z, "h": H, "s": S, "sdg": S.conj().T, "t": T,
             "tdg": T.conj().T, "sx": SX, "sxdg": SX.conj().T}
    if name in fixed:
        return fixed[name]
    if name in ("rx", "ry", "rz"):
        return {"rx": rx, "ry": ry, "rz": rz}[name](params[0])
    if name in ("p", "u1"):
        return phase(params[0])
    if name == "u2":
        return u3(math.pi / 2, params[0], params[1])
    if name in ("u3", "u"):
        return u3(*params[:3])
    raise KeyError(name)


def controlled(u: np.ndarray, num_controls: int = 1) -> np.ndarray:
    """Controls first (most significant), target last."""
    d = u.shape[0]
    full = np.eye(d << num_controls, dtype=complex)
    full[-d:, -d:] = u
    return full


def pair_matrix(name: str, params: Sequence[float] = ()) -> np.ndarray:
    if name == "swap":
        return np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=complex)
    if name == "iswap":
        return np.array([[1, 0, 0, 0], [0, 0, 1j, 0], [0, 1j, 0, 0], [0, 0, 0, 1]], dtype=complex)
    if name in ("rzz", "rxx", "ryy"):
        p = {"rzz": Z, "rxx": X, "ryy": Y}[name]
        t = params[0]
        return math.cos(t / 2) * np.eye(4) - 1j * math.sin(t / 2) * np.kron(p, p)
    raise KeyError(name)


def apply_gate(psi: np.ndarray, n: int, u: np.ndarray, qubits: Sequence[int]) -> np.ndarray:
    k = len(qubits)
    t = psi.reshape([2] * n)
    axes = [n - 1 - q for q in qubits]
    ut = u.reshape([2] * (2 * k))
    t = np.tensordot(ut, t, axes=(list(range(k, 2 * k)), axes))
    t = np.moveaxis(t, list(range(k)), axes)
    return t.reshape(-1)


def full_operator(n: int, u: np.ndarray, qubits: Sequence[int]) -> np.ndarray:
    dim = 1 << n
    out = np.zeros((dim, dim), dtype=complex)
    for col in range(dim):
        e = np.zeros(dim, dtype=complex)
        e[col] = 1.0
        out[:, col] = apply_gate(e, n, u, qubits)
    return out


def gate_of(op) -> tuple[np.ndarray, list[int]]:
    """Matrix and qubit list (most significant first) of a quantumvista GateOp."""
    name = op.name.lower()
    ctrls = list(op.controls)
    tg = list(op.targets)
    if name in ("swap", "iswap", "rzz", "rxx", "ryy"):
        m = pair_matrix(name, op.params)
        return (controlled(m, len(ctrls)) if ctrls else m), ctrls + tg
    m = one_qubit_matrix(name, op.params)
    return (controlled(m, len(ctrls)) if ctrls else m), ctrls + tg


def run_circuit(circuit) -> np.ndarray:
    n = circuit.num_qubits
    psi = np.zeros(1 << n, dtype=complex)
    psi[0] = 1.0
    for op in circuit.ops:
        u, qs = gate_of(op)
        psi = apply_gate(psi, n, u, qs)
    return psi


def pauli_operator(pauli: str) -> np.ndarray:
    """Full matrix of a Pauli string listing qubit 0 first."""
    out = np.array([[1.0 + 0j]])
    for ch in reversed(pauli):
        out = np.kron(out, PAULI[ch])
    return out


# ------------------------------------------------------------------ channels on density matrices
def apply_kraus(rho: np.ndarray, n: int, kraus: Sequence[np.ndarray], qubits: Sequence[int]) -> np.ndarray:
    out = np.zeros_like(rho)
    for k in kraus:
        full = full_operator(n, k, qubits)
        out += full @ rho @ full.conj().T
    return out


def depolarizing_kraus(p: float, k: int) -> list[np.ndarray]:
    """Uniform k-qubit depolarizing: I with 1-p, each non-identity Pauli product with p/(4^k-1)."""
    import itertools
    ops = []
    for labels in itertools.product("IXYZ", repeat=k):
        m = np.array([[1.0 + 0j]])
        for ch in labels:
            m = np.kron(m, PAULI[ch])
        w = (1.0 - p) if set(labels) == {"I"} else p / (4 ** k - 1)
        ops.append(math.sqrt(w) * m)
    return ops


def relaxation_kraus(dt_ns: float, t1_us: float, t2_us: float) -> list[np.ndarray]:
    """Amplitude damping then pure dephasing, rates as documented in density_matrix_engine.cpp."""
    dt = dt_ns * 1e-3
    gamma = 1.0 - math.exp(-dt / t1_us) if t1_us > 0 else 0.0
    r_phi = max(0.0, 1.0 / t2_us - (0.5 / t1_us if t1_us > 0 else 0.0)) if t2_us > 0 else 0.0
    lam = 1.0 - math.exp(-2.0 * dt * r_phi)  # phase damping parameter: off-diagonal factor sqrt(1 - lam)
    a0 = np.array([[1, 0], [0, math.sqrt(1 - gamma)]], dtype=complex)
    a1 = np.array([[0, math.sqrt(gamma)], [0, 0]], dtype=complex)
    d0 = np.array([[1, 0], [0, math.sqrt(1 - lam)]], dtype=complex)
    d1 = np.array([[0, 0], [0, math.sqrt(lam)]], dtype=complex)
    return [d @ a for d in (d0, d1) for a in (a0, a1)]


def noisy_density_matrix(circuit, p1: float, p2: float, t1_us: float, t2_us: float,
                         g1_ns: float, g2_ns: float) -> np.ndarray:
    """Reference for density_matrix_engine.cpp: same noise placement, built from explicit Kraus operators."""
    n = circuit.num_qubits
    dim = 1 << n
    rho = np.zeros((dim, dim), dtype=complex)
    rho[0, 0] = 1.0
    relax1 = relaxation_kraus(g1_ns, t1_us, t2_us)
    relax2 = relaxation_kraus(g2_ns, t1_us, t2_us)
    for op in circuit.ops:
        u, qs = gate_of(op)
        full = full_operator(n, u, qs)
        rho = full @ rho @ full.conj().T
        if len(qs) == 1:
            if op.name.lower() in ("rz", "p", "u1"):
                continue
            rho = apply_kraus(rho, n, depolarizing_kraus(p1, 1), qs)
            rho = apply_kraus(rho, n, relax1, qs)
        else:
            rho = apply_kraus(rho, n, depolarizing_kraus(p2, len(qs)), qs)
            for q in qs:
                rho = apply_kraus(rho, n, relax2, [q])
    return rho


def schmidt_entropies_bits(psi: np.ndarray, n: int) -> np.ndarray:
    """Entanglement entropy (bits) of the cut between qubits [0..c] and [c+1..n-1], for c = 0..n-2."""
    out = []
    for cut in range(n - 1):
        m = psi.reshape(1 << (n - cut - 1), 1 << (cut + 1))
        s = np.linalg.svd(m, compute_uv=False) ** 2
        s = s[s > 1e-16]
        out.append(float(-(s * np.log2(s)).sum()))
    return np.array(out)


def z_expectations(psi: np.ndarray, n: int) -> np.ndarray:
    idx = np.arange(1 << n)
    prob = np.abs(psi) ** 2
    return np.array([float(np.sum(prob * np.where((idx >> q) & 1, -1.0, 1.0))) for q in range(n)])


def pauli_hamiltonian_matrix(terms: Dict[str, float]) -> np.ndarray:
    return sum(c * pauli_operator(s) for s, c in terms.items())
