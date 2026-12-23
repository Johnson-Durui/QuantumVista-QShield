"""Exchange circuits with an installed Qiskit, by way of OpenQASM 2. Qiskit is optional."""

from __future__ import annotations

import importlib.util
from typing import Any

from ..compiler import from_qasm2, to_qasm2
from ..statevector import QuantumCircuit


def is_qiskit_installed() -> bool:
    return importlib.util.find_spec("qiskit") is not None


def to_qiskit_circuit(circuit: QuantumCircuit) -> Any:
    """The same circuit as a qiskit.QuantumCircuit."""
    if not is_qiskit_installed():
        raise ImportError("Qiskit is not installed; to_qasm2() gives a program it can read")
    from qiskit import QuantumCircuit as QiskitCircuit  # type: ignore[import-not-found]

    return QiskitCircuit.from_qasm_str(to_qasm2(circuit))


def from_qiskit_circuit(qiskit_circuit: Any) -> QuantumCircuit:
    """The same circuit as a QuantumVista circuit. Raises for gates OpenQASM 2 cannot express."""
    from qiskit import qasm2  # type: ignore[import-not-found]

    return from_qasm2(qasm2.dumps(qiskit_circuit))
