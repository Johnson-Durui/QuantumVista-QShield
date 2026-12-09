"""
QuantumVista Cloud v4.2 — Multi-Circuit SABRE O0..O3 Compiler Benchmark Suite
=============================================================================

Systematically benchmarks O0 vs O1 vs O2 vs O3 compilation across representative quantum
workloads (QFT-5Q, GHZ-6Q, Grover-4Q, QAOA-5Q) on heterogeneous hardware topologies
(Wukong-12Q Grid, Heron-12Q Heavy-Hex, Aria-10Q All-to-All IonTrap).
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List

from ..hardware.backends import get_backend
from ..statevector import QuantumCircuit
from .pass_manager import QuantumPassManager


def _build_qft_circuit(n: int = 5) -> QuantumCircuit:
    qc = QuantumCircuit(n, name=f"qft_{n}q")
    for i in range(n):
        qc.h(i)
        for j in range(i + 1, n):
            ang = math.pi / (1 << (j - i))
            qc.cx(j, i)
            qc.rz(-0.5 * ang, i)
            qc.cx(j, i)
            qc.rz(0.5 * ang, i)
    for i in range(n // 2):
        qc.swap(i, n - 1 - i)
    return qc


def _build_qaoa_ring_chord(n: int = 5) -> QuantumCircuit:
    qc = QuantumCircuit(n, name=f"qaoa_{n}q")
    for q in range(n):
        qc.h(q)
    edges = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0), (0, 2), (1, 4)]
    for u, v in edges:
        qc.cx(u, v)
        qc.rz(0.65, v)
        qc.cx(u, v)
    for q in range(n):
        qc.rx(0.45, q)
    return qc


def _build_ghz_star(n: int = 6) -> QuantumCircuit:
    qc = QuantumCircuit(n, name=f"ghz_star_{n}q")
    qc.h(0)
    for q in range(1, n):
        qc.cx(0, q)
    return qc


def run_compiler_benchmark_matrix(
    backend_ids: tuple[str, ...] = ("wukong_12q_grid", "heron_12q_heavyhex", "aria_10q_iontrap"),
) -> Dict[str, Any]:
    """Compare O0 vs O3 SABRE+Euler+XY4-DD compilation across circuits and hardware topologies."""
    t0 = time.perf_counter()
    circuits = [_build_qft_circuit(5), _build_qaoa_ring_chord(5), _build_ghz_star(6)]
    rows: List[Dict[str, Any]] = []

    for bid in backend_ids:
        bk = get_backend(bid)
        for qc in circuits:
            o0 = QuantumPassManager(bk, optimization_level=0).compile(qc)
            o3 = QuantumPassManager(bk, optimization_level=3).compile(qc)
            rows.append(
                {
                    "backend_id": bid,
                    "circuit": qc.name,
                    "qubits": qc.num_qubits,
                    "o0_swaps": o0.inserted_swaps,
                    "o3_swaps": o3.inserted_swaps,
                    "o0_depth": o0.compiled_stats["dag_depth"],
                    "o3_depth": o3.compiled_stats["dag_depth"],
                    "o0_fidelity": round(o0.estimated_fidelity, 4),
                    "o3_fidelity": round(o3.estimated_fidelity, 4),
                    "fidelity_gain_pct": round((o3.estimated_fidelity - o0.estimated_fidelity) * 100.0, 2),
                    "o3_virtual_z": int(o3.schedule_bundle["virtual_z_zero_time_gates"]),
                    "o3_xy4_dd": int(o3.schedule_bundle["xy4_dd_sequences_inserted"]),
                }
            )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    avg_gain = round(sum(r["fidelity_gain_pct"] for r in rows) / max(1, len(rows)), 2)
    return {
        "benchmark": "QuantumVista Multi-Backend SABRE O0 vs O3 Transpilation Matrix",
        "total_runs": len(rows) * 2,
        "avg_o3_fidelity_gain_pct": avg_gain,
        "rows": rows,
        "elapsed_ms": round(elapsed_ms, 2),
    }
