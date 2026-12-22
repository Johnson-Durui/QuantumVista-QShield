"""
单元测试：100比特级 Aaronson-Gottesman 稳定子模拟器、Steane [[7,1,3]] / Shor [[9,1,3]] 容错纠错码与量子轨迹法
"""

from __future__ import annotations

import unittest

from quantumvista.noise import DensityMatrixSimulator, NoiseModel
from quantumvista.simulators import (
    StabilizerSimulator,
    TrajectorySimulator,
    evaluate_steane_threshold_curve,
    mitigate_readout_probabilities,
    run_shor_9qubit_qec,
    run_steane_7qubit_qec,
)
from quantumvista.statevector import QuantumCircuit, StatevectorSimulator


class TestStabilizerAndQEC(unittest.TestCase):
    def test_100_qubit_ghz_cat_state_in_stabilizer_tableau(self) -> None:
        # 传统态矢无法模拟 100 比特 (2^100 维)，但 CHP 稳定子引擎在数毫秒内精确完成！
        n = 100
        sim = StabilizerSimulator(n, seed=7)
        sim.h(0)
        for q in range(n - 1):
            sim.cx(q, q + 1)

        first, is_rand = sim.measure(0)
        self.assertTrue(is_rand)
        # 其余 99 颗比特必须 100% 确定性坍缩到与 q[0] 完全相同的值！
        for q in range(1, n):
            bit, rand_flag = sim.measure(q)
            self.assertFalse(rand_flag)
            self.assertEqual(bit, first)

    def test_stabilizer_matches_statevector_on_clifford_circuit(self) -> None:
        qc = QuantumCircuit(4).h(0).s(0).cx(0, 1).cz(1, 2).y(2).cx(2, 3).h(3)
        sv_probs = StatevectorSimulator.run(qc).probabilities()
        tab_res = StabilizerSimulator.run_circuit(qc.ops, 4, shots=800, seed=42)
        for bitstr, count in tab_res["counts"].items():
            self.assertAlmostEqual(count / 800.0, sv_probs[bitstr], delta=0.06)

    def test_steane_7qubit_corrects_all_single_qubit_xyz_errors(self) -> None:
        for state_lbl in ("0", "1", "+", "-"):
            for pauli in ("I", "X", "Y", "Z"):
                for q in range(7):
                    res = run_steane_7qubit_qec(
                        logical_state=state_lbl,
                        injected_pauli=pauli,
                        corrupted_qubit=q,
                    )
                    self.assertTrue(
                        res["logical_preserved"],
                        f"Steane failed for state={state_lbl}, err={pauli} on q[{q}]: {res}",
                    )
                    if pauli in ("X", "Y"):
                        self.assertEqual(res["diagnosed_x_flip_qubit"], q)
                    if pauli in ("Z", "Y"):
                        self.assertEqual(res["diagnosed_z_flip_qubit"], q)

    def test_shor_9qubit_corrects_all_single_qubit_xyz_errors(self) -> None:
        for state_lbl in ("0", "1", "+", "-"):
            for pauli in ("X", "Y", "Z"):
                for q in range(9):
                    res = run_shor_9qubit_qec(
                        logical_state=state_lbl,
                        injected_pauli=pauli,
                        corrupted_qubit=q,
                    )
                    self.assertTrue(
                        res["logical_preserved"],
                        f"Shor failed for state={state_lbl}, err={pauli} on q[{q}]: {res}",
                    )

    def test_steane_threshold_curve_beats_unencoded_at_low_noise(self) -> None:
        curve = evaluate_steane_threshold_curve(
            physical_error_rates=(0.008, 0.08),
            trials_per_point=350,
            seed=42,
        )
        # 低物理错误率 p=0.008 下，逻辑错误率应显著低于单裸比特翻转率
        self.assertLess(curve["logical_error_rates"][0], curve["unencoded_flip_rates"][0])

    def test_quantum_trajectory_agrees_with_density_matrix_and_readout_mitigation(self) -> None:
        qc = QuantumCircuit(2).h(0).cx(0, 1)
        nm = NoiseModel(depolarizing_1q=0.02, depolarizing_2q=0.05, amplitude_damping=0.03, readout_error=0.06)
        dm = DensityMatrixSimulator.run(qc, nm)
        dm_zz = dm.expect_pauli({0: "Z", 1: "Z"})

        traj = TrajectorySimulator.run(
            qc,
            nm,
            num_trajectories=400,
            shots_per_trajectory=4,
            pauli_observables={"ZZ": {0: "Z", 1: "Z"}},
            seed=10,
        )
        self.assertAlmostEqual(traj["observables"]["ZZ"], dm_zz, delta=0.06)

        # 验证读出混淆矩阵逆变换显著恢复 |00> + |11> 峰值概率
        noisy_probs = dm.probabilities(include_readout_error=True)
        clean_probs = dm.probabilities(include_readout_error=False)
        mitigated = mitigate_readout_probabilities(noisy_probs, 2, [(0.06, 0.06), (0.06, 0.06)])
        self.assertAlmostEqual(mitigated["00"], clean_probs["00"], places=3)
        self.assertAlmostEqual(mitigated["11"], clean_probs["11"], places=3)


if __name__ == "__main__":
    unittest.main()
