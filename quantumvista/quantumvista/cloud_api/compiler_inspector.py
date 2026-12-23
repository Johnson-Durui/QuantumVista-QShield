"""Step-by-step view of a compilation, and the coupling maps of the simulated devices, as plain dictionaries.

`inspect_compilation_pipeline` runs the same passes as `QuantumPassManager` and records the gate counts before
and after each one, so a caller can show where gates were added (routing) and removed (cancellation, fusion).
"""

from __future__ import annotations

import statistics
import time
from typing import Any, Dict, List, Optional, Tuple

from ..compiler import from_qasm2, optimize_circuit, to_qasm2
from ..dag_compiler.dag import CircuitDAG
from ..dag_compiler.euler import fuse_and_lower_1q_runs
from ..dag_compiler.pass_manager import QuantumPassManager
from ..dag_compiler.sabre import estimate_fidelity, sabre_route, select_noise_aware_layout
from ..dag_compiler.scheduling import schedule_and_lower_to_pulses
from ..hardware.backends import BACKEND_FLEET, DEFAULT_BACKEND, VirtualQPU, get_backend
from ..statevector import QuantumCircuit, StatevectorSimulator


def _circuit_metrics(qc: QuantumCircuit) -> Dict[str, int]:
    dag = CircuitDAG.from_circuit(qc)
    st = dag.stats()
    t_cnt = sum(1 for op in qc.ops if (op.label or op.name).lower() in ("t", "tdg"))
    return {
        "num_qubits": int(qc.num_qubits),
        "total_gates": int(st["total_gates"]),
        "single_qubit_gates": int(st["single_qubit_gates"]),
        "two_qubit_gates": int(st["two_qubit_gates"]),
        "t_count": int(t_cnt),
        "dag_depth": int(st["dag_depth"]),
    }


def _make_pass_entry(
    pass_id: str,
    name: str,
    enabled: bool,
    before: Dict[str, int],
    after: Dict[str, int],
    elapsed_ms: float,
    notes: str,
) -> Dict[str, Any]:
    return {
        "pass_id": pass_id,
        "name": name,
        "enabled": enabled,
        "gates_before": before["total_gates"],
        "gates_after": after["total_gates"],
        "depth_before": before["dag_depth"],
        "depth_after": after["dag_depth"],
        "two_qubit_before": before["two_qubit_gates"],
        "two_qubit_after": after["two_qubit_gates"],
        "t_count_before": before["t_count"],
        "t_count_after": after["t_count"],
        "gate_delta": after["total_gates"] - before["total_gates"],
        "depth_delta": after["dag_depth"] - before["dag_depth"],
        "elapsed_ms": round(elapsed_ms, 3),
        "notes": notes,
    }


def _build_gate_timeline(
    scheduled_instructions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """The first 160 scheduled gates with a drawing layer for each."""
    qubit_layer: Dict[int, int] = {}
    timeline: List[Dict[str, Any]] = []
    for idx, inst in enumerate(scheduled_instructions[:160]):
        qs = [int(q) for q in inst.get("qubits", [])]
        if not qs:
            continue
        is_vz = bool(inst.get("is_virtual_z", False))
        is_dd = bool(inst.get("is_dd_echo", False))
        if len(qs) == 1:
            q = qs[0]
            cur_layer = qubit_layer.get(q, 0)
            layer = cur_layer
            if not is_vz:
                qubit_layer[q] = cur_layer + 1
            controls: List[int] = []
            targets = [q]
        else:
            layer = max(qubit_layer.get(q, 0) for q in qs)
            for q in qs:
                qubit_layer[q] = layer + 1
            controls = [qs[0]]
            targets = [qs[1]]
        params = [round(float(p), 5) for p in inst.get("params", [])]
        timeline.append(
            {
                "index": idx,
                "gate": str(inst.get("gate", "")),
                "qubits": qs,
                "controls": controls,
                "targets": targets,
                "params": params,
                "start_ns": round(float(inst.get("start_ns", 0.0)), 2),
                "end_ns": round(float(inst.get("end_ns", 0.0)), 2),
                "duration_ns": round(float(inst.get("duration_ns", 0.0)), 2),
                "layer": int(layer),
                "is_virtual_z": is_vz,
                "is_dd_echo": is_dd,
            }
        )
    return timeline


def _compute_statevector_preview(qc: QuantumCircuit) -> Dict[str, Any]:
    if qc.num_qubits > 10:
        return {
            "computed": False,
            "num_qubits": qc.num_qubits,
            "probabilities": {},
            "bloch_vectors": [],
        }
    sim = StatevectorSimulator.run(qc)
    raw_probs = sim.probabilities()
    top_probs = {
        k: round(float(v), 5)
        for k, v in sorted(raw_probs.items(), key=lambda kv: -kv[1])[:16]
        if v > 1e-5
    }
    bloch_list = []
    for q in range(qc.num_qubits):
        bx, by, bz, purity = sim.bloch_vector(q)
        bloch_list.append(
            {
                "qubit": q,
                "x": round(float(bx), 5),
                "y": round(float(by), 5),
                "z": round(float(bz), 5),
                "purity": round(float(purity), 5),
            }
        )
    return {
        "computed": True,
        "num_qubits": qc.num_qubits,
        "probabilities": top_probs,
        "bloch_vectors": bloch_list,
    }


def inspect_compilation_pipeline(
    qasm: str,
    backend_id: str = DEFAULT_BACKEND,
    opt_level: int = 3,
) -> Dict[str, Any]:
    """Compile a circuit and report what every pass did."""
    if opt_level not in (0, 1, 2, 3):
        raise ValueError("opt_level must be 0, 1, 2 or 3")
    t_total0 = time.perf_counter()
    orig_qc = from_qasm2(qasm)
    backend = get_backend(backend_id)
    if orig_qc.num_qubits > backend.num_qubits:
        raise ValueError(
            f"the circuit needs {orig_qc.num_qubits} qubits, but {backend_id} has {backend.num_qubits}"
        )

    orig_metrics = _circuit_metrics(orig_qc)
    passes: List[Dict[str, Any]] = []
    work = orig_qc.copy()
    cur_metrics = dict(orig_metrics)

    # Pass 1: cancel and merge neighbouring gates.
    t0 = time.perf_counter()
    if opt_level >= 1:
        work = optimize_circuit(work)
    next_metrics = _circuit_metrics(work)
    passes.append(
        _make_pass_entry(
            pass_id="peephole_cancel",
            name="Cancel and merge neighbouring gates",
            enabled=opt_level >= 1,
            before=cur_metrics,
            after=next_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes="inverse pairs removed, rotations about the same axis merged" if opt_level >= 1 else "skipped at O0",
        )
    )
    cur_metrics = next_metrics

    # Pass 2: initial layout.
    t0 = time.perf_counter()
    if opt_level >= 2:
        init_layout = select_noise_aware_layout(work, backend)
        layout_note = f"chosen by error rates: {init_layout}"
    else:
        init_layout = list(range(work.num_qubits))
        layout_note = f"logical qubit k on physical qubit k: {init_layout}"
    passes.append(
        _make_pass_entry(
            pass_id="layout_selection",
            name="Initial layout",
            enabled=opt_level >= 2,
            before=cur_metrics,
            after=cur_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes=layout_note,
        )
    )

    # Pass 3: routing.
    t0 = time.perf_counter()
    if opt_level == 0:
        route_res = sabre_route(work, backend, initial_layout=init_layout, lookahead_size=0, lookahead_weight=0.0)
        sabre_note = f"no lookahead, {route_res.inserted_swaps} SWAPs"
    elif opt_level in (1, 2):
        route_res = sabre_route(work, backend, initial_layout=init_layout, lookahead_size=12, lookahead_weight=0.5)
        sabre_note = f"SABRE with lookahead 12, {route_res.inserted_swaps} SWAPs"
    else:
        candidates = [
            sabre_route(work, backend, initial_layout=init_layout, lookahead_size=sz, lookahead_weight=w)
            for sz, w in ((8, 0.35), (16, 0.50), (24, 0.65))
        ]
        route_res = max(candidates, key=lambda r: (r.estimated_fidelity, -r.inserted_swaps))
        sabre_note = f"best of three SABRE settings, {route_res.inserted_swaps} SWAPs"
    routed_qc = route_res.routed_circuit
    next_metrics = _circuit_metrics(routed_qc)
    passes.append(
        _make_pass_entry(
            pass_id="sabre_routing",
            name="Routing (SABRE)",
            enabled=True,
            before=cur_metrics,
            after=next_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes=sabre_note,
        )
    )
    cur_metrics = next_metrics

    # Pass 4: cancel again.
    t0 = time.perf_counter()
    if opt_level >= 1:
        routed_qc = optimize_circuit(routed_qc)
    next_metrics = _circuit_metrics(routed_qc)
    passes.append(
        _make_pass_entry(
            pass_id="post_route_cancel",
            name="Cancel after routing",
            enabled=opt_level >= 1,
            before=cur_metrics,
            after=next_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes="gates that the SWAPs made redundant" if opt_level >= 1 else "skipped at O0",
        )
    )
    cur_metrics = next_metrics

    # Pass 5: fuse one-qubit gates into the native set.
    t0 = time.perf_counter()
    native_qc = fuse_and_lower_1q_runs(routed_qc)
    next_metrics = _circuit_metrics(native_qc)
    passes.append(
        _make_pass_entry(
            pass_id="euler_fusion_native",
            name="Fuse one-qubit gates",
            enabled=True,
            before=cur_metrics,
            after=next_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes=f"native gates: {', '.join(backend.native_gates)}",
        )
    )
    cur_metrics = next_metrics

    # Pass 6: time line.
    t0 = time.perf_counter()
    sched = schedule_and_lower_to_pulses(
        native_qc,
        backend,
        enable_dynamical_decoupling=(opt_level >= 3),
    )
    sched_ms = (time.perf_counter() - t0) * 1000.0
    passes.append(
        _make_pass_entry(
            pass_id="schedule_dd_vz",
            name="Schedule",
            enabled=True,
            before=cur_metrics,
            after=cur_metrics,
            elapsed_ms=sched_ms,
            notes=(
                f"{sched['total_duration_ns']} ns, {sched['physical_awg_pulses']} pulses, "
                f"{sched['virtual_z_zero_time_gates']} frame changes, {sched['xy4_dd_sequences_inserted']} XY4 echoes"
            ),
        )
    )

    compiled_qasm = to_qasm2(native_qc)
    used_edges_set: set[Tuple[int, int]] = set()
    active_phys: set[int] = set(route_res.initial_layout) | set(route_res.final_layout)
    for op in native_qc.ops:
        qs = list(op.controls) + list(op.targets)
        for q in qs:
            active_phys.add(int(q))
        if len(qs) >= 2:
            u, v = int(qs[0]), int(qs[1])
            used_edges_set.add((min(u, v), max(u, v)))

    # The same circuit at every optimisation level.
    level_comparison: List[Dict[str, Any]] = []
    for lv in (0, 1, 2, 3):
        art_lv = QuantumPassManager(backend, optimization_level=lv).compile(orig_qc)
        level_comparison.append(
            {
                "opt_level": f"O{lv}",
                "initial_layout": art_lv.initial_layout,
                "inserted_swaps": int(art_lv.inserted_swaps),
                "compiled_depth": int(art_lv.compiled_stats["dag_depth"]),
                "compiled_gates": int(art_lv.compiled_stats["total_gates"]),
                "two_qubit_gates": int(art_lv.compiled_stats["two_qubit_gates"]),
                "physical_pulses": int(art_lv.schedule_bundle["physical_awg_pulses"]),
                "dd_sequences": int(art_lv.schedule_bundle["xy4_dd_sequences_inserted"]),
                "estimated_fidelity": round(float(art_lv.estimated_fidelity), 5),
            }
        )

    compiled_block = {
        **cur_metrics,
        "active_physical_qubits": len(active_phys),
        "total_duration_ns": round(float(sched["total_duration_ns"]), 2),
        "physical_awg_pulses": int(sched["physical_awg_pulses"]),
        "virtual_z_zero_time_gates": int(sched["virtual_z_zero_time_gates"]),
        "xy4_dd_sequences_inserted": int(sched["xy4_dd_sequences_inserted"]),
    }

    gate_red = round(100.0 * (1.0 - cur_metrics["total_gates"] / max(1, orig_metrics["total_gates"])), 2)
    t_red = (
        round(100.0 * (1.0 - cur_metrics["t_count"] / max(1, orig_metrics["t_count"])), 2)
        if orig_metrics["t_count"] > 0
        else 0.0
    )

    return {
        "backend_id": backend.backend_id,
        "opt_level": int(opt_level),
        "elapsed_ms": round((time.perf_counter() - t_total0) * 1000.0, 2),
        "original": orig_metrics,
        "compiled": compiled_block,
        "deltas": {
            "total_gates_delta": cur_metrics["total_gates"] - orig_metrics["total_gates"],
            "two_qubit_gates_delta": cur_metrics["two_qubit_gates"] - orig_metrics["two_qubit_gates"],
            "t_count_delta": cur_metrics["t_count"] - orig_metrics["t_count"],
            "dag_depth_delta": cur_metrics["dag_depth"] - orig_metrics["dag_depth"],
            "gate_reduction_pct": gate_red,
            "t_reduction_pct": t_red,
        },
        "routing": {
            "initial_layout": [int(x) for x in route_res.initial_layout],
            "final_layout": [int(x) for x in route_res.final_layout],
            "logical_to_physical_initial": {str(i): int(p) for i, p in enumerate(route_res.initial_layout)},
            "logical_to_physical_final": {str(i): int(p) for i, p in enumerate(route_res.final_layout)},
            "inserted_swaps": int(route_res.inserted_swaps),
            "estimated_fidelity": round(estimate_fidelity(native_qc, backend, route_res.final_layout), 5),
            "used_physical_edges": [[u, v] for u, v in sorted(used_edges_set)],
        },
        "passes": passes,
        "compiled_qasm": compiled_qasm,
        "gate_timeline": _build_gate_timeline(sched["scheduled_instructions"]),  # type: ignore[arg-type]
        "level_comparison": level_comparison,
        "statevector_preview": _compute_statevector_preview(orig_qc),
    }


def build_backend_topology(backend: VirtualQPU) -> Dict[str, Any]:
    """Coupling map and parameters of a simulated device, with every value graded for colouring."""
    nodes: List[Dict[str, Any]] = []
    t1_vals: List[float] = []
    t2_vals: List[float] = []
    ro_vals: List[float] = []

    for q in backend.qubits:
        t1_us = round(float(q.t1_us), 2)
        t2_us = round(float(q.t2_us), 2)
        err_1q = round(float(q.error_1q), 6)
        ro_err = round(float(q.readout_error_avg), 5)
        ro_fid = round(1.0 - ro_err, 5)

        if ro_err >= 0.025 or err_1q >= 0.0012 or t2_us < 55.0:
            q_status = "degraded"
        elif ro_err >= 0.015 or err_1q >= 0.0007 or t2_us < 90.0:
            q_status = "warning"
        else:
            q_status = "nominal"

        t1_vals.append(t1_us)
        t2_vals.append(t2_us)
        ro_vals.append(ro_err)

        nodes.append(
            {
                "qubit_id": int(q.qubit_id),
                "label": f"Q{q.qubit_id}",
                "x_pos": round(float(q.x_pos), 4),
                "y_pos": round(float(q.y_pos), 4),
                "freq_ghz": round(float(q.freq_ghz), 4),
                "anharmonicity_mhz": round(float(q.anharmonicity_mhz), 2),
                "t1_us": t1_us,
                "t2_us": t2_us,
                "error_1q": err_1q,
                "gate_1q_ns": round(float(q.gate_1q_ns), 2),
                "readout_error": ro_err,
                "readout_fidelity": ro_fid,
                "readout_e01": round(float(q.readout_e01), 5),
                "readout_e10": round(float(q.readout_e10), 5),
                "pi_pulse_amp": round(float(q.pi_pulse_amp), 5),
                "degree": len(backend.adj.get(q.qubit_id, [])),
                "status": q_status,
            }
        )

    edges: List[Dict[str, Any]] = []
    e2_vals: List[float] = []
    for c in backend.couplers:
        err2 = round(float(c.error_2q), 5)
        e2_vals.append(err2)
        if err2 >= 0.02:
            e_status = "degraded"
        elif err2 >= 0.01:
            e_status = "warning"
        else:
            e_status = "nominal"
        edges.append(
            {
                "edge_id": f"e_{c.u}_{c.v}",
                "source": int(c.u),
                "target": int(c.v),
                "error_2q": err2,
                "cx_fidelity": round(float(c.cx_fidelity), 5),
                "gate_2q_ns": round(float(c.gate_2q_ns), 2),
                "status": e_status,
            }
        )

    base_summary = backend.average_metrics()
    summary = {
        **base_summary,
        "median_t1_us": round(float(statistics.median(t1_vals)), 2) if t1_vals else 0.0,
        "median_t2_us": round(float(statistics.median(t2_vals)), 2) if t2_vals else 0.0,
        "median_2q_error": round(float(statistics.median(e2_vals)), 5) if e2_vals else 0.0,
        "median_readout_error": round(float(statistics.median(ro_vals)), 5) if ro_vals else 0.0,
    }
    return {
        "backend_id": backend.backend_id,
        "simulated": True,
        "title": backend.title,
        "modality": backend.modality,
        "num_qubits": int(backend.num_qubits),
        "native_gates": list(backend.native_gates),
        "description": backend.description,
        "summary": summary,
        "nodes": nodes,
        "edges": edges,
    }


def build_fleet_topology_payload() -> Dict[str, Any]:
    """The coupling maps of all simulated devices."""
    return {
        "default_backend_id": DEFAULT_BACKEND,
        "backends": [build_backend_topology(b) for b in BACKEND_FLEET.values()],
    }
