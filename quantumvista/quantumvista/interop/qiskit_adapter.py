"""
QuantumVista Cloud v4.0 — Multi-SDK Ecosystem Interoperability Adapter
======================================================================

Bidirectional zero-dependency JSON IR & OpenQASM 2.0/3.0 interop across major quantum SDKs:
- OpenQASM 2.0 & OpenQASM 3.0
- Qiskit-Compatible JSON IR (+ native qiskit.QuantumCircuit when installed)
- PennyLane Tape JSON IR (`circuit_to_pennylane_json` / `circuit_from_pennylane_json`)
- Cirq Moment/Circuit JSON IR (`circuit_to_cirq_json` / `circuit_from_cirq_json`)
"""

from __future__ import annotations

import importlib.util
from typing import Any, Dict, List

from ..compiler import from_qasm2, to_qasm2
from ..statevector import GateOp, QuantumCircuit
from .openqasm3 import _qasm3_gate_name, parse_openqasm3, to_openqasm3


def is_qiskit_installed() -> bool:
    return importlib.util.find_spec("qiskit") is not None


def _normalized_op(op: GateOp) -> Dict[str, Any]:
    return {
        "name": _qasm3_gate_name(op),
        "qubits": list(op.controls) + list(op.targets),
        "params": [round(float(p), 8) for p in op.params],
    }


def _op_from_generic(name: str, qubits: List[int], params: List[float]) -> GateOp | None:
    nm = name.lower().strip()
    pt = tuple(float(p) for p in params)
    if nm in ("cx", "cnot"):
        return GateOp(name="x", controls=(qubits[0],), targets=(qubits[1],))
    if nm == "cz":
        return GateOp(name="z", controls=(qubits[0],), targets=(qubits[1],))
    if nm == "cy":
        return GateOp(name="y", controls=(qubits[0],), targets=(qubits[1],))
    if nm == "ccx" or nm == "toffoli":
        return GateOp(name="x", controls=(qubits[0], qubits[1]), targets=(qubits[2],))
    if nm == "swap":
        return GateOp(name="swap", targets=(qubits[0], qubits[1]))
    if nm in ("barrier", "measure"):
        return None
    return GateOp(name=nm, targets=(qubits[0],), params=pt)


# ==============================================================================
# Qiskit JSON IR & Native Bridge
# ==============================================================================


def circuit_to_qiskit_json(circuit: QuantumCircuit) -> Dict[str, Any]:
    """Export QuantumCircuit to Qiskit-compatible JSON intermediate representation."""
    instructions = [_normalized_op(op) for op in circuit.ops]
    return {
        "schema": "quantumvista.qiskit-ir.v2",
        "name": circuit.name,
        "num_qubits": circuit.num_qubits,
        "num_clbits": circuit.num_qubits,
        "instructions": instructions,
        "openqasm2": to_qasm2(circuit),
        "openqasm3": to_openqasm3(circuit),
    }


def circuit_from_qiskit_json(data: Dict[str, Any]) -> QuantumCircuit:
    """Import QuantumCircuit from Qiskit-compatible JSON IR."""
    if "openqasm2" in data and not data.get("instructions"):
        return from_qasm2(str(data["openqasm2"]))

    n = int(data["num_qubits"])
    qc = QuantumCircuit(n, name=str(data.get("name", "imported_qiskit")))
    for inst in data.get("instructions", []):
        op = _op_from_generic(
            str(inst["name"]),
            [int(q) for q in inst.get("qubits", [])],
            [float(p) for p in inst.get("params", [])],
        )
        if op is not None:
            qc.ops.append(op)
    return qc


# ==============================================================================
# PennyLane Tape JSON IR
# ==============================================================================

_PL_NAME_MAP = {
    "h": "Hadamard",
    "x": "PauliX",
    "y": "PauliY",
    "z": "PauliZ",
    "s": "S",
    "t": "T",
    "rx": "RX",
    "ry": "RY",
    "rz": "RZ",
    "cx": "CNOT",
    "cz": "CZ",
    "swap": "SWAP",
    "ccx": "Toffoli",
}
_PL_REV_MAP = {v.lower(): k for k, v in _PL_NAME_MAP.items()}


def circuit_to_pennylane_json(circuit: QuantumCircuit) -> Dict[str, Any]:
    """Export QuantumCircuit to PennyLane QuantumTape JSON IR."""
    ops_tape: List[Dict[str, Any]] = []
    for op in circuit.ops:
        norm = _normalized_op(op)
        pl_name = _PL_NAME_MAP.get(norm["name"], norm["name"].upper())
        ops_tape.append(
            {
                "operation": pl_name,
                "wires": norm["qubits"],
                "parameters": norm["params"],
            }
        )
    return {
        "schema": "quantumvista.pennylane-tape.v1",
        "name": circuit.name,
        "num_wires": circuit.num_qubits,
        "operations": ops_tape,
        "measurements": [{"type": "probs", "wires": list(range(circuit.num_qubits))}],
    }


def circuit_from_pennylane_json(data: Dict[str, Any]) -> QuantumCircuit:
    """Import QuantumCircuit from PennyLane QuantumTape JSON IR."""
    n = int(data.get("num_wires", data.get("num_qubits", 1)))
    qc = QuantumCircuit(n, name=str(data.get("name", "imported_pennylane")))
    for item in data.get("operations", []):
        raw_name = str(item["operation"]).lower()
        canonical = _PL_REV_MAP.get(raw_name, raw_name)
        op = _op_from_generic(
            canonical,
            [int(w) for w in item.get("wires", [])],
            [float(p) for p in item.get("parameters", [])],
        )
        if op is not None:
            qc.ops.append(op)
    return qc


# ==============================================================================
# Cirq Circuit / Moment JSON IR
# ==============================================================================

_CIRQ_NAME_MAP = {
    "h": "H",
    "x": "X",
    "y": "Y",
    "z": "Z",
    "s": "S",
    "t": "T",
    "rx": "rx",
    "ry": "ry",
    "rz": "rz",
    "cx": "CNOT",
    "cz": "CZ",
    "swap": "SWAP",
    "ccx": "TOFFOLI",
}
_CIRQ_REV_MAP = {v.lower(): k for k, v in _CIRQ_NAME_MAP.items()}


def circuit_to_cirq_json(circuit: QuantumCircuit) -> Dict[str, Any]:
    """Export QuantumCircuit to Cirq-style Moment JSON IR (ASAP greedy moment packing)."""
    moments: List[List[Dict[str, Any]]] = []
    used_in_moment: List[set[int]] = []

    for op in circuit.ops:
        norm = _normalized_op(op)
        qset = set(norm["qubits"])
        gate_label = _CIRQ_NAME_MAP.get(norm["name"], norm["name"].upper())
        cirq_op = {
            "gate": gate_label,
            "qubits": [f"LineQubit({q})" for q in norm["qubits"]],
            "qubit_indices": norm["qubits"],
            "params": norm["params"],
        }
        # Place into earliest compatible moment after last conflict (respecting causal order)
        placed = False
        if moments and qset.isdisjoint(used_in_moment[-1]):
            moments[-1].append(cirq_op)
            used_in_moment[-1].update(qset)
            placed = True
        if not placed:
            moments.append([cirq_op])
            used_in_moment.append(set(qset))

    return {
        "schema": "quantumvista.cirq-circuit.v1",
        "name": circuit.name,
        "num_qubits": circuit.num_qubits,
        "depth_moments": len(moments),
        "moments": [{"operations": m} for m in moments],
    }


def circuit_from_cirq_json(data: Dict[str, Any]) -> QuantumCircuit:
    """Import QuantumCircuit from Cirq Moment JSON IR."""
    n = int(data["num_qubits"])
    qc = QuantumCircuit(n, name=str(data.get("name", "imported_cirq")))
    for moment in data.get("moments", []):
        for item in moment.get("operations", []):
            raw_gate = str(item["gate"]).lower()
            canonical = _CIRQ_REV_MAP.get(raw_gate, raw_gate)
            q_indices = item.get("qubit_indices")
            if q_indices is None:
                q_indices = [int(str(s).split("(")[1].split(")")[0]) for s in item.get("qubits", [])]
            op = _op_from_generic(canonical, [int(q) for q in q_indices], [float(p) for p in item.get("params", [])])
            if op is not None:
                qc.ops.append(op)
    return qc


def to_qiskit_circuit(circuit: QuantumCircuit) -> Any:
    if not is_qiskit_installed():
        raise ImportError("qiskit is not installed; use circuit_to_qiskit_json or OpenQASM 2.0/3.0.")
    from qiskit import QuantumCircuit as QiskitQC  # type: ignore[import-not-found]

    return QiskitQC.from_qasm_str(to_qasm2(circuit, include_measurements=False))


def from_qiskit_circuit(qiskit_qc: Any) -> QuantumCircuit:
    if hasattr(qiskit_qc, "qasm"):
        return from_qasm2(qiskit_qc.qasm())
    from qiskit import qasm2  # type: ignore[import-not-found]

    return from_qasm2(qasm2.dumps(qiskit_qc))


def convert_quantum_ir(source_format: str, target_format: str, content: Any) -> Dict[str, Any]:
    """Unified multi-SDK IR converter: openqasm2 <-> openqasm3 <-> qiskit_json <-> pennylane_json <-> cirq_json."""
    src = source_format.lower().strip()
    dst = target_format.lower().strip()

    if src == "openqasm2":
        qc = from_qasm2(str(content))
    elif src == "openqasm3":
        qc = parse_openqasm3(str(content)).to_static_circuit()
    elif src == "qiskit_json":
        qc = circuit_from_qiskit_json(dict(content))
    elif src == "pennylane_json":
        qc = circuit_from_pennylane_json(dict(content))
    elif src == "cirq_json":
        qc = circuit_from_cirq_json(dict(content))
    else:
        raise ValueError(f"Unsupported source format: {source_format}")

    if dst == "openqasm2":
        out: Any = to_qasm2(qc)
    elif dst == "openqasm3":
        out = to_openqasm3(qc)
    elif dst == "qiskit_json":
        out = circuit_to_qiskit_json(qc)
    elif dst == "pennylane_json":
        out = circuit_to_pennylane_json(qc)
    elif dst == "cirq_json":
        out = circuit_to_cirq_json(qc)
    else:
        raise ValueError(f"Unsupported target format: {target_format}")

    return {
        "source_format": src,
        "target_format": dst,
        "num_qubits": qc.num_qubits,
        "gate_count": len(qc.ops),
        "qiskit_native_available": is_qiskit_installed(),
        "output": out,
    }
