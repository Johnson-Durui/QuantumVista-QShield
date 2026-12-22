"""
QuantumVista Cloud Enterprise v6.0 — Batch Primitives Runtime (Sampler & Estimator PUBs)
========================================================================================

Qiskit Runtime V2 / OriginQ Cloud-style batched execution engine featuring:
  1. SHA-256 compilation deduplication across identical QASM workloads in a batch.
  2. Intelligent Heterogeneous C++20 Auto-Routing:
       - Pure Clifford Sampler PUBs      -> C++20 64-Bit Bit-Packed POPCNT Stabilizer
       - Noisy PUBs (n <= 10)            -> C++20 Exact Kraus Density Matrix (T1/T2 + Depol)
       - General Non-Clifford / Estimator -> C++20 SoA AVX2+FMA Statevector + Native Pauli <P>
  3. Per-PUB microsecond observability spans (`parse_ms`, `compile_ms`, `exec_ms`) & batch KPIs.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from ..compiler import from_qasm2
from ..dag_compiler import QuantumPassManager
from ..hardware import get_backend
from ..simulators.cpp_engine import (
    pauli_expectation_cpp,
    run_density_matrix_cpp,
    run_stabilizer_shots_cpp,
    run_statevector_cpp,
)
from ..statevector import QuantumCircuit

_CLIFFORD_GATES = frozenset({"h", "s", "sdg", "x", "y", "z", "cx", "cz"})


def _is_pure_clifford(circuit: QuantumCircuit) -> bool:
    for op in circuit.ops:
        nm = op.name.lower()
        if nm == "x" and len(op.controls) == 1:
            nm = "cx"
        elif nm == "z" and len(op.controls) == 1:
            nm = "cz"
        elif len(op.controls) > 0:
            return False
        if nm not in _CLIFFORD_GATES:
            return False
    return True


def _circuit_to_stabilizer_ops(circuit: QuantumCircuit) -> List[tuple[str, int, int]]:
    ops: List[tuple[str, int, int]] = []
    for op in circuit.ops:
        nm = op.name.lower()
        if nm == "x" and len(op.controls) == 1:
            ops.append(("cx", int(op.controls[0]), int(op.targets[0])))
        elif nm == "z" and len(op.controls) == 1:
            ops.append(("cz", int(op.controls[0]), int(op.targets[0])))
        else:
            ops.append((nm, int(op.targets[0]), -1))
    for q in range(circuit.num_qubits):
        ops.append(("measure", q, -1))
    return ops


def execute_runtime_batch_pubs(
    pubs: Sequence[Dict[str, Any]],
    backend_id: str = "wukong_12q_grid",
    opt_level: int = 3,
    seed: int = 2026,
) -> Dict[str, Any]:
    """
    Execute a batch of Primitive Unified Blocs (PUBs) with SHA-256 compile caching
    and heterogeneous C++20 auto-routing.

    Each PUB dict supports:
      - `pub_id`: optional label
      - `primitive`: "sampler" | "estimator" (default "sampler")
      - `qasm`: OpenQASM 2.0 source string
      - `shots`: integer shot count (default 1024)
      - `observables`: list of {"pauli": "ZZ", "coeff": 1.0} (required for "estimator")
      - `noisy`: bool (default False; when True & n <= 10 routes to C++20 Kraus Density Matrix)
    """
    if not pubs:
        raise ValueError("Batch runtime requires at least 1 PUB item.")
    if len(pubs) > 32:
        raise ValueError("Maximum 32 PUBs per batch execution request.")

    t_batch0 = time.perf_counter()
    backend = get_backend(backend_id)
    pm = QuantumPassManager(backend, optimization_level=max(0, min(3, int(opt_level))))

    compile_cache: Dict[str, Dict[str, Any]] = {}
    cache_hits = 0
    engine_histogram: Dict[str, int] = {}
    results: List[Dict[str, Any]] = []

    for idx, pub in enumerate(pubs):
        pub_id = str(pub.get("pub_id") or f"pub_{idx}")
        primitive = str(pub.get("primitive", "sampler")).lower().strip()
        if primitive not in ("sampler", "estimator"):
            raise ValueError(f"PUB '{pub_id}': unsupported primitive '{primitive}'. Use 'sampler' or 'estimator'.")
        qasm_src = str(pub.get("qasm", "")).strip()
        if not qasm_src:
            raise ValueError(f"PUB '{pub_id}': non-empty 'qasm' string is required.")
        shots = max(64, min(16384, int(pub.get("shots", 1024))))
        exec_mode = str(pub.get("execution_mode", "auto")).lower().strip()
        if exec_mode not in ("auto", "stabilizer", "statevector", "density_matrix"):
            raise ValueError(
                f"PUB '{pub_id}': unsupported execution_mode '{exec_mode}'. "
                "Use 'auto', 'stabilizer', 'statevector', or 'density_matrix'."
            )
        noisy = bool(pub.get("noisy", False)) or (exec_mode == "density_matrix")

        t0 = time.perf_counter()
        circuit = from_qasm2(qasm_src)
        parse_ms = (time.perf_counter() - t0) * 1000.0

        # Normalize observables so both ["ZZ", "XX"] and [{"pauli": "ZZ", "coeff": 1.0}] work seamlessly
        raw_obs = pub.get("observables")
        norm_obs: List[Dict[str, Any]] = []
        if raw_obs:
            for item in raw_obs:
                if isinstance(item, str):
                    norm_obs.append({"pauli": item.strip().upper(), "coeff": 1.0})
                elif isinstance(item, dict):
                    norm_obs.append({"pauli": str(item.get("pauli", "")).strip().upper(), "coeff": float(item.get("coeff", 1.0))})
        else:
            norm_obs = [{"pauli": "Z" * circuit.num_qubits, "coeff": 1.0}]

        # SHA-256 compilation deduplication across identical QASM strings in the batch
        cache_key = hashlib.sha256(f"{backend_id}:{opt_level}:{qasm_src}".encode("utf-8")).hexdigest()[:16]
        t_c0 = time.perf_counter()
        if cache_key in compile_cache:
            comp_meta = compile_cache[cache_key]
            cache_hit = True
            cache_hits += 1
        else:
            art = pm.compile(circuit)
            comp_meta = {
                "cache_key": cache_key,
                "inserted_swaps": art.inserted_swaps,
                "estimated_fidelity": round(float(art.estimated_fidelity), 6),
                "compiled_depth": int(art.compiled_stats["dag_depth"]),
                "virtual_z_gates": art.schedule_bundle["virtual_z_zero_time_gates"],
            }
            compile_cache[cache_key] = comp_meta
            cache_hit = False
        compile_ms = (time.perf_counter() - t_c0) * 1000.0

        # Heterogeneous C++20 Engine Auto-Routing (with optional explicit execution_mode override)
        t_e0 = time.perf_counter()
        is_cliff = _is_pure_clifford(circuit)
        pub_out: Dict[str, Any] = {
            "pub_id": pub_id,
            "primitive": primitive,
            "execution_mode": exec_mode,
            "num_qubits": circuit.num_qubits,
            "num_ops": len(circuit.ops),
            "is_clifford": is_cliff,
            "compile_cache_hit": cache_hit,
            "compilation": comp_meta,
        }

        if exec_mode == "stabilizer" and (not is_cliff or primitive != "sampler"):
            raise ValueError(
                f"PUB '{pub_id}': execution_mode='stabilizer' requires a pure Clifford circuit with primitive='sampler'."
            )
        if exec_mode == "density_matrix" and circuit.num_qubits > 10:
            raise ValueError(
                f"PUB '{pub_id}': execution_mode='density_matrix' supports at most 10 qubits (got {circuit.num_qubits})."
            )

        use_dm = (exec_mode == "density_matrix") or (exec_mode == "auto" and noisy and circuit.num_qubits <= 10)
        use_stab = (exec_mode == "stabilizer") or (exec_mode == "auto" and not use_dm and primitive == "sampler" and is_cliff)

        if use_dm:
            routed_engine = "cpp20_exact_kraus_density_matrix"
            dm = run_density_matrix_cpp(
                circuit,
                p_depol_1q=0.001,
                p_depol_2q=0.008,
                t1_us=110.0,
                t2_us=75.0,
                compute_ideal_fidelity=True,
            )
            rho = np.asarray(dm["rho"], dtype=np.complex128)
            probs = np.real(np.diag(rho))
            probs = np.clip(probs, 0.0, 1.0)
            probs /= max(1e-12, float(np.sum(probs)))
            pub_out["noisy_telemetry"] = {
                "purity": round(float(dm["purity"]), 6),
                "state_fidelity_vs_ideal": round(float(dm["state_fidelity_vs_ideal"]), 6),
                "trace": round(float(dm["trace"]), 8),
            }
            if primitive == "sampler":
                rng = np.random.default_rng(seed + idx)
                draws = rng.choice(len(probs), size=shots, p=probs)
                uniq, cnt = np.unique(draws, return_counts=True)
                pub_out["counts"] = {format(int(u), f"0{circuit.num_qubits}b"): int(c) for u, c in zip(uniq, cnt)}
            else:
                total_exp = 0.0
                terms = []
                dim = 1 << circuit.num_qubits
                b_idx = np.arange(dim, dtype=np.int64)
                for term in norm_obs:
                    p_str = str(term["pauli"]).upper()
                    if len(p_str) != circuit.num_qubits:
                        raise ValueError(f"Observable '{p_str}' length must equal num_qubits ({circuit.num_qubits}).")
                    if any(ch not in "IXYZ" for ch in p_str):
                        raise ValueError(f"Observable '{p_str}' contains invalid Pauli character; expected I/X/Y/Z.")
                    coeff = float(term.get("coeff", 1.0))
                    # Exact Tr(rho * P) for arbitrary Pauli string P in {I, X, Y, Z}^n (LSB q0)
                    x_mask = sum((1 << q) for q, ch in enumerate(p_str) if ch in ("X", "Y"))
                    z_mask = sum((1 << q) for q, ch in enumerate(p_str) if ch in ("Y", "Z"))
                    y_cnt = sum(1 for ch in p_str if ch == "Y")
                    parity = np.zeros(dim, dtype=np.int8)
                    m_bits = b_idx & z_mask
                    for q in range(circuit.num_qubits):
                        parity ^= ((m_bits >> q) & 1).astype(np.int8)
                    sgn = np.where(parity == 0, 1.0, -1.0)
                    ev = float(np.real(np.sum(rho[b_idx, b_idx ^ x_mask] * sgn) * (1j ** y_cnt)))
                    total_exp += coeff * ev
                    terms.append({"pauli": p_str, "coeff": coeff, "expectation": round(ev, 6)})
                pub_out["expectation_value"] = round(total_exp, 6)
                pub_out["observable_terms"] = terms
        elif use_stab:
            routed_engine = "cpp20_bitpacked_popcnt_stabilizer"
            st_ops = _circuit_to_stabilizer_ops(circuit)
            st = run_stabilizer_shots_cpp(circuit.num_qubits, st_ops, shots=shots, seed=seed + idx)
            samples = st["samples"]
            counts: Dict[str, int] = {}
            for row in samples:
                bs = "".join("1" if int(b) else "0" for b in reversed(row))
                counts[bs] = counts.get(bs, 0) + 1
            pub_out["counts"] = counts
        else:
            routed_engine = "cpp20_soa_avx2_statevector"
            sv = run_statevector_cpp(circuit, shots=shots if primitive == "sampler" else 0, seed=seed + idx)
            if primitive == "sampler":
                pub_out["counts"] = sv["counts"]
            else:
                total_exp = 0.0
                terms = []
                for term in norm_obs:
                    p_str = str(term["pauli"]).upper()
                    if len(p_str) != circuit.num_qubits:
                        raise ValueError(f"Observable '{p_str}' length must equal num_qubits ({circuit.num_qubits}).")
                    if any(ch not in "IXYZ" for ch in p_str):
                        raise ValueError(f"Observable '{p_str}' contains invalid Pauli character; expected I/X/Y/Z.")
                    coeff = float(term.get("coeff", 1.0))
                    ev = pauli_expectation_cpp(circuit.num_qubits, sv["re"], sv["im"], p_str)
                    total_exp += coeff * ev
                    terms.append({"pauli": p_str, "coeff": coeff, "expectation": round(ev, 6)})
                pub_out["expectation_value"] = round(total_exp, 6)
                pub_out["observable_terms"] = terms

        exec_ms = (time.perf_counter() - t_e0) * 1000.0
        engine_histogram[routed_engine] = engine_histogram.get(routed_engine, 0) + 1
        pub_out["routed_engine"] = routed_engine
        pub_out["trace_spans_ms"] = {
            "parse_ms": round(parse_ms, 3),
            "compile_ms": round(compile_ms, 3),
            "exec_ms": round(exec_ms, 3),
        }
        results.append(pub_out)

    total_ms = (time.perf_counter() - t_batch0) * 1000.0
    return {
        "runtime": "QuantumVista-Batch-Primitives-V2",
        "backend_id": backend_id,
        "opt_level": opt_level,
        "total_pubs": len(results),
        "compile_cache_hits": cache_hits,
        "compile_cache_hit_ratio": round(cache_hits / max(1, len(results)), 4),
        "engine_routing_histogram": engine_histogram,
        "total_batch_ms": round(total_ms, 3),
        "results": results,
    }
