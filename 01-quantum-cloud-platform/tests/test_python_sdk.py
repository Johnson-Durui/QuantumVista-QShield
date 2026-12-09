"""
QuantumVista Python SDK 自动化物理与工程单元测试套件
运行方式: python -m unittest discover -s tests -p "test_*.py" -v
"""

from __future__ import annotations

import math
import unittest

from quantumvista import (
    TOPOLOGIES,
    DensityMatrixSimulator,
    NoiseModel,
    PulseSpec,
    QuantumCircuit,
    StatevectorSimulator,
    VariationalQuantumClassifier,
    from_qasm2,
    grover_search,
    optimize_circuit,
    run_bb84_protocol,
    run_qaoa_maxcut,
    run_vqe_h2,
    simulate_pulse,
    simulate_three_qubit_qec,
    state_fidelity,
    to_qasm2,
    transpile_to_topology,
    zne_mitigate,
)


class TestQuantumVistaSDK(unittest.TestCase):
    def test_superposition_interference_and_bloch_signs(self) -> None:
        # H -> H 干涉还原 |0>
        qc = QuantumCircuit(1).h(0).h(0)
        probs = StatevectorSimulator.run(qc).probabilities()
        self.assertAlmostEqual(probs["0"], 1.0, places=9)

        # S * H |0> = |+i> 对应布洛赫球 +Y 轴 (0, +1, 0)
        qc_y = QuantumCircuit(1).h(0).s(0)
        bx, by, bz, purity = StatevectorSimulator.run(qc_y).bloch_vector(0)
        self.assertAlmostEqual(bx, 0.0, places=9)
        self.assertAlmostEqual(by, 1.0, places=9)
        self.assertAlmostEqual(bz, 0.0, places=9)
        self.assertAlmostEqual(purity, 1.0, places=9)

    def test_bell_entanglement_and_partial_trace(self) -> None:
        bell = QuantumCircuit(2).h(0).cx(0, 1)
        res = StatevectorSimulator.run(bell)
        probs = res.probabilities()
        self.assertAlmostEqual(probs["00"], 0.5, places=9)
        self.assertAlmostEqual(probs["11"], 0.5, places=9)
        # 最大纠缠态的单比特偏迹位于球心，局域纯度 = 0.5
        bx, by, bz, purity = res.bloch_vector(0)
        self.assertAlmostEqual(bx, 0.0, places=9)
        self.assertAlmostEqual(by, 0.0, places=9)
        self.assertAlmostEqual(bz, 0.0, places=9)
        self.assertAlmostEqual(purity, 0.5, places=9)
        self.assertAlmostEqual(res.expect_pauli({0: "Z", 1: "Z"}), 1.0, places=9)
        self.assertAlmostEqual(res.expect_pauli({0: "X", 1: "X"}), 1.0, places=9)
        self.assertAlmostEqual(res.expect_pauli({0: "Y", 1: "Y"}), -1.0, places=9)

    def test_openqasm_roundtrip_and_optimizer(self) -> None:
        qc = QuantumCircuit(3).h(0).rx(math.pi / 4, 1).cx(0, 2).ccx(0, 1, 2)
        qasm = to_qasm2(qc)
        parsed = from_qasm2(qasm)
        s1 = StatevectorSimulator.run(qc).statevector
        s2 = StatevectorSimulator.run(parsed).statevector
        self.assertAlmostEqual(state_fidelity(s1, s2), 1.0, places=9)

        # 验证冗余抵消与角度合并
        redundant = QuantumCircuit(2).h(0).h(0).rz(0.3, 1).rz(0.4, 1).x(0).x(0)
        opt = optimize_circuit(redundant)
        self.assertEqual(len(opt.ops), 1)
        self.assertAlmostEqual(opt.ops[0].params[0], 0.7, places=9)

    def test_chip_topology_swap_router_preserves_quantum_state(self) -> None:
        # 构造跨越首尾非相邻比特 (q0 -> q4) 及 Toffoli 的复杂线路
        qc = QuantumCircuit(5).h(0).ry(0.9, 2).cx(0, 4).cz(1, 4).ccx(0, 2, 4)
        ideal_state = StatevectorSimulator.run(qc).statevector

        for topo_key in ("LINEAR_5Q", "RING_5Q", "STAR_5Q"):
            topo = TOPOLOGIES[topo_key]
            report = transpile_to_topology(qc, topo, restore_layout=True)
            # 检查编译后每一条双比特门均严格满足物理芯片耦合邻接性！
            for op in report.routed_circuit.ops:
                if op.controls:
                    self.assertTrue(
                        topo.is_connected(op.controls[0], op.targets[0]),
                        f"Illegal non-adjacent gate {op} on {topo_key}",
                    )
            routed_state = StatevectorSimulator.run(report.routed_circuit).statevector
            self.assertAlmostEqual(state_fidelity(ideal_state, routed_state), 1.0, places=7)

    def test_density_matrix_noise_and_zne_mitigation(self) -> None:
        qc = QuantumCircuit(2).h(0).cx(0, 1)
        noise = NoiseModel(depolarizing_1q=0.008, depolarizing_2q=0.025)
        dm = DensityMatrixSimulator.run(qc, noise)
        self.assertLess(dm.purity(), 1.0)

        zne = zne_mitigate(qc, {0: "Z", 1: "Z"}, noise)
        err_raw = abs(zne["unmitigated_expectation"] - zne["ideal_expectation"])
        err_zne = abs(zne["zne_mitigated_expectation"] - zne["ideal_expectation"])
        self.assertLess(err_zne, err_raw)

    def test_pulse_rabi_pi_inversion(self) -> None:
        # 无退相干下方波 pi 脉冲应将 |0> 完全翻转为 |1> (P1 = 1.0)
        duration = 40.0
        amp = math.pi / duration
        spec = PulseSpec(shape="square", amplitude=amp, duration_ns=duration, detuning=0.0)
        traj = simulate_pulse(spec, t1_ns=None, t2_ns=None, steps=200)
        self.assertAlmostEqual(traj.p1[-1], 1.0, places=4)
        self.assertAlmostEqual(traj.bloch_z[-1], -1.0, places=4)

    def test_bb84_qkd_security_detection(self) -> None:
        safe = run_bb84_protocol(num_photons=400, eavesdrop_rate=0.0, seed=101)
        self.assertEqual(safe.qber, 0.0)
        self.assertFalse(safe.eavesdropper_detected)
        msg = "本源国盾量子安全通信测试 2026"
        res = safe.encrypt_message(msg)
        self.assertEqual(res["decrypted_text"], msg)

        hacked = run_bb84_protocol(num_photons=800, eavesdrop_rate=1.0, seed=101)
        self.assertGreater(hacked.qber, 0.18)
        self.assertTrue(hacked.eavesdropper_detected)
        with self.assertRaises(PermissionError):
            hacked.encrypt_message(msg)

    def test_grover_qec_vqe_qaoa_and_qml(self) -> None:
        # Grover
        g = grover_search(num_qubits=4, target_index=9)
        self.assertGreater(g["final_target_probability"], 0.95)

        # 3-Qubit QEC (Bit-flip & Phase-flip)
        for err_kind in ("bit_flip", "phase_flip"):
            for q_bad in (0, 1, 2):
                qec = simulate_three_qubit_qec(theta=1.23, phi=0.77, error_type=err_kind, corrupted_qubit=q_bad)
                self.assertEqual(qec["diagnosed_qubit"], q_bad)
                self.assertAlmostEqual(qec["recovered_fidelity"], 1.0, places=7)

        # VQE H2 chemical accuracy (< 0.0016 Ha)
        vqe = run_vqe_h2(bond_length_angstrom=0.741)
        self.assertTrue(vqe["chemical_accuracy_achieved"])
        self.assertAlmostEqual(vqe["vqe_ground_energy"], -1.13727, places=3)

        # QAOA Max-Cut on 4-cycle
        qaoa = run_qaoa_maxcut(num_nodes=4, edges=[(0, 1), (1, 2), (2, 3), (3, 0)], layers=1)
        self.assertEqual(qaoa["exact_max_cut"], 4)
        self.assertGreaterEqual(qaoa["approximation_ratio"], 0.74)

        # QML XOR dataset
        xor_data = [
            (-0.6, -0.6, 1),
            (0.6, 0.6, 1),
            (-0.6, 0.6, -1),
            (0.6, -0.6, -1),
        ]
        clf = VariationalQuantumClassifier(num_layers=2)
        hist = clf.fit(xor_data, epochs=18, lr=0.45)
        self.assertLess(hist[-1]["loss"], hist[0]["loss"])
        self.assertGreaterEqual(hist[-1]["accuracy"], 0.75)


if __name__ == "__main__":
    unittest.main()
