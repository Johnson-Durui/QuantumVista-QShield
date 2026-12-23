"""Shor's algorithm on tiny elliptic curves and Grover's search on a toy proof of work, both simulated exactly.

    python examples/02_shor_and_grover.py
"""

from quantumvista.simulators.cpp_engine import run_grover_pow_preimage_cpp
from quantumvista.verticals import CURVE_PRESETS, run_shor_ecdlp


def main() -> None:
    print("Shor: find d from Q = d G. Success probability of one run:")
    print(f"{'curve':<28}{'order':>6}{'qubits':>8}{'one rounding':>14}{'up to 9 candidates':>20}")
    for c in CURVE_PRESETS.values():
        run = run_shor_ecdlp(c["p"], c["a"], c["b"], c["g"], secret_d=3, register_bits=c["m"])
        print(f"{c['title']:<28}{run['curve']['order_r']:>6}{run['total_qubits']:>8}"
              f"{run['success_probability_one_rounding']:>14.3f}{run['success_probability_up_to_nine_candidates']:>20.3f}")
    print("(up to 9 candidates: floor, rounding and ceiling for each register, each checked against Q)")

    run = run_grover_pow_preimage_cpp(n_qubits=12, zero_bits=8)
    print(f"\nGrover: {run['marked_items_M']} of {run['search_space_N']} inputs have a toy hash with 8 leading zero bits.")
    print(f"One random guess hits with probability {run['single_guess_probability']:.4f}; "
          f"after {run['best_iteration']} Grover steps the probability is {run['success_probability']:.4f}.")


if __name__ == "__main__":
    main()
