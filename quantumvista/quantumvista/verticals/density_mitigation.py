"""Zero-noise extrapolation (ZNE) on the exact noisy density matrix, compared with the ideal result.

The circuit is folded globally, U -> U (U^dag U)^k, which multiplies the number of gates (and so the gate noise)
by the scale factor 1, 3 or 5 without changing the ideal circuit. Each folded circuit runs on the density-matrix
engine; the same readout error is applied at every scale; with shots > 0 each distribution is sampled.

Everything that turns the three results into one is fixed before the run and never looks at the ideal answer:
  * outcome probabilities: Richardson extrapolation to scale 0 with the weights 15/8, -5/4, 3/8 (the quadratic
    through the three points); negative values are set to 0 and the result is renormalised;
  * the parity <Z...Z>: the same weights applied to the three parities.
Readout error does not grow with the scale, so extrapolation cannot remove it; the result shows how much is left.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional, Union

import numpy as np

from ..compiler import from_qasm2
from ..simulators.cpp_engine import run_density_matrix_cpp, run_statevector_cpp
from ..statevector import GateOp, QuantumCircuit

__all__ = ["invert_gate", "fold_circuit_globally", "compare_noise_and_zne", "SCALE_FACTORS", "RICHARDSON_WEIGHTS"]

SCALE_FACTORS = (1, 3, 5)
RICHARDSON_WEIGHTS = (15 / 8, -5 / 4, 3 / 8)  # Lagrange polynomial through x = 1, 3, 5, evaluated at x = 0
MAX_QUBITS = 8

_SELF_INVERSE = {"id", "i", "h", "x", "y", "z", "swap"}
_SWAPPED = {"s": "sdg", "sdg": "s", "t": "tdg", "tdg": "t", "sx": "sxdg", "sxdg": "sx"}
_NEGATED = {"rx", "ry", "rz", "p", "u1", "rzz", "rxx", "ryy"}


def invert_gate(op: GateOp) -> GateOp:
    """The adjoint of one gate, with the same controls and targets."""
    name = op.name.lower()
    if name in _SELF_INVERSE:
        return op
    if name in _SWAPPED:
        return GateOp(_SWAPPED[name], op.targets, op.controls, op.params)
    if name in _NEGATED:
        return GateOp(name, op.targets, op.controls, tuple(-float(v) for v in op.params), op.label)
    if name in ("u3", "u") and len(op.params) == 3:
        theta, phi, lam = (float(v) for v in op.params)
        return GateOp("u3", op.targets, op.controls, (-theta, -lam, -phi), op.label)
    if name == "u2" and len(op.params) == 2:
        phi, lam = (float(v) for v in op.params)
        return GateOp("u3", op.targets, op.controls, (-math.pi / 2, -lam, -phi))
    if name == "iswap":
        raise ValueError("iswap has no inverse in this gate set: write it as rxx(-pi/2) and ryy(-pi/2) first")
    raise ValueError(f"no inverse is known for the gate {op.label or op.name!r}")


def fold_circuit_globally(circuit: QuantumCircuit, scale_factor: int) -> QuantumCircuit:
    """U (U^dag U)^k with scale factor 2k + 1."""
    lam = int(scale_factor)
    if lam < 1 or lam % 2 == 0:
        raise ValueError(f"the scale factor must be an odd positive integer (got {scale_factor})")
    inverse = [invert_gate(op) for op in reversed(circuit.ops)]
    folded = QuantumCircuit(circuit.num_qubits, name=f"{circuit.name}_fold{lam}")
    folded.ops = list(circuit.ops) + (inverse + list(circuit.ops)) * ((lam - 1) // 2)
    return folded


def _readout(p: np.ndarray, n: int, error: float) -> np.ndarray:
    """Each qubit is read wrongly with probability `error`, independently."""
    flip = np.array([[1.0 - error, error], [error, 1.0 - error]])
    t = p.reshape((2,) * n)
    for axis in range(n):
        t = np.moveaxis(np.tensordot(flip, t, axes=([1], [axis])), 0, axis)
    return t.reshape(-1)


def _parity(p: np.ndarray, n: int) -> float:
    ones = np.array([bin(k).count("1") for k in range(1 << n)])
    return float(np.dot(p, np.where(ones % 2 == 0, 1.0, -1.0)))


def _tvd(p: np.ndarray, q: np.ndarray) -> float:
    return 0.5 * float(np.sum(np.abs(p - q)))


def _hellinger_fidelity(p: np.ndarray, q: np.ndarray) -> float:
    return float(np.sum(np.sqrt(np.clip(p, 0, None) * np.clip(q, 0, None))) ** 2)


def compare_noise_and_zne(
    circuit: Union[str, QuantumCircuit],
    shots: int = 4000,
    seed: int = 2026,
    gate_1q_error: float = 0.001,
    gate_2q_error: float = 0.015,
    t1_us: float = 110.0,
    t2_us: float = 75.0,
    gate_1q_ns: float = 32.0,
    gate_2q_ns: float = 160.0,
    readout_error: float = 0.015,
) -> Dict[str, Any]:
    """Ideal, noisy and extrapolated outcome distributions of a circuit with 1 to 8 qubits.

    `circuit` is a QuantumCircuit or OpenQASM 2 text. shots = 0 uses the exact probabilities instead of samples.
    """
    t0 = time.perf_counter()
    qc = from_qasm2(circuit) if isinstance(circuit, str) else circuit
    n = qc.num_qubits
    if not 1 <= n <= MAX_QUBITS:
        raise ValueError(f"the comparison takes 1 to {MAX_QUBITS} qubits (got {n})")
    if not qc.ops:
        raise ValueError("the circuit has no gates")
    if not 0 <= int(shots) <= 1_000_000:
        raise ValueError("shots must be 0 (exact probabilities) to 1000000")
    for name, value, high in (("gate_1q_error", gate_1q_error, 0.5), ("gate_2q_error", gate_2q_error, 0.5),
                              ("readout_error", readout_error, 0.5)):
        if not 0.0 <= float(value) < high:
            raise ValueError(f"{name} must be at least 0 and below {high}")
    if not (float(t1_us) > 0 and 0 < float(t2_us) <= 2 * float(t1_us)):
        raise ValueError("t1_us must be positive and t2_us between 0 and 2 * t1_us")
    if not (float(gate_1q_ns) >= 0 and float(gate_2q_ns) >= 0):
        raise ValueError("gate times cannot be negative")

    sv = run_statevector_cpp(qc)
    ideal = sv["re"] ** 2 + sv["im"] ** 2
    rng = np.random.default_rng(seed)
    scales: List[Dict[str, Any]] = []
    measured: List[np.ndarray] = []
    for lam in SCALE_FACTORS:
        folded = fold_circuit_globally(qc, lam)
        dm = run_density_matrix_cpp(folded, p_depol_1q=float(gate_1q_error), p_depol_2q=float(gate_2q_error),
                                    t1_us=float(t1_us), t2_us=float(t2_us), gate_1q_ns=float(gate_1q_ns),
                                    gate_2q_ns=float(gate_2q_ns))
        p = _readout(np.clip(np.real(np.diag(dm["rho"])), 0.0, None), n, float(readout_error))
        p /= p.sum()
        if shots:
            p = rng.multinomial(int(shots), p) / int(shots)
        measured.append(p)
        scales.append({"scale_factor": lam, "num_gates": len(folded.ops), "parity": _parity(p, n),
                       "state_fidelity_before_readout": float(dm["state_fidelity_vs_ideal"]),
                       "purity_before_readout": float(dm["purity"])})

    zne = sum(w * p for w, p in zip(RICHARDSON_WEIGHTS, measured))
    zne = np.clip(zne, 0.0, None)
    zne /= zne.sum()
    noisy = measured[0]
    ideal_parity = _parity(ideal, n)
    zne_parity = float(sum(w * s["parity"] for w, s in zip(RICHARDSON_WEIGHTS, scales)))
    noisy_tvd, zne_tvd = _tvd(noisy, ideal), _tvd(zne, ideal)

    top = np.argsort(-np.maximum(ideal, np.maximum(noisy, zne)), kind="stable")[:16]
    return {
        "engine": "native_density_matrix",
        "num_qubits": n,
        "num_gates": len(qc.ops),
        "shots": int(shots),
        "seed": int(seed),
        "noise_model": {"gate_1q_error": float(gate_1q_error), "gate_2q_error": float(gate_2q_error),
                        "t1_us": float(t1_us), "t2_us": float(t2_us), "gate_1q_ns": float(gate_1q_ns),
                        "gate_2q_ns": float(gate_2q_ns), "readout_error": float(readout_error)},
        "extrapolation": {"scale_factors": list(SCALE_FACTORS), "weights": list(RICHARDSON_WEIGHTS),
                          "method": "Richardson (quadratic through three points), fixed before the run",
                          "probabilities": "negative values set to 0, then renormalised"},
        "scales": scales,
        "metrics": {
            "noisy_tvd": noisy_tvd,
            "zne_tvd": zne_tvd,
            "noisy_over_zne_tvd": noisy_tvd / zne_tvd if zne_tvd > 0 else None,
            "noisy_hellinger_fidelity": _hellinger_fidelity(noisy, ideal),
            "zne_hellinger_fidelity": _hellinger_fidelity(zne, ideal),
            "ideal_parity": ideal_parity,
            "noisy_parity": scales[0]["parity"],
            "zne_parity": zne_parity,
            "noisy_parity_error": abs(scales[0]["parity"] - ideal_parity),
            "zne_parity_error": abs(zne_parity - ideal_parity),
        },
        "distribution": [{"bitstring": format(int(k), f"0{n}b"), "ideal": float(ideal[k]), "noisy": float(noisy[k]),
                          "zne": float(zne[k])} for k in top],
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }
