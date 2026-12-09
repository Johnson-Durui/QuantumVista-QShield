"""
单元测试：工业级 7-Pass DAG 编译器、SU(2) 欧拉合成、SABRE 噪声感知路由、XY4 动力学解耦与芯片自动标定
"""

from __future__ import annotations

import unittest

from quantumvista.dag_compiler import (
    CircuitDAG,
    QuantumPassManager,
    fuse_and_lower_1q_runs,
)
from quantumvista.hardware import calibrate_qubit_pipeline, get_backend
from quantumvista.statevector import GateOp, QuantumCircuit, StatevectorSimulator, state_fidelity


class TestIndustrialDagCompiler(unittest.TestCase):
    def test_su2_euler_fusion_to_superconducting_native_gates(self) -> None:
        # 6 个连续复杂任意角单比特门，融合后必须 100% 等价且最多仅含 2 个物理 SX 脉冲！
        qc = (
            QuantumCircuit(1)
            .h(0)
            .t(0)
            .rx(1.234, 0)
            .ry(-0.876, 0)
            .s(0)
            .u3(0.91, 1.42, -0.53, 0)
        )
        lowered = fuse_and_lower_1q_runs(qc)

        s_orig = StatevectorSimulator.run(qc).statevector
        s_low = StatevectorSimulator.run(lowered).statevector
        self.assertAlmostEqual(state_fidelity(s_orig, s_low), 1.0, places=9)

        physical_pulses = [op for op in lowered.ops if op.name in ("sx", "x")]
        self.assertLessEqual(len(physical_pulses), 2)
        for op in lowered.ops:
            self.assertIn(op.name, ("rz", "sx", "x"))

        # 验证单个 H 门仅需 1 个物理 SX 脉冲 + 2 个零耗时 Rz 虚拟门
        h_low = fuse_and_lower_1q_runs(QuantumCircuit(1).h(0))
        self.assertEqual(sum(1 for op in h_low.ops if op.name == "sx"), 1)
        self.assertAlmostEqual(
            state_fidelity(
                StatevectorSimulator.run(QuantumCircuit(1).h(0)).statevector,
                StatevectorSimulator.run(h_low).statevector,
            ),
            1.0,
            places=9,
        )

    def test_o3_noise_aware_sabre_beats_o0_and_preserves_probabilities(self) -> None:
        backend = get_backend("wukong_12q_grid")
        qc = QuantumCircuit(4, name="test_4q")
        qc.h(0).ry(0.7, 1).cx(0, 3).cz(1, 3).cx(0, 2).rx(0.4, 2).ccx(0, 1, 3)

        ideal_probs = StatevectorSimulator.run(qc).probabilities()

        art_o0 = QuantumPassManager(backend, optimization_level=0).compile(qc)
        art_o3 = QuantumPassManager(backend, optimization_level=3).compile(qc)

        # O3 噪声感知布局必须自动避开高噪缺陷比特 Q0 和 Q11，预计硬件保真度显著高于 O0！
        self.assertNotIn(0, art_o3.initial_layout)
        self.assertNotIn(11, art_o3.initial_layout)
        self.assertGreater(art_o3.estimated_fidelity, art_o0.estimated_fidelity)

        # 验证所有编译后双比特门均严格位于芯片相邻耦合器上
        for op in art_o3.compiled_circuit.ops:
            if op.controls:
                self.assertTrue(backend.is_adjacent(op.controls[0], op.targets[0]))

        # 验证 12 比特物理态按 final_layout 投影回 4 逻辑比特后的测量概率分布与原电路 100% 吻合！
        phys_res = StatevectorSimulator.run(art_o3.compiled_circuit)
        projected_probs = {format(i, "04b"): 0.0 for i in range(16)}
        for full_idx, amp in enumerate(phys_res.statevector):
            p = amp.real * amp.real + amp.imag * amp.imag
            if p < 1e-14:
                continue
            log_idx = 0
            for lq, pq in enumerate(art_o3.final_layout):
                if (full_idx >> pq) & 1:
                    log_idx |= 1 << lq
            projected_probs[format(log_idx, "04b")] += p

        for bitstr, p_expected in ideal_probs.items():
            self.assertAlmostEqual(projected_probs[bitstr], p_expected, places=7)

    def test_xy4_dynamical_decoupling_and_virtual_z_pulse_lowering(self) -> None:
        backend = get_backend("wukong_12q_grid")
        # 构造 q[1] 早早激活后等待 q[2]-q[3] 连续执行多个耗时 160ns 的 CNOT，触发 XY4 动力学解耦插入
        qc = QuantumCircuit(4)
        qc.h(0).cx(0, 1).cx(1, 2).cx(2, 3).cx(1, 2).cx(2, 3)

        art = QuantumPassManager(backend, optimization_level=3, enable_dd=True).compile(qc)
        sched = art.schedule_bundle
        self.assertGreater(sched["virtual_z_zero_time_gates"], 0)
        self.assertGreater(sched["xy4_dd_sequences_inserted"], 0)

        # 进一步验证插入 XY4 (X-Y-X-Y = +I) 后完整时序指令演化仍严格等价于未插 DD 的量子态！
        reconstructed = QuantumCircuit(backend.num_qubits)
        for item in sched["scheduled_instructions"]:
            g = item["gate"]
            qs = item["qubits"]
            ps = item["params"]
            if g == "cx":
                reconstructed.cx(qs[0], qs[1])
            elif ps:
                getattr(reconstructed, g)(ps[0], qs[0])
            else:
                getattr(reconstructed, g)(qs[0])

        s_no_dd = StatevectorSimulator.run(art.compiled_circuit).statevector
        s_with_dd = StatevectorSimulator.run(reconstructed).statevector
        self.assertAlmostEqual(state_fidelity(s_no_dd, s_with_dd), 1.0, places=8)

    def test_dag_layers_and_automated_chip_calibration(self) -> None:
        qc = QuantumCircuit(4).h(0).h(1).h(2).h(3).cx(0, 1).cx(2, 3)
        dag = CircuitDAG.from_circuit(qc)
        # 4 个 H 并行为第 1 层，2 个互不重叠的 CX 并行为第 2 层 => DAG 深度为 2！
        self.assertEqual(dag.stats()["dag_depth"], 2)

        backend = get_backend("heron_12q_heavyhex")
        cal = calibrate_qubit_pipeline(backend, qubit_id=2, seed=42)
        self.assertAlmostEqual(cal["calibrated_pi_amp"], cal["nominal_pi_amp"], delta=0.025)
        self.assertGreater(cal["rb_fidelity"], 0.998)


if __name__ == "__main__":
    unittest.main()
