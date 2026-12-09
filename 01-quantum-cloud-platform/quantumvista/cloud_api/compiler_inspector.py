"""
QuantumVista Cloud Enterprise v7.0 — Interactive Transpiler Inspector & QPU Topology Telemetry
==============================================================================================

Provides:
  1. Unified OpenQASM 2.0 / 3.0 parsing & validation (`parse_qasm_circuit`).
  2. Instrumented multi-pass transpilation pipeline (`inspect_compilation_pipeline`) returning
     exact before/after counts, T-count, per-pass deltas (optional ZX-Calculus + 7-Pass SABRE O0-O3
     + Euler SU(2) fusion + nanosecond scheduling / XY4-DD / Virtual-Z), physical qubit mapping,
     normalized gate timeline, O0-O3 matrix, and statevector preview.
  3. Live QPU coupling-map topology & per-qubit/per-coupler calibration telemetry builders
     (`build_backend_topology_calibration`, `build_fleet_topology_payload`).
"""

from __future__ import annotations

import math
import statistics
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from ..compiler import _decompose_multi_qubit_ops, from_qasm2, optimize_circuit, to_qasm2
from ..dag_compiler.dag import CircuitDAG
from ..dag_compiler.euler import fuse_and_lower_1q_runs
from ..dag_compiler.pass_manager import QuantumPassManager
from ..dag_compiler.sabre import sabre_route, select_noise_aware_layout
from ..dag_compiler.scheduling import schedule_and_lower_to_pulses
from ..dag_compiler.zx_calculus_opt import zx_rewrite_circuit
from ..hardware.backends import BACKEND_FLEET, VirtualQPU, get_backend
from ..interop.openqasm3 import parse_openqasm3
from ..statevector import QuantumCircuit, StatevectorSimulator


def parse_qasm_circuit(qasm_source: str) -> QuantumCircuit:
    """Parse OpenQASM 2.0 or OpenQASM 3.0 source into a QuantumCircuit with strict validation."""
    src = (qasm_source or "").strip()
    if not src:
        raise ValueError("QASM source must not be empty.")
    if "\u2192" in src:
        raise ValueError("OpenQASM source must use strict ASCII '->' instead of Unicode arrow '\\u2192'.")

    upper = src.upper()
    if upper.startswith("OPENQASM 3") or ("QUBIT[" in upper and "QREG " not in upper):
        try:
            dyn = parse_openqasm3(src)
            qc = dyn.to_static_circuit()
        except Exception as exc:
            raise ValueError(f"Invalid OpenQASM 3.0 source: {exc}") from exc
    else:
        try:
            qc = from_qasm2(src)
        except Exception as exc_v2:
            if "QUBIT[" in upper or "IF (" in upper or "FOR " in upper:
                try:
                    dyn = parse_openqasm3(src)
                    qc = dyn.to_static_circuit()
                except Exception as exc_v3:
                    raise ValueError(f"Invalid OpenQASM source: {exc_v3}") from exc_v3
            else:
                raise ValueError(f"Invalid OpenQASM 2.0 source: {exc_v2}") from exc_v2

    if qc.num_qubits <= 0:
        raise ValueError("Parsed quantum circuit must declare at least 1 qubit.")
    if qc.num_qubits > 24:
        raise ValueError(f"Circuit width {qc.num_qubits} exceeds cloud inspector limit (24 qubits).")
    return qc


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


def _lower_to_zx_gateset(qc: QuantumCircuit) -> QuantumCircuit:
    """Lower arbitrary gates (`ccx`, `cy`, `cp`, `swap`, `y`, `sx`, `p`, `u3`) into ZX-native basis."""
    decomp = _decompose_multi_qubit_ops(qc)
    out = QuantumCircuit(decomp.num_qubits, name=f"{decomp.name}_zx_in")
    for op in decomp.ops:
        nm = (op.label or op.name).lower()
        if nm in ("id", "i"):
            continue
        if nm == "swap":
            a, b = op.targets[0], op.targets[1]
            out.cx(a, b).cx(b, a).cx(a, b)
        elif nm == "y" and not op.controls:
            q = op.targets[0]
            out.rz(math.pi, q).rx(math.pi, q)
        elif nm == "sx" and not op.controls:
            out.rx(0.5 * math.pi, op.targets[0])
        elif nm in ("p", "u1") and not op.controls:
            out.rz(float(op.params[0]), op.targets[0])
        elif nm in ("u3", "u") and not op.controls:
            th, ph, lam = float(op.params[0]), float(op.params[1]), float(op.params[2])
            q = op.targets[0]
            out.rz(lam, q).ry(th, q).rz(ph, q)
        elif nm in ("h", "x", "z", "s", "sdg", "t", "tdg"):
            getattr(out, nm)(op.targets[0])
        elif nm in ("rx", "ry", "rz"):
            getattr(out, nm)(float(op.params[0]), op.targets[0])
        elif nm in ("cx", "cnot"):
            out.cx(op.controls[0], op.targets[0])
        elif nm == "cz":
            out.cz(op.controls[0], op.targets[0])
        else:
            out.ops.append(op)
    return out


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
    """Convert nanosecond scheduled instructions into normalized layer + time entries for IDE rendering."""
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
    backend_id: str = "wukong_12q_grid",
    opt_level: int = 3,
    enable_zx: bool = False,
) -> Dict[str, Any]:
    """Execute and instrument the full transpiler pipeline for interactive before/after inspection."""
    t_total0 = time.perf_counter()
    orig_qc = parse_qasm_circuit(qasm)
    backend = get_backend(backend_id)
    if orig_qc.num_qubits > backend.num_qubits:
        raise ValueError(
            f"Circuit requires {orig_qc.num_qubits} qubits, exceeding backend '{backend_id}' capacity ({backend.num_qubits}Q)."
        )

    orig_metrics = _circuit_metrics(orig_qc)
    passes: List[Dict[str, Any]] = []
    work = orig_qc.copy()
    cur_metrics = dict(orig_metrics)

    # Pass 0: Optional ZX-Calculus Graphical Rewrite
    zx_summary: Optional[Dict[str, Any]] = None
    if enable_zx:
        t0 = time.perf_counter()
        zx_input = _lower_to_zx_gateset(work)
        work, zx_rep = zx_rewrite_circuit(zx_input, verify_exact=(zx_input.num_qubits <= 8))
        zx_ms = (time.perf_counter() - t0) * 1000.0
        next_metrics = _circuit_metrics(work)
        passes.append(
            _make_pass_entry(
                pass_id="zx_calculus",
                name="ZX-Calculus Graphical Rewrite",
                enabled=True,
                before=cur_metrics,
                after=next_metrics,
                elapsed_ms=zx_ms,
                notes=(
                    f"Spiders {zx_rep['zx_spiders_before']}->{zx_rep['zx_spiders_after']}, "
                    f"exact_verified={zx_rep['verified_exact']}"
                ),
            )
        )
        zx_summary = {
            "applied": True,
            "spiders_before": zx_rep["zx_spiders_before"],
            "spiders_after": zx_rep["zx_spiders_after"],
            "t_count_before": int(cur_metrics["t_count"]),
            "t_count_after": int(next_metrics["t_count"]),
            "two_qubit_before": int(cur_metrics["two_qubit_gates"]),
            "two_qubit_after": int(next_metrics["two_qubit_gates"]),
            "rule_applications": zx_rep["rule_applications"],
            "verified_exact": bool(zx_rep["verified_exact"]),
            "verified_exact_unitary_fidelity": float(zx_rep["verified_exact_unitary_fidelity"]),
            "total_gate_reduction_pct": float(zx_rep["total_gate_reduction_pct"]),
            "t_count_reduction_pct": float(zx_rep["t_count_reduction_pct"]),
        }
        cur_metrics = next_metrics
    else:
        passes.append(
            _make_pass_entry(
                pass_id="zx_calculus",
                name="ZX-Calculus Graphical Rewrite",
                enabled=False,
                before=cur_metrics,
                after=cur_metrics,
                elapsed_ms=0.0,
                notes="Disabled (toggle enable_zx=true to run spider-fusion & phase-gadget rewriting)",
            )
        )

    # Pass 1: Pre-routing Peephole Cancellation & Rotation Fusion
    t0 = time.perf_counter()
    if opt_level >= 1:
        work = optimize_circuit(work)
    next_metrics = _circuit_metrics(work)
    passes.append(
        _make_pass_entry(
            pass_id="peephole_cancel",
            name="Peephole Inverse & Rotation Fusion",
            enabled=opt_level >= 1,
            before=cur_metrics,
            after=next_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes="Adjacent self-inverse elimination and same-axis rotation angle merging" if opt_level >= 1 else "Skipped at O0",
        )
    )
    cur_metrics = next_metrics

    # Pass 2: Initial Logical-to-Physical Layout Selection
    t0 = time.perf_counter()
    if opt_level >= 2:
        init_layout = select_noise_aware_layout(work, backend)
        layout_note = f"Noise-aware subgraph layout selected: {init_layout}"
    else:
        init_layout = list(range(work.num_qubits))
        layout_note = f"Trivial linear layout: {init_layout}"
    passes.append(
        _make_pass_entry(
            pass_id="layout_selection",
            name="Noise-Aware Subgraph Layout",
            enabled=opt_level >= 2,
            before=cur_metrics,
            after=cur_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes=layout_note,
        )
    )

    # Pass 3: SABRE Lookahead Topology Routing
    t0 = time.perf_counter()
    if opt_level == 0:
        route_res = sabre_route(work, backend, initial_layout=init_layout, lookahead_size=0, lookahead_weight=0.0)
        sabre_note = f"Basic shortest-path routing (SWAPs={route_res.inserted_swaps})"
    elif opt_level in (1, 2):
        route_res = sabre_route(work, backend, initial_layout=init_layout, lookahead_size=12, lookahead_weight=0.5)
        sabre_note = f"Single-pass SABRE lookahead=12 (SWAPs={route_res.inserted_swaps})"
    else:
        candidates = [
            sabre_route(work, backend, initial_layout=init_layout, lookahead_size=sz, lookahead_weight=w)
            for sz, w in ((8, 0.35), (16, 0.50), (24, 0.65))
        ]
        route_res = max(candidates, key=lambda r: (r.estimated_fidelity, -r.inserted_swaps))
        sabre_note = f"Multi-heuristic O3 SABRE best-of-3 (SWAPs={route_res.inserted_swaps}, F={route_res.estimated_fidelity:.4f})"
    routed_qc = route_res.routed_circuit
    next_metrics = _circuit_metrics(routed_qc)
    passes.append(
        _make_pass_entry(
            pass_id="sabre_routing",
            name="SABRE Topology SWAP Routing",
            enabled=True,
            before=cur_metrics,
            after=next_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes=sabre_note,
        )
    )
    cur_metrics = next_metrics

    # Pass 4: Post-Route Cancellation
    t0 = time.perf_counter()
    if opt_level >= 1:
        routed_qc = optimize_circuit(routed_qc)
    next_metrics = _circuit_metrics(routed_qc)
    passes.append(
        _make_pass_entry(
            pass_id="post_route_cancel",
            name="Post-Route Gate Cancellation",
            enabled=opt_level >= 1,
            before=cur_metrics,
            after=next_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes="Post-SWAP CNOT and redundant 1Q cleanup" if opt_level >= 1 else "Skipped at O0",
        )
    )
    cur_metrics = next_metrics

    # Pass 5: SU(2) Euler ZYZ 1Q Fusion -> Native {rz, sx, x, cx}
    t0 = time.perf_counter()
    native_qc = fuse_and_lower_1q_runs(routed_qc)
    next_metrics = _circuit_metrics(native_qc)
    passes.append(
        _make_pass_entry(
            pass_id="euler_fusion_native",
            name="SU(2) Euler Fusion & Native Lowering",
            enabled=True,
            before=cur_metrics,
            after=next_metrics,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            notes=f"Lowered to hardware basis {list(backend.native_gates)}",
        )
    )
    cur_metrics = next_metrics

    # Pass 6 & 7: Nanosecond Hardware Scheduling, XY4 Dynamical Decoupling & Virtual-Z Lowering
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
            name="Nanosecond Scheduling, XY4-DD & Virtual-Z",
            enabled=True,
            before=cur_metrics,
            after=cur_metrics,
            elapsed_ms=sched_ms,
            notes=(
                f"Duration={sched['total_duration_ns']} ns, VZ={sched['virtual_z_zero_time_gates']}, "
                f"AWG pulses={sched['physical_awg_pulses']}, XY4-DD={sched['xy4_dd_sequences_inserted']}"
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

    # O0-O3 Comparison Matrix on the same post-ZX (or original) logical circuit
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
        "enable_zx": bool(enable_zx),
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
            "estimated_fidelity": round(float(route_res.estimated_fidelity), 5),
            "used_physical_edges": [[u, v] for u, v in sorted(used_edges_set)],
        },
        "passes": passes,
        "zx_summary": zx_summary,
        "compiled_qasm": compiled_qasm,
        "compiled_qasm2": compiled_qasm,
        "gate_timeline": _build_gate_timeline(sched["scheduled_instructions"]),  # type: ignore[arg-type]
        "level_comparison": level_comparison,
        "statevector_preview": _compute_statevector_preview(orig_qc),
    }


def _display_name_for_backend(backend: VirtualQPU) -> str:
    if backend.backend_id == "wukong_12q_grid":
        return "Wukong-12Q"
    if backend.backend_id == "heron_12q_heavyhex":
        return "Heron-12Q"
    if backend.backend_id == "aria_10q_iontrap":
        return "Aria-10Q"
    return backend.title


def build_backend_topology_calibration(
    backend: VirtualQPU,
    job_stats: Optional[Dict[str, int]] = None,
    recent_calibrations: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build enriched 2D coupling-map topology & live per-qubit/per-edge calibration telemetry."""
    cal_by_qubit: Dict[int, Dict[str, Any]] = {}
    for rec in recent_calibrations or []:
        qid = int(rec["qubit_id"])
        if qid not in cal_by_qubit:
            cal_by_qubit[qid] = rec

    nodes: List[Dict[str, Any]] = []
    t1_vals: List[float] = []
    t2_vals: List[float] = []
    ro_vals: List[float] = []

    for q in backend.qubits:
        live = cal_by_qubit.get(q.qubit_id)
        t1_us = round(float(live["fitted_t1_us"]), 2) if live else round(float(q.t1_us), 2)
        t2_us = round(float(live["fitted_t2_us"]), 2) if live else round(float(q.t2_us), 2)
        err_1q = round(max(1e-5, 1.0 - float(live["rb_fidelity"])), 6) if live else round(float(q.error_1q), 6)
        pi_amp = round(float(live["calibrated_pi_amp"]), 5) if live else round(float(q.pi_pulse_amp), 5)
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
                "x": round(float(q.x_pos), 4),
                "y": round(float(q.y_pos), 4),
                "x_pos": round(float(q.x_pos), 4),
                "y_pos": round(float(q.y_pos), 4),
                "freq_ghz": round(float(q.freq_ghz), 4),
                "anharmonicity_mhz": round(float(q.anharmonicity_mhz), 2),
                "t1_us": t1_us,
                "t2_us": t2_us,
                "gate_1q_error": err_1q,
                "error_1q": err_1q,
                "gate_1q_ns": round(float(q.gate_1q_ns), 2),
                "readout_error": ro_err,
                "readout_fidelity": ro_fid,
                "readout_e01": round(float(q.readout_e01), 5),
                "readout_e10": round(float(q.readout_e10), 5),
                "pi_pulse_amp": pi_amp,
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
                "u": int(c.u),
                "v": int(c.v),
                "directed": False,
                "gate_2q_error": err2,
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
    js = job_stats or {"queue_depth": 0, "pending_jobs": 0, "completed_jobs": 0}
    cal_ts = (
        recent_calibrations[0]["calibrated_at"]
        if recent_calibrations
        else datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    return {
        "backend_id": backend.backend_id,
        "title": backend.title,
        "display_name": _display_name_for_backend(backend),
        "modality": backend.modality,
        "status": "ONLINE",
        "queue_depth": int(js.get("queue_depth", 0)),
        "pending_jobs": int(js.get("pending_jobs", 0)),
        "completed_jobs": int(js.get("completed_jobs", 0)),
        "num_qubits": int(backend.num_qubits),
        "native_gates": list(backend.native_gates),
        "description": backend.description,
        "calibration_timestamp": cal_ts,
        "summary": summary,
        "nodes": nodes,
        "edges": edges,
        "recent_calibrations": [
            {
                "record_id": int(r["record_id"]),
                "qubit_id": int(r["qubit_id"]),
                "calibrated_pi_amp": float(r["calibrated_pi_amp"]),
                "fitted_t1_us": float(r["fitted_t1_us"]),
                "fitted_t2_us": float(r["fitted_t2_us"]),
                "rb_fidelity": float(r["rb_fidelity"]),
                "calibrated_at": str(r["calibrated_at"]),
            }
            for r in (recent_calibrations or [])[:12]
        ],
    }


def build_fleet_topology_payload(
    all_job_stats: Dict[str, Dict[str, int]],
    calibrations_fetcher: Any,
) -> Dict[str, Any]:
    """Build topology & calibration array for every backend in BACKEND_FLEET."""
    items = []
    for bid, vqpu in BACKEND_FLEET.items():
        recs = calibrations_fetcher(backend_id=bid, limit=12)
        items.append(build_backend_topology_calibration(vqpu, job_stats=all_job_stats.get(bid), recent_calibrations=recs))
    return {
        "default_backend_id": "wukong_12q_grid",
        "backends": items,
    }
