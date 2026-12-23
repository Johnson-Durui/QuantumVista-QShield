"""Run up to 32 circuits in one call, each on the engine that fits it.

  stabilizer       Clifford circuits, sampled
  density_matrix   circuits with noise, up to 10 qubits
  statevector      everything else

Each item asks either for counts (`primitive: "sampler"`) or for expectation values of Pauli strings
(`primitive: "estimator"`). Noise means the average error rates of the chosen simulated device, applied to the
gates of the circuit as it was sent in; readout errors are not included.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..compiler import from_qasm2
from ..dag_compiler import QuantumPassManager
from ..hardware import DEFAULT_BACKEND, get_backend
from ..simulators.cpp_engine import (
    pauli_expectation_cpp,
    run_density_matrix_cpp,
    run_stabilizer_shots_cpp,
    run_statevector_cpp,
)
from ..statevector import QuantumCircuit

MAX_ITEMS = 32
MAX_SHOTS = 100_000
_MODES = ("auto", "stabilizer", "statevector", "density_matrix")


def clifford_ops(circuit: QuantumCircuit) -> Optional[List[Tuple[str, int, int]]]:
    """The circuit as operations of the stabilizer engine, or None if it has a gate that is not Clifford."""
    ops: List[Tuple[str, int, int]] = []
    for op in circuit.ops:
        name = op.name.lower()
        if len(op.controls) == 1 and len(op.targets) == 1 and name in ("x", "z"):
            ops.append(("c" + name, op.controls[0], op.targets[0]))
        elif not op.controls and len(op.targets) == 1 and name in ("h", "s", "sdg", "x", "y", "z"):
            ops.append((name, op.targets[0], -1))
        elif name == "id" and not op.controls:
            continue
        else:
            return None
    return ops


def _observables(raw: Any, num_qubits: int, item: str) -> List[Tuple[str, float]]:
    if not raw:
        raise ValueError(f"{item}: an estimator needs `observables`, e.g. [{{\"pauli\": \"{'Z' * num_qubits}\"}}]")
    out = []
    for term in raw:
        pauli, coeff = (term, 1.0) if isinstance(term, str) else (term.get("pauli", ""), term.get("coeff", 1.0))
        pauli = str(pauli).strip().upper()
        if len(pauli) != num_qubits or set(pauli) - set("IXYZ"):
            raise ValueError(f"{item}: observable {pauli!r} needs {num_qubits} letters out of I, X, Y, Z")
        out.append((pauli, float(coeff)))
    return out


def _pauli_expectation_rho(rho: np.ndarray, pauli: str) -> float:
    """Tr(rho P); the first letter of the string belongs to qubit 0."""
    idx = np.arange(rho.shape[0])
    flip = sum(1 << q for q, ch in enumerate(pauli) if ch in "XY")
    sign = np.ones(rho.shape[0])
    for q, ch in enumerate(pauli):
        if ch in "YZ":
            sign = sign * np.where((idx >> q) & 1, -1.0, 1.0)
    # P|k> = i^(number of Y) * sign(k) |k ^ flip>, so Tr(rho P) = sum_k rho[k, k ^ flip] <k ^ flip|P|k>.
    return float(np.real(np.sum(rho[idx, idx ^ flip] * sign) * 1j ** pauli.count("Y")))


def execute_runtime_batch_pubs(
    pubs: Sequence[Mapping[str, Any]],
    backend_id: str = DEFAULT_BACKEND,
    opt_level: int = 3,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Run a list of items.

    Item fields: `qasm` (OpenQASM 2, required), `pub_id`, `primitive` ("sampler" or "estimator"), `shots`
    (1 to 100000), `observables` ([{"pauli": "ZZ", "coeff": 1.0}], first letter = qubit 0), `noisy`, and
    `execution_mode` ("auto" or one of the engines above). Every circuit is also compiled for the device; the
    answer has the size of the result, but the simulation runs the circuit as it was sent in.
    """
    if not 1 <= len(pubs) <= MAX_ITEMS:
        raise ValueError(f"a batch has 1 to {MAX_ITEMS} items, not {len(pubs)}")
    t_start = time.perf_counter()
    backend = get_backend(backend_id)
    compiler = QuantumPassManager(backend, optimization_level=opt_level)
    compiled: Dict[str, Dict[str, Any]] = {}
    engines: Dict[str, int] = {}
    results: List[Dict[str, Any]] = []

    for index, pub in enumerate(pubs):
        item = str(pub.get("pub_id") or f"pub_{index}")
        primitive = str(pub.get("primitive", "sampler"))
        mode = str(pub.get("execution_mode", "auto"))
        shots = int(pub.get("shots", 1024))
        if primitive not in ("sampler", "estimator"):
            raise ValueError(f'{item}: primitive must be "sampler" or "estimator"')
        if mode not in _MODES:
            raise ValueError(f"{item}: execution_mode must be one of {', '.join(_MODES)}")
        if not 1 <= shots <= MAX_SHOTS:
            raise ValueError(f"{item}: shots must be 1 to {MAX_SHOTS}")
        qasm = str(pub.get("qasm", ""))
        circuit = from_qasm2(qasm)
        n = circuit.num_qubits
        noisy = bool(pub.get("noisy", False))
        stab_ops = clifford_ops(circuit)
        if mode == "auto":
            if noisy:
                mode = "density_matrix"
            else:
                mode = "stabilizer" if primitive == "sampler" and stab_ops is not None else "statevector"
        elif noisy and mode != "density_matrix":
            raise ValueError(f"{item}: noise needs execution_mode density_matrix or auto")
        if mode == "stabilizer" and (stab_ops is None or primitive != "sampler"):
            raise ValueError(f"{item}: the stabilizer engine samples Clifford circuits only")
        observables = _observables(pub.get("observables"), n, item) if primitive == "estimator" else []

        t0 = time.perf_counter()
        reused = qasm in compiled
        if not reused:
            art = compiler.compile(circuit)
            compiled[qasm] = {
                "inserted_swaps": art.inserted_swaps,
                "estimated_fidelity": art.estimated_fidelity,
                "compiled_depth": art.compiled_stats["dag_depth"],
                "compiled_two_qubit_gates": art.compiled_stats["two_qubit_gates"],
            }
        compile_ms = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        out: Dict[str, Any] = {"pub_id": item, "primitive": primitive, "num_qubits": n, "num_gates": len(circuit.ops),
                               "is_clifford": stab_ops is not None}
        values: List[float] = []
        if mode == "density_matrix":
            noise = backend.noise_parameters() if noisy else {
                "p_depol_1q": 0.0, "p_depol_2q": 0.0, "t1_us": 0.0, "t2_us": 0.0}
            dm = run_density_matrix_cpp(circuit, **noise)
            out["engine"] = dm["engine"]
            out["noise"] = {**noise, "purity": dm["purity"], "fidelity_with_ideal_state": dm["state_fidelity_vs_ideal"]}
            if primitive == "sampler":
                p = np.clip(np.real(np.diag(dm["rho"])), 0.0, None)
                drawn = np.random.default_rng(seed + index).multinomial(shots, p / p.sum())
                out["counts"] = {format(int(k), f"0{n}b"): int(drawn[k]) for k in np.flatnonzero(drawn)}
            values = [_pauli_expectation_rho(dm["rho"], pauli) for pauli, _ in observables]
        elif mode == "stabilizer":
            ops = [*(stab_ops or []), *(("measure", q, -1) for q in range(n))]
            run = run_stabilizer_shots_cpp(n, ops, shots=shots, seed=seed + index)
            out["engine"] = run["engine"]
            keys, counts = np.unique(run["samples"] @ (1 << np.arange(n)), return_counts=True)
            out["counts"] = {format(int(k), f"0{n}b"): int(c) for k, c in zip(keys, counts)}
        else:
            run = run_statevector_cpp(circuit, shots=shots if primitive == "sampler" else 0, seed=seed + index)
            out["engine"] = run["engine"]
            if primitive == "sampler":
                out["counts"] = run["counts"]
            values = [pauli_expectation_cpp(n, run["re"], run["im"], pauli) for pauli, _ in observables]
        if primitive == "sampler":
            out["shots"] = shots
        else:
            out["expectation_value"] = float(sum(c * v for (_, c), v in zip(observables, values)))
            out["observables"] = [{"pauli": p, "coeff": c, "expectation": v} for (p, c), v in zip(observables, values)]
        out["compilation"] = {**compiled[qasm], "reused": reused}
        out["elapsed_ms"] = {"compile": round(compile_ms, 3), "run": round((time.perf_counter() - t0) * 1000.0, 3)}
        engines[out["engine"]] = engines.get(out["engine"], 0) + 1
        results.append(out)

    return {
        "backend_id": backend_id,
        "opt_level": opt_level,
        "total_pubs": len(results),
        "compilations_reused": sum(r["compilation"]["reused"] for r in results),
        "engines": engines,
        "elapsed_ms": round((time.perf_counter() - t_start) * 1000.0, 3),
        "results": results,
    }
