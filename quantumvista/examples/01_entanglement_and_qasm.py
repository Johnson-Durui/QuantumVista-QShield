"""A GHZ state: simulate it, write it as OpenQASM 2, compile it for three simulated devices.

    python examples/01_entanglement_and_qasm.py
"""

from quantumvista import BACKEND_FLEET, QuantumCircuit, QuantumPassManager, to_qasm2
from quantumvista.simulators.cpp_engine import run_statevector_cpp


def main() -> None:
    qc = QuantumCircuit(5, name="ghz").h(0).cx(0, 2).cx(2, 4).cx(0, 1).cx(1, 3)
    print("1000 shots:", run_statevector_cpp(qc, shots=1000, seed=1)["counts"])
    print()
    print(to_qasm2(qc))
    print(f"{'device (simulated)':<20}{'level':>6}{'gates':>7}{'two-qubit':>11}{'depth':>7}{'estimated fidelity':>20}")
    for name, backend in BACKEND_FLEET.items():
        for level in (0, 3):
            art = QuantumPassManager(backend, optimization_level=level).compile(qc)
            st = art.compiled_stats
            print(f"{name:<20}{level:>6}{st['total_gates']:>7}{st['two_qubit_gates']:>11}{st['dag_depth']:>7}"
                  f"{art.estimated_fidelity:>20.3f}")


if __name__ == "__main__":
    main()
