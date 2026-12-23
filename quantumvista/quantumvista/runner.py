"""Run an OpenQASM 2 circuit on one of four engines and return the outcome probabilities.

  statevector     exact, up to 24 qubits
  density_matrix  exact with gate noise, relaxation and readout error, up to 10 qubits
  mps             matrix product state, up to 256 qubits in a line (gates on neighbours only); exact unless
                  Schmidt values are dropped (`discarded_weight` > 0); gives P(qubit reads 1) for each qubit
  stabilizer      Clifford circuits (H, S, X, Y, Z, CX, CZ), up to 2048 qubits; samples shots

Bit strings list qubit n-1 first and qubit 0 last.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

import numpy as np

from .compiler import from_qasm2
from .runtime.batch_runtime import clifford_ops
from .simulators.cpp_engine import (
    run_density_matrix_cpp, run_mps_tensor_network_cpp, run_stabilizer_shots_cpp, run_statevector_cpp,
)
from .statevector import QuantumCircuit
from .verticals.density_mitigation import _readout

__all__ = ["ENGINES", "run_qasm", "circuit_to_mps_ops"]

ENGINES = ("statevector", "density_matrix", "mps", "stabilizer")
MAX_LISTED = 4096
NOISE_DEFAULTS = {"gate_1q_error": 0.001, "gate_2q_error": 0.01, "t1_us": 120.0, "t2_us": 80.0,
                  "gate_1q_ns": 32.0, "gate_2q_ns": 160.0, "readout_error": 0.0}


def circuit_to_mps_ops(circuit: QuantumCircuit) -> List[Tuple[str, int, int, float]]:
    """The circuit as operations of the MPS engine; refuses what it cannot run."""
    ops: List[Tuple[str, int, int, float]] = []
    for k, op in enumerate(circuit.ops):
        name, label = op.name.lower(), op.label or op.name
        if len(op.params) > 1:
            raise ValueError(f"gate {k} ({label}): the MPS engine takes gates with at most one angle")
        angle = float(op.params[0]) if op.params else 0.0
        if op.controls:
            if len(op.controls) != 1 or len(op.targets) != 1 or name not in ("x", "z", "rx", "ry", "rz"):
                raise ValueError(f"gate {k} ({label}): the MPS engine does not support it")
            ops.append(({"x": "cx", "z": "cz"}.get(name, "c" + name), op.controls[0], op.targets[0], angle))
        elif len(op.targets) == 2:
            ops.append((name, op.targets[0], op.targets[1], angle))
        else:
            ops.append((name, op.targets[0], -1, angle))
    return ops


def _listed(p: np.ndarray, n: int) -> Dict[str, float]:
    order = np.argsort(-p, kind="stable")[:MAX_LISTED]
    return {format(int(k), f"0{n}b"): float(p[k]) for k in order if p[k] > 1e-12}


def _marginals(p: np.ndarray, n: int) -> List[float]:
    idx = np.arange(p.size)
    return [float(p[(idx >> q) & 1 == 1].sum()) for q in range(n)]


def _counts(samples: np.ndarray, n: int) -> Dict[str, int]:
    """Counts of the most frequent outcomes (at most MAX_LISTED of them)."""
    values, counts = np.unique(samples, return_counts=True)
    order = np.argsort(-counts, kind="stable")[:MAX_LISTED]
    return {format(int(values[k]), f"0{n}b"): int(counts[k]) for k in order}


def _noise(noise: Optional[Mapping[str, float]]) -> Dict[str, float]:
    unknown = set(noise or {}) - set(NOISE_DEFAULTS)
    if unknown:
        raise ValueError(f"unknown noise parameter(s): {', '.join(sorted(unknown))}")
    out = {k: float(v) for k, v in {**NOISE_DEFAULTS, **(noise or {})}.items()}
    for key in ("gate_1q_error", "gate_2q_error", "readout_error"):
        if not 0.0 <= out[key] < 0.5:
            raise ValueError(f"{key} must be at least 0 and below 0.5")
    if not (out["t1_us"] > 0 and 0 < out["t2_us"] <= 2 * out["t1_us"]):
        raise ValueError("t1_us must be positive and t2_us between 0 and 2 * t1_us")
    if out["gate_1q_ns"] < 0 or out["gate_2q_ns"] < 0:
        raise ValueError("gate times cannot be negative")
    return out


def run_qasm(qasm: str, engine: str = "statevector", shots: int = 0, seed: int = 2026, chi_max: int = 32,
             noise: Optional[Mapping[str, float]] = None) -> Dict[str, Any]:
    """Simulate the circuit; `noise` only for the density matrix (keys as in NOISE_DEFAULTS)."""
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {', '.join(ENGINES)}")
    if not 0 <= int(shots) <= 1_000_000:
        raise ValueError("shots must be 0 to 1000000")
    if noise is not None and engine != "density_matrix":
        raise ValueError("noise parameters apply to the density_matrix engine only")
    qc = from_qasm2(qasm)
    n, shots = qc.num_qubits, int(shots)
    out: Dict[str, Any] = {"engine": engine, "num_qubits": n, "num_gates": len(qc.ops),
                           "bit_order": "qubit n-1 first, qubit 0 last", "shots": shots, "counts": None}
    rng = np.random.default_rng(seed)

    if engine == "statevector":
        sv = run_statevector_cpp(qc, shots=shots, seed=seed)
        p = sv["re"] ** 2 + sv["im"] ** 2
        out.update(probabilities_are="exact", probabilities=_listed(p, n), qubit_one_probabilities=_marginals(p, n),
                   counts=sv["counts"])
    elif engine == "density_matrix":
        model = _noise(noise)
        dm = run_density_matrix_cpp(qc, p_depol_1q=model["gate_1q_error"], p_depol_2q=model["gate_2q_error"],
                                    t1_us=model["t1_us"], t2_us=model["t2_us"], gate_1q_ns=model["gate_1q_ns"],
                                    gate_2q_ns=model["gate_2q_ns"])
        p = _readout(np.clip(np.real(np.diag(dm["rho"])), 0.0, None), n, model["readout_error"])
        p /= p.sum()
        out.update(probabilities_are="exact for the noise model", noise_model=model,
                   probabilities=_listed(p, n), qubit_one_probabilities=_marginals(p, n),
                   purity_before_readout=float(dm["purity"]),
                   state_fidelity_before_readout=float(dm["state_fidelity_vs_ideal"]))
        if shots:
            out["counts"] = _counts(rng.choice(p.size, size=shots, p=p), n)
    elif engine == "mps":
        if shots:
            raise ValueError("the MPS engine gives P(qubit reads 1) for each qubit; it does not sample shots")
        if n < 2:
            raise ValueError("the MPS engine needs at least 2 qubits")
        mps = run_mps_tensor_network_cpp(n, circuit_to_mps_ops(qc), chi_max=int(chi_max))
        out.update(probabilities_are="exact" if mps["discarded_weight"] == 0.0 else "approximate (Schmidt values dropped)",
                   probabilities=None,
                   qubit_one_probabilities=[(1.0 - z) / 2.0 for z in mps["z_expectations"]],
                   **{k: mps[k] for k in ("chi_max", "max_bond_dim_used", "discarded_weight",
                                          "truncation_fidelity_bound", "bond_entanglement_entropy_bits")})
    else:
        ops = clifford_ops(qc)
        if ops is None:
            raise ValueError("the stabilizer engine runs Clifford circuits only (h, s, sdg, x, y, z, cx, cz)")
        if not 1 <= shots <= 100_000:
            raise ValueError("the stabilizer engine samples: give 1 to 100000 shots")
        samples = run_stabilizer_shots_cpp(n, ops + [("measure", q, -1) for q in range(n)], shots, seed)["samples"]
        out.update(probabilities_are="estimated from the shots", probabilities=None,
                   qubit_one_probabilities=[float(v) for v in samples.mean(axis=0)])
        if n <= 62:
            out["counts"] = _counts(samples.astype(np.uint64) @ (np.uint64(1) << np.arange(n, dtype=np.uint64)), n)
    return out
