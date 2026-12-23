"""Compiler: every pass must leave the action of the circuit unchanged, and the result must fit the device."""

import math
import random

import numpy as np
import pytest

from quantumvista import (
    BACKEND_FLEET, CircuitDAG, GateOp, QuantumCircuit, QuantumPassManager, decompose_to_cx, from_qasm2,
    fuse_and_lower_1q_runs, get_backend, optimize_circuit, to_qasm2,
)
from quantumvista.cloud_api import build_fleet_topology_payload, inspect_compilation_pipeline
from quantumvista.simulators.cpp_engine import run_statevector_cpp

from numpy_reference import run_circuit

ONE = ("h", "x", "y", "z", "s", "sdg", "t", "tdg", "sx", "sxdg", "rx", "ry", "rz", "p", "u2", "u3")
TWO = ("cx", "cy", "cz", "ch", "cp", "crx", "cry", "crz", "cu3", "swap", "iswap", "rzz", "rxx", "ryy")
PARAMS = {"rx": 1, "ry": 1, "rz": 1, "p": 1, "cp": 1, "crx": 1, "cry": 1, "crz": 1, "rzz": 1, "rxx": 1, "ryy": 1,
          "u2": 2, "u3": 3, "cu3": 3}


def random_circuit(n: int, gates: int, seed: int) -> QuantumCircuit:
    rng = random.Random(seed)
    qc = QuantumCircuit(n)
    for q in range(n):  # a start state in which every amplitude matters
        qc.u3(rng.uniform(0.5, 2.5), rng.uniform(-3, 3), rng.uniform(-3, 3), q)
    for _ in range(gates):
        pool = ONE + (TWO * 2 if n > 1 else ()) + (("ccx", "cswap") if n > 2 else ())
        name = rng.choice(pool)
        width = 1 if name in ONE else 3 if name in ("ccx", "cswap") else 2
        angles = [rng.choice((rng.uniform(-7, 7), math.pi / 2, math.pi, -math.pi / 4)) for _ in range(PARAMS.get(name, 0))]
        getattr(qc, name)(*angles, *rng.sample(range(n), width))
    return qc


def overlap(a: np.ndarray, b: np.ndarray) -> float:
    return abs(np.vdot(a, b))


def test_every_gate_is_rewritten_with_cx_correctly():
    for name in TWO + ("ccx", "cswap"):
        width = 3 if name in ("ccx", "cswap") else 2
        for seed in range(4):
            rng = random.Random(seed)
            qc = QuantumCircuit(3)
            for q in range(3):
                qc.u3(rng.uniform(0.3, 2.8), rng.uniform(-3, 3), rng.uniform(-3, 3), q)
            qc.cx(0, 1).cx(1, 2)
            getattr(qc, name)(*(rng.uniform(-6, 6) for _ in range(PARAMS.get(name, 0))), *rng.sample(range(3), width))
            low = decompose_to_cx(qc)
            assert all(len(op.controls) + len(op.targets) == 1 or (op.name == "x" and len(op.controls) == 1) for op in low.ops)
            assert overlap(run_circuit(qc), run_circuit(low)) == pytest.approx(1.0, abs=1e-13), name


def test_a_gate_without_a_rule_is_refused():
    qc = QuantumCircuit(3)
    qc.ops.append(GateOp("rx", (2,), (0, 1), (0.3,)))
    with pytest.raises(ValueError):
        decompose_to_cx(qc)


@pytest.mark.parametrize("seed", range(12))
def test_cancellation_and_fusion_keep_the_state(seed):
    qc = random_circuit(4, 60, seed)
    psi = run_circuit(qc)
    assert np.max(np.abs(run_circuit(optimize_circuit(qc)) - psi)) < 1e-12  # exactly, not only up to a phase
    fused = fuse_and_lower_1q_runs(decompose_to_cx(qc))
    assert {op.label or op.name for op in fused.ops} <= {"rz", "sx", "x", "cx"}
    assert overlap(run_circuit(fused), psi) == pytest.approx(1.0, abs=1e-12)


def test_cancellation_looks_along_the_qubits():
    qc = QuantumCircuit(3).h(0).x(1).h(0).rz(0.3, 1).t(2).rz(0.4, 1).tdg(2).cx(0, 1).s(2).cx(0, 1).cx(0, 1).cx(1, 0)
    ops = [(op.label or op.name, *op.controls, *op.targets) for op in optimize_circuit(qc).ops]
    assert ops == [("x", 1), ("rz", 1), ("s", 2), ("cx", 0, 1), ("cx", 1, 0)]
    assert optimize_circuit(QuantumCircuit(1).rx(1.0, 0).rx(-1.0, 0).p(math.pi, 0).p(math.pi, 0)).ops == []


def test_one_qubit_runs_need_at_most_two_pulses():
    qc = QuantumCircuit(1).h(0).t(0).rx(1.234, 0).ry(-0.876, 0).s(0).u3(0.91, 1.42, -0.53, 0)
    assert sum(op.name in ("sx", "x") for op in fuse_and_lower_1q_runs(qc).ops) == 2
    assert sum(op.name in ("sx", "x") for op in fuse_and_lower_1q_runs(QuantumCircuit(1).h(0)).ops) == 1


@pytest.mark.parametrize("level", (0, 1, 2, 3))
@pytest.mark.parametrize("device", sorted(BACKEND_FLEET))
def test_compiled_circuits_fit_the_device_and_do_the_same(device, level):
    backend = get_backend(device)
    for seed in range(4):
        n = 3 + seed % 3
        qc = random_circuit(n, 40, 100 * level + seed)
        art = QuantumPassManager(backend, optimization_level=level).compile(qc)
        for op in art.compiled_circuit.ops:
            assert (op.label or op.name) in ("rz", "sx", "x", "cx")
            if op.controls:
                assert backend.is_adjacent(op.controls[0], op.targets[0])
        run = run_statevector_cpp(art.compiled_circuit)
        full = run["re"] + 1j * run["im"]
        # Read the logical qubits where the router left them; all other qubits must be back in |0>.
        index = [sum((k >> q & 1) << p for q, p in enumerate(art.final_layout)) for k in range(1 << n)]
        assert overlap(run_circuit(qc), full[index]) == pytest.approx(1.0, abs=1e-10)
        assert 0.0 < art.estimated_fidelity < 1.0


def test_layout_avoids_the_bad_corners_and_all_to_all_needs_no_swaps():
    qc = QuantumCircuit(4).h(0).ry(0.7, 1).cx(0, 3).cz(1, 3).cx(0, 2).rx(0.4, 2).ccx(0, 1, 3)
    grid = get_backend("grid-12")
    best = QuantumPassManager(grid, 3).compile(qc)
    assert not {0, 11} & set(best.initial_layout)
    assert best.estimated_fidelity > QuantumPassManager(grid, 0).compile(qc).estimated_fidelity
    assert QuantumPassManager(get_backend("all-to-all-10"), 3).compile(qc).inserted_swaps == 0


def test_echo_sequences_do_not_change_the_state():
    backend = get_backend("grid-12")
    qc = QuantumCircuit(4).h(0).cx(0, 1).cx(1, 2).cx(2, 3).cx(1, 2).cx(2, 3)
    art = QuantumPassManager(backend, 3).compile(qc)
    sched = art.schedule_bundle
    assert sched["xy4_dd_sequences_inserted"] > 0
    replay = QuantumCircuit(backend.num_qubits)
    for item in sched["scheduled_instructions"]:
        getattr(replay, item["gate"])(*item["params"], *item["qubits"])
    a, b = run_statevector_cpp(art.compiled_circuit), run_statevector_cpp(replay)
    assert overlap(a["re"] + 1j * a["im"], b["re"] + 1j * b["im"]) == pytest.approx(1.0, abs=1e-12)


def test_the_pulse_list_describes_the_same_operation():
    """Read each pulse as a rotation about its axis in the x-y plane; the frame changes come at the end."""
    backend = get_backend("grid-12")
    art = QuantumPassManager(backend, 3).compile(random_circuit(4, 20, 3))
    bundle = art.schedule_bundle
    replay = QuantumCircuit(backend.num_qubits)
    for pulse in bundle["awg_pulses"]:
        *control, q = pulse["target_qubits"]
        phase = pulse["iq_phase_rad"]
        replay.rz(-phase, q)
        if control:
            replay.cx(control[0], q)
        else:
            replay.rx(math.pi * pulse["amplitude"] / backend.qubits[q].pi_pulse_amp, q)
        replay.rz(phase, q)
    for item in bundle["scheduled_instructions"]:
        if item["is_virtual_z"]:
            replay.rz(*item["params"], *item["qubits"])
    a, b = run_statevector_cpp(art.compiled_circuit), run_statevector_cpp(replay)
    assert overlap(a["re"] + 1j * a["im"], b["re"] + 1j * b["im"]) == pytest.approx(1.0, abs=1e-6)


def test_depth_counts_parallel_layers():
    assert CircuitDAG.from_circuit(QuantumCircuit(4).h(0).h(1).h(2).h(3).cx(0, 1).cx(2, 3)).stats()["dag_depth"] == 2


def test_inspection_agrees_with_the_compiler():
    qasm = to_qasm2(random_circuit(4, 25, 7))
    for level in (0, 3):
        report = inspect_compilation_pipeline(qasm, "heavy-hex-12", level)
        art = QuantumPassManager(get_backend("heavy-hex-12"), level).compile(from_qasm2(qasm))
        assert report["compiled_qasm"] == art.compiled_qasm2
        assert report["compiled"]["total_gates"] == art.compiled_stats["total_gates"]
        assert report["routing"]["estimated_fidelity"] == pytest.approx(art.estimated_fidelity, abs=1e-5)
        for before, after in zip(report["passes"], report["passes"][1:]):
            assert before["gates_after"] == after["gates_before"]


def test_devices_are_marked_as_simulated():
    fleet = build_fleet_topology_payload()["backends"]
    assert [b["backend_id"] for b in fleet] == ["grid-12", "heavy-hex-12", "all-to-all-10"]
    assert all(b["simulated"] is True and "(simulated)" in b["title"] for b in fleet)


# ---- OpenQASM 2 -------------------------------------------------------------------------------------


def test_gate_definitions_registers_and_broadcast():
    qc = from_qasm2("""
        OPENQASM 2.0; include "qelib1.inc";
        gate mine(a, b) x, y { rz(a/2) x; cx x, y; u3(b, -a, sin(b)^2) y; barrier x, y; }
        gate twice(a) x, y { mine(a, -a) x, y; mine(a, 0.1) y, x; }
        qreg p[1]; qreg r[2]; creg c[3];
        h r; h p; twice(0.7) p[0], r[1]; cx p, r;
        measure r -> c;
    """)
    want = QuantumCircuit(3).h(1).h(2).h(0)
    for a, b, x, y in ((0.7, -0.7, 0, 2), (0.7, 0.1, 2, 0)):
        want.rz(a / 2, x).cx(x, y).u3(b, -a, math.sin(b) ** 2, y)
    want.cx(0, 1).cx(0, 2)
    assert np.max(np.abs(run_circuit(qc) - run_circuit(want))) < 1e-15


@pytest.mark.parametrize("program", [
    "",
    "h q[0];",
    "OPENQASM 3.0; qubit[2] q; h q[0];",
    "qreg q[2]; x q[2];",
    "qreg q[2]; cx q[0], q[0];",
    "qreg q[2]; cx q[0];",
    "qreg q[2]; rx q[0];",
    "qreg q[2]; rx(1,2) q[0];",
    "qreg q[2]; rx(1/0) q[0];",
    "qreg q[2]; rx(9^9^9^9) q[0];",
    "qreg q[2]; rx(__import__('os').getcwd()) q[0];",
    "qreg q[2]; warp q[0];",
    "qreg q[2]; reset q[0];",
    "qreg q[2]; creg c[2]; measure q[0] -> c[0]; x q[0];",
    "qreg q[2]; creg c[2]; if (c==1) x q[0];",
    "qreg q[2]; gate g a { g a; } g q[0];",
    "qreg q[2]; opaque g a; g q[0];",
    "qreg q[2049]; h q[0];",
    "qreg a[2]; qreg b[3]; cx a, b;",
])
def test_programs_that_cannot_run_are_refused(program):
    with pytest.raises(ValueError):
        from_qasm2(program)


def test_nested_definitions_cannot_blow_up():
    program = "qreg q[1]; gate g0 a { x a; x a; }"
    program += "".join(f" gate g{k} a {{ g{k-1} a; g{k-1} a; }}" for k in range(1, 40)) + " g39 q[0];"
    with pytest.raises(ValueError, match="more than"):
        from_qasm2(program)
