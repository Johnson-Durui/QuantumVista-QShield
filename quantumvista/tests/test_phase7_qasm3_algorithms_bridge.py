"""
Comprehensive verification suite for Phase 7:
- OpenQASM 3.0 v4.0 (exact U3/U2/U1, for-loops, if/else, multi-bit register compare, custom gates, delay)
- Multi-SDK IR interop (OpenQASM2 <-> OpenQASM3 <-> Qiskit JSON <-> PennyLane JSON <-> Cirq JSON)
- Jordan-Wigner vs Bravyi-Kitaev isospectral equivalence + QWC graph coloring shot reduction
- QPE, HHL linear solver, ADAPT-VQE (RotoSolve chemical accuracy), Barren Plateau, ZNE/PEC, Linear XEB
- QuantumVista Cloud -> QControlOS v2.0 Live C++20 FPGA VM Hardware Bridge
"""

from __future__ import annotations

import math

import numpy as np

from quantumvista.hardware.qcontrol_bridge import (
    dispatch_circuit_to_qcontrolos,
    is_qcontrolos_bridge_available,
)
from quantumvista.interop.openqasm3 import (
    SYNDROME_LOOP_QASM3_DEMO,
    TELEPORTATION_QASM3_DEMO,
    parse_openqasm3,
    simulate_openqasm3,
    to_openqasm3,
)
from quantumvista.interop.qiskit_adapter import convert_quantum_ir
from quantumvista.statevector import QuantumCircuit, StatevectorSimulator
from quantumvista.verticals.advanced_algorithms import (
    analyze_barren_plateau_scaling,
    run_adapt_vqe_h2,
    run_error_mitigation_comparison,
    run_hhl_linear_solver,
    run_linear_xeb_benchmark,
    run_qpe_eigenphase,
)
from quantumvista.verticals.fermion_mapper import compare_jw_vs_bk_h2, group_qwc_paulis


def test_openqasm3_exact_u3_for_loop_else_multibit_and_custom_gate():
    # 1. Exact U3(pi/2, pi/2, 0) |0> -> (|0> + i|1>)/sqrt(2); applying S^dag then H -> |0> (P(0)=100%)
    qasm_u3 = """OPENQASM 3.0;
    qubit[1] q;
    bit[1] c;
    u3(pi/2, pi/2, 0) q[0];
    rz(-pi/2) q[0];
    h q[0];
    c[0] = measure q[0];
    """
    res_u3 = simulate_openqasm3(qasm_u3, shots=128, seed=1)
    assert res_u3["probabilities"].get("0", 0.0) == 1.0

    # 2. Multi-bit integer register comparison + if/else + custom gate + for loop + delay
    qasm_ctrl = """OPENQASM 3.0;
    qubit[3] q;
    bit[3] c;
    gate flip_both a, b {
        x a;
        x b;
    }
    flip_both q[0], q[1];
    for int i in [0:1] {
        c[i] = measure q[i];
    }
    delay[50ns] q[2];
    if (c == 3) {
        x q[2];
    } else {
        id q[2];
    }
    c[2] = measure q[2];
    """
    res_ctrl = simulate_openqasm3(qasm_ctrl, shots=64, seed=2)
    assert res_ctrl["probabilities"].get("111", 0.0) == 1.0
    assert res_ctrl["custom_gates_defined"] == ["flip_both"]
    assert res_ctrl["avg_delay_ns_per_shot"] == 50.0

    # 3. Else branch triggers when condition false
    qasm_else = """OPENQASM 3.0;
    qubit[2] q;
    bit[2] c;
    c[0] = measure q[0];
    if (c[0] == 1) {
        id q[1];
    } else {
        x q[1];
    }
    c[1] = measure q[1];
    """
    res_else = simulate_openqasm3(qasm_else, shots=64, seed=3)
    assert res_else["probabilities"].get("10", 0.0) == 1.0
    assert res_else["else_trigger_rate"] == 1.0

    # 4. Built-in teleportation & syndrome loop demos run cleanly
    tel = simulate_openqasm3(TELEPORTATION_QASM3_DEMO, shots=512, seed=42)
    p_q2_1 = sum(p for k, p in tel["probabilities"].items() if k[0] == "1")
    assert abs(p_q2_1 - 0.25) < 0.06
    syn = simulate_openqasm3(SYNDROME_LOOP_QASM3_DEMO, shots=128, seed=42)
    assert syn["num_qubits"] == 4


def test_multi_sdk_ir_roundtrips_preserve_statevector():
    qc = QuantumCircuit(3, name="ghz_rot")
    qc.h(0)
    qc.ry(0.7, 1)
    qc.cx(0, 1)
    qc.cz(1, 2)
    qc.rz(0.4, 2)
    ref_sv = np.asarray(StatevectorSimulator().run(qc).statevector)

    # Roundtrip through OpenQASM3 -> PennyLane JSON -> Cirq JSON -> Qiskit JSON -> OpenQASM3
    q3 = to_openqasm3(qc, include_measurements=False)
    pl = convert_quantum_ir("openqasm3", "pennylane_json", q3)["output"]
    cq = convert_quantum_ir("pennylane_json", "cirq_json", pl)["output"]
    qk = convert_quantum_ir("cirq_json", "qiskit_json", cq)["output"]
    q3_back = convert_quantum_ir("qiskit_json", "openqasm3", qk)["output"]
    qc_back = parse_openqasm3(q3_back).to_static_circuit()

    back_sv = np.asarray(StatevectorSimulator().run(qc_back).statevector)
    fidelity = abs(np.vdot(ref_sv, back_sv)) ** 2
    assert fidelity > 0.999999


def test_jw_vs_bk_isospectral_and_qwc_grouping():
    rep = compare_jw_vs_bk_h2()
    # Exact isospectral match between Jordan-Wigner and Bravyi-Kitaev to < 1e-9
    assert rep["isospectral_max_eigenvalue_diff"] < 1e-9
    # Exact STO-3G H2 FCI ground energy ~ -1.1373 Ha
    assert abs(rep["exact_fci_ground_energy_ha"] - (-1.1373)) < 0.002
    # QWC graph coloring strictly reduces number of measurement settings by >= 2x
    assert rep["jordan_wigner"]["measurement_reduction_factor"] >= 2.0
    assert rep["bravyi_kitaev"]["qwc_groups_count"] < rep["bravyi_kitaev"]["non_identity_terms"]
    # On 8-mode long-range hopping, Bravyi-Kitaev O(log n) strictly beats Jordan-Wigner O(n)!
    s8 = rep["scaling_8q_long_range_hopping"]
    assert s8["bk_avg_pauli_weight"] < s8["jw_avg_pauli_weight"]
    assert s8["bk_max_pauli_weight"] < s8["jw_max_pauli_weight"]


def test_qpe_and_hhl_exact_accuracy():
    # Exact dyadic phase 5/16 = 0.3125 with 5 counting qubits -> 0.0 error & 100% probability
    qpe = run_qpe_eigenphase(target_phase=0.3125, counting_qubits=5)
    assert qpe["estimated_phase"] == 0.3125
    assert qpe["phase_error"] == 0.0
    assert qpe["peak_measurement_probability"] > 0.999

    # Non-dyadic phase 1/3 with 6 counting qubits -> within 1/64
    qpe_nd = run_qpe_eigenphase(target_phase=1.0 / 3.0, counting_qubits=6)
    assert qpe_nd["phase_error"] <= 1.0 / 64.0 + 1e-9

    # HHL default A=[[1.5,0.5],[0.5,1.5]], b=[1,0] -> exact x proportional to [3, -1]
    hhl = run_hhl_linear_solver(clock_qubits=3)
    assert hhl["state_fidelity"] > 0.9999
    assert hhl["ancilla_success_probability"] > 0.1

    # General 2x2 Hermitian positive-definite matrix
    hhl_gen = run_hhl_linear_solver(matrix_a=[[2.2, 0.4], [0.4, 1.3]], vec_b=[0.6, 0.8], clock_qubits=4)
    assert hhl_gen["state_fidelity"] > 0.97


def test_adapt_vqe_barren_plateau_qem_and_xeb():
    # 1. ADAPT-VQE reaches chemical accuracy (< 1.6 mHa) with far fewer CNOTs than fixed HEA
    adapt = run_adapt_vqe_h2(max_iters=4)
    assert adapt["chemical_accuracy_achieved"] is True
    assert adapt["error_mha"] < 0.05
    assert adapt["adapt_cnot_count"] < adapt["fixed_hea_2layer_cnot_count"]

    # 2. Barren Plateau confirms exponential global gradient vanishing vs local preservation
    bp = analyze_barren_plateau_scaling(qubit_counts=(2, 4, 6, 8), layers=3, num_samples=16, seed=7)
    assert bp["barren_plateau_confirmed"] is True
    assert bp["global_log2_slope_per_qubit"] < -0.5
    last = bp["scaling_curve"][-1]
    assert last["local_cost_grad_var"] > last["global_cost_grad_var"] * 5.0

    # 3. ZNE & PEC strictly reduce raw noisy error
    qem = run_error_mitigation_comparison(depolarizing_p=0.025, pec_samples=600, seed=42)
    assert qem["zne"]["richardson_abs_error"] < qem["raw_abs_error"]
    assert qem["zne"]["exponential_abs_error"] < qem["raw_abs_error"]
    assert qem["pec"]["abs_error"] < qem["raw_abs_error"]

    # 4. Linear XEB normalized fidelity tracks theoretical depolarizing circuit survival fidelity
    xeb = run_linear_xeb_benchmark(num_qubits=5, depth=6, depolarizing_p=0.006, shots=1500, seed=42)
    assert xeb["ideal_porter_thomas_xeb"] > 0.65
    assert abs(xeb["normalized_xeb_fidelity"] - xeb["theoretical_circuit_fidelity"]) < 0.12


def test_quantumvista_to_qcontrolos_live_fpga_bridge():
    native_connected = is_qcontrolos_bridge_available()
    assert isinstance(native_connected, bool)
    rep = dispatch_circuit_to_qcontrolos(shots=256, seed=2026)
    assert rep["bridge_mode"] in ("live_qcontrolos_cpp20_fpga_vm", "standalone_emulated_pulse_twin")
    assert rep["qcontrolos_native_connected"] is native_connected
    assert rep["qcontrolos_fpga_compiler"]["zero_hazard_verified"] is True
    assert rep["qcontrolos_fpga_compiler"]["disassembly_verified"] is True
    assert rep["qcontrolos_fpga_compiler"]["total_fpga_cycles"] > 0
    assert rep["qcontrolos_hil_vm"]["executed_cycles"] > 0
    assert len(rep["qcontrolos_hil_vm"]["dac_i_preview"]) > 0
