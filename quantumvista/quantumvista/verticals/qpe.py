"""Quantum phase estimation on the state-vector engine.

The unitary is the phase gate P(2 pi phi) with eigenstate |1>, so the phase is
known in advance and the outcome distribution can be compared with its closed
form (Nielsen and Chuang, section 5.2). Counting qubits are q[0] (least
significant) to q[m-1]; q[m] holds the eigenstate.
"""

from __future__ import annotations

import math
from typing import Any, Dict

import numpy as np

from ..simulators.cpp_engine import run_statevector_cpp
from ..statevector import QuantumCircuit

__all__ = ["qpe_circuit", "qpe_exact_distribution", "run_qpe_eigenphase"]


def qpe_circuit(phase: float, counting_qubits: int) -> QuantumCircuit:
    m = counting_qubits
    qc = QuantumCircuit(m + 1, name=f"qpe_{m}bit")
    qc.x(m)
    for k in range(m):
        qc.h(k)
    for k in range(m):
        qc.cp(2.0 * math.pi * phase * (1 << k), k, m)
    # Inverse quantum Fourier transform of the counting register.
    for i in range(m // 2):
        qc.swap(i, m - 1 - i)
    for j in range(m):
        for k in range(j):
            qc.cp(-math.pi / (1 << (j - k)), k, j)
        qc.h(j)
    return qc


def qpe_exact_distribution(phase: float, counting_qubits: int) -> np.ndarray:
    """Closed form: P(y) = sin^2(pi N d) / (N sin(pi d))^2 with d = phase - y/N, N = 2^m."""
    n = 1 << counting_qubits
    d = phase - np.arange(n) / n
    s = np.sin(math.pi * d)
    out = np.ones(n)
    far = np.abs(s) > 1e-12
    out[far] = (np.sin(math.pi * n * d[far]) / (n * s[far])) ** 2
    return out


def run_qpe_eigenphase(target_phase: float = 0.3125, counting_qubits: int = 5) -> Dict[str, Any]:
    """Estimate `target_phase` (taken modulo 1) with 2 to 12 counting qubits."""
    m = int(counting_qubits)
    if not 2 <= m <= 12:
        raise ValueError("counting_qubits must be 2 to 12")
    if not math.isfinite(target_phase):
        raise ValueError("target_phase must be finite")
    phi = float(target_phase) % 1.0
    qc = qpe_circuit(phi, m)
    sv = run_statevector_cpp(qc)
    probs = (sv["re"] ** 2 + sv["im"] ** 2).reshape(2, 1 << m).sum(axis=0)
    exact = qpe_exact_distribution(phi, m)
    y = int(np.argmax(probs))
    est = y / (1 << m)
    err = abs(est - phi)
    top = np.argsort(-probs)[:6]
    return {
        "algorithm": "quantum phase estimation",
        "engine": sv["engine"],
        "counting_qubits": m,
        "total_qubits": m + 1,
        "gate_count": len(qc.ops),
        "true_phase": phi,
        "estimated_phase": est,
        "phase_error": min(err, 1.0 - err),
        "resolution": 1.0 / (1 << m),
        "probability_of_estimate": float(probs[y]),
        "max_deviation_from_closed_form": float(np.max(np.abs(probs - exact))),
        "top_outcomes": [{"y": int(k), "phase": int(k) / (1 << m), "probability": float(probs[k])} for k in top],
        "elapsed_ms": sv["elapsed_ms"],
    }
