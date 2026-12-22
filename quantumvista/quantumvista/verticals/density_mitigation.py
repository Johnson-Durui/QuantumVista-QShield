"""
QuantumVista Cloud v4.3 — Exact Kraus Density-Matrix Unitary Gate-Folding ZNE
=============================================================================

Performs TRUE hardware-realistic Zero-Noise Extrapolation (Giurgica-Tiron et al., IEEE QCE 2020)
by explicitly inserting global unitary folds U -> U (U^dag U)^k at noise scale factors
lambda in {1, 3, 5, 7} and executing every folded circuit on the C++20 OpenMP exact 2^n x 2^n
Kraus noisy density-matrix simulator (1Q/2Q depolarizing + T1/T2 thermal relaxation)!

Returns exact density-matrix Purity Tr(rho^2), von Neumann entropy S(rho), state fidelity
vs ideal, and Linear / Richardson / Exponential ZNE error mitigation comparisons.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Sequence

import numpy as np

from ..simulators.cpp_engine import run_density_matrix_cpp, run_statevector_cpp
from ..statevector import GateOp, QuantumCircuit


def _invert_gate_op(op: GateOp) -> GateOp:
    """Exact unitary adjoint G^dag for supported single- and two-qubit gates."""
    g = op.name.lower()
    if g in ("i", "id", "x", "y", "z", "h", "cx", "cnot", "cz", "swap", "ccx"):
        return GateOp(op.name, op.targets, op.controls, op.params)
    if g == "s":
        return GateOp("sdg", op.targets, op.controls, ())
    if g == "sdg":
        return GateOp("s", op.targets, op.controls, ())
    if g == "t":
        return GateOp("tdg", op.targets, op.controls, ())
    if g == "tdg":
        return GateOp("t", op.targets, op.controls, ())
    if g in ("rx", "ry", "rz", "rzz", "crx", "cry", "crz"):
        return GateOp(op.name, op.targets, op.controls, tuple(-float(p) for p in op.params))
    if g in ("u", "u3") and len(op.params) == 3:
        th, ph, lam = (float(p) for p in op.params)
        return GateOp("u3", op.targets, op.controls, (-th, -lam, -ph))
    return GateOp(op.name, op.targets, op.controls, tuple(-float(p) for p in op.params))


def fold_circuit_globally(circuit: QuantumCircuit, scale_factor: int) -> QuantumCircuit:
    """
    Global unitary folding: lambda = 2k + 1 -> U (U^dag U)^k.
    Mathematically identical to U in the noiseless limit (U^dag U = I), while scaling
    physical gate noise & decoherence duration by exactly lambda!
    """
    lam = int(scale_factor)
    if lam < 1 or lam % 2 == 0:
        raise ValueError(f"Global unitary fold factor must be odd >= 1 (got {scale_factor}).")
    k = (lam - 1) // 2
    folded = QuantumCircuit(circuit.num_qubits, name=f"{circuit.name}_fold_{lam}")
    adj_ops = [_invert_gate_op(op) for op in reversed(circuit.ops)]
    for op in circuit.ops:
        folded.ops.append(op)
    for _ in range(k):
        for op in adj_ops:
            folded.ops.append(op)
        for op in circuit.ops:
            folded.ops.append(op)
    return folded


def _build_benchmark_circuit(num_qubits: int) -> QuantumCircuit:
    qc = QuantumCircuit(num_qubits, name=f"dm_zne_{num_qubits}q")
    for q in range(num_qubits):
        qc.ry(0.55 + 0.12 * q, q)
    for q in range(num_qubits - 1):
        qc.cx(q, q + 1)
    for q in range(num_qubits):
        qc.rz(0.30 * (q + 1), q)
    for q in range(num_qubits - 1, 0, -1):
        qc.cx(q - 1, q)
    return qc


def _zz_chain_expectation(diag_probs: np.ndarray, num_qubits: int) -> float:
    """Compute exact <Z_0 Z_1 ... Z_{n-1}> parity observable from computational diagonal."""
    idx = np.arange(1 << num_qubits, dtype=np.int64)
    # Count popcount parity
    parity = np.zeros_like(idx)
    for bit in range(num_qubits):
        parity ^= (idx >> bit) & 1
    signs = np.where(parity == 0, 1.0, -1.0)
    return float(np.dot(diag_probs, signs))


def run_density_matrix_unitary_zne(
    num_qubits: int = 6,
    p_depol_1q: float = 0.001,
    p_depol_2q: float = 0.012,
    t1_us: float = 110.0,
    t2_us: float = 70.0,
    scale_factors: Sequence[int] = (1, 3, 5, 7),
) -> Dict[str, Any]:
    """
    Execute real Unitary Gate-Folding ZNE on the C++20 Exact Kraus Density Matrix simulator!
    """
    t0 = time.perf_counter()
    n = max(2, min(8, int(num_qubits)))
    base_qc = _build_benchmark_circuit(n)

    # Ideal noiseless reference
    ideal_sv = run_statevector_cpp(base_qc, shots=0)
    ideal_probs = ideal_sv["re"] ** 2 + ideal_sv["im"] ** 2
    ideal_exp = _zz_chain_expectation(ideal_probs, n)

    lam_list = [int(s) for s in scale_factors]
    points: List[Dict[str, Any]] = []
    exps: List[float] = []

    for lam in lam_list:
        f_qc = fold_circuit_globally(base_qc, lam)
        dm = run_density_matrix_cpp(
            f_qc,
            p_depol_1q=p_depol_1q,
            p_depol_2q=p_depol_2q,
            t1_us=t1_us,
            t2_us=t2_us,
            compute_ideal_fidelity=True,
        )
        diag_p = np.real(np.diag(dm["rho"]))
        exp_val = _zz_chain_expectation(diag_p, n)
        exps.append(exp_val)
        points.append(
            {
                "scale_factor": lam,
                "num_gates": len(f_qc.ops),
                "expectation_val": round(exp_val, 6),
                "abs_error": round(abs(exp_val - ideal_exp), 6),
                "purity": dm["purity"],
                "von_neumann_entropy_bits": dm["von_neumann_entropy_bits"],
                "state_fidelity_vs_ideal": dm["state_fidelity_vs_ideal"],
                "elapsed_ms": dm["elapsed_ms"],
            }
        )

    xs = np.array(lam_list, dtype=np.float64)
    ys = np.array(exps, dtype=np.float64)

    # 1. Linear ZNE (first 2 points lambda = 1, 3)
    lin_coef = np.polyfit(xs[:2], ys[:2], 1)
    zne_linear = float(lin_coef[1])

    # 2. Richardson (degree-2 Lagrange extrapolation on lambda = 1, 3, 5)
    rich_k = min(3, len(xs))
    rich_poly = np.polyfit(xs[:rich_k], ys[:rich_k], rich_k - 1)
    zne_richardson = float(rich_poly[-1])

    # 3. Exponential decay fit y(lambda) = A * exp(-gamma * lambda) on strictly same-sign values
    if all(y * ys[0] > 1e-8 for y in ys[:3]):
        sign0 = 1.0 if ys[0] >= 0 else -1.0
        log_y = np.log(np.abs(ys[:3]))
        slope, intercept = np.polyfit(xs[:3], log_y, 1)
        zne_exp = float(sign0 * math.exp(intercept))
    else:
        zne_exp = zne_richardson

    raw_err = abs(ys[0] - ideal_exp)
    lin_err = abs(zne_linear - ideal_exp)
    rich_err = abs(zne_richardson - ideal_exp)
    exp_err = abs(zne_exp - ideal_exp)
    best_err = min(lin_err, rich_err, exp_err)

    return {
        "engine": "cpp20_openmp_density_matrix_unitary_folding_zne",
        "num_qubits": n,
        "matrix_dim": 1 << n,
        "noise_params": {
            "p_depol_1q": p_depol_1q,
            "p_depol_2q": p_depol_2q,
            "t1_us": t1_us,
            "t2_us": t2_us,
        },
        "ideal_expectation": round(ideal_exp, 6),
        "raw_noisy_expectation": round(float(ys[0]), 6),
        "raw_abs_error": round(raw_err, 6),
        "zne_extrapolations": {
            "linear_val": round(zne_linear, 6),
            "linear_abs_error": round(lin_err, 6),
            "richardson_val": round(zne_richardson, 6),
            "richardson_abs_error": round(rich_err, 6),
            "exponential_val": round(zne_exp, 6),
            "exponential_abs_error": round(exp_err, 6),
            "best_error_reduction_factor": round(raw_err / max(1e-7, best_err), 2),
        },
        "folded_points": points,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
