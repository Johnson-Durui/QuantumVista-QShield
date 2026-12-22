"""
单元测试：企业级量子安全密钥管理系统 (诱骗态抗 PNS、E91 贝尔不等式、Cascade 纠错、Toeplitz 隐私放大)
及行业垂直应用套件 (马科维茨量化投资 QUBO、多分子 SPSA-VQE、量子核 SVM 与量子体积 QV)
"""

from __future__ import annotations

import unittest

from quantumvista.security import (
    analyze_decoy_state_bb84,
    run_e91_entanglement_qkd,
    run_full_qkms_pipeline,
)
from quantumvista.verticals import (
    QuantumKernelClassifier,
    benchmark_quantum_volume,
    run_spsa_vqe,
    solve_portfolio_optimization_qaoa,
)


class TestQKMSAndVerticals(unittest.TestCase):
    def test_decoy_state_bb84_detects_pns_attack_at_zero_qber(self) -> None:
        # 50 km 正常城域光纤：安全成码率显著大于 0，未触发 PNS 攻击报警
        honest = analyze_decoy_state_bb84(distance_km=50.0, pns_attack_active=False)
        self.assertFalse(honest["pns_attack_detected"])
        self.assertGreater(honest["gllp_secret_key_rate_per_pulse"], 1e-4)

        # 黑客开启光子数分离攻击 (PNS): 虽然整体误码率 E_mu 很低 (< 3%)，但诱骗态单光子产率下界坍塌，成功报警阻断！
        pns = analyze_decoy_state_bb84(distance_km=50.0, pns_attack_active=True)
        self.assertLess(pns["overall_qber_E_mu"], 0.05)
        self.assertTrue(pns["pns_attack_detected"])

    def test_e91_chsh_bell_violation_and_cascade_toeplitz_pipeline(self) -> None:
        # 无窃听纠缠信道：CHSH S 值显著突破经典上界 2.0，接近量子极限 2*sqrt(2) ≈ 2.828
        pipe = run_full_qkms_pipeline(num_pairs=3000, eavesdrop_rate=0.0, depolarizing_noise=0.025, seed=77)
        self.assertEqual(pipe["status"], "KEY_DISTILLED_READY")
        self.assertGreater(pipe["e91_summary"]["chsh_s_value"], 2.55)
        self.assertTrue(pipe["reconciliation"]["exact_match"])
        self.assertEqual(pipe["reconciliation"]["remaining_errors"], 0)
        self.assertGreater(pipe["privacy_amplification"]["final_secure_length"], 100)

        # 截获重发窃听信道：纠缠被破坏，CHSH S 跌破 2.0，系统立即熔断中止！
        hacked = run_e91_entanglement_qkd(num_pairs=2400, eavesdrop_rate=1.0, seed=77)
        self.assertLess(hacked["chsh_s_value"], 2.0)
        self.assertFalse(hacked["channel_secure"])

    def test_markowitz_portfolio_qubo_cvar_qaoa(self) -> None:
        port = solve_portfolio_optimization_qaoa(budget=3)
        self.assertEqual(len(port["selected_asset_indices"]), 3)
        self.assertTrue(port["quantum_pick_matches_exact"])

    def test_multi_molecule_spsa_vqe_and_quantum_kernel_svm(self) -> None:
        for mol, bond in (("HeH+", 0.774), ("LiH", 1.595)):
            res = run_spsa_vqe(molecule=mol, bond_length_angstrom=bond, iterations=55, shots=4096, seed=42)
            self.assertLess(res["error_mha"], 8.0)

        # 非线性环状样本量子保真度核分类
        x_tr = [
            [0.1, 0.1], [-0.1, 0.15], [0.12, -0.1], [-0.12, -0.12],
            [1.3, 0.0], [-1.3, 0.0], [0.0, 1.3], [0.0, -1.3],
        ]
        y_tr = [1, 1, 1, 1, -1, -1, -1, -1]
        qkc = QuantumKernelClassifier(num_qubits=3, reps=2)
        fit_info = qkc.fit(x_tr, y_tr)
        self.assertGreaterEqual(fit_info["train_accuracy"], 0.875)
        preds = qkc.predict([[0.05, 0.05], [1.25, 0.05]])
        self.assertEqual(preds, [1, -1])

    def test_quantum_volume_certification_on_heron_12q(self) -> None:
        qv = benchmark_quantum_volume(backend_id="heron_12q_heavyhex", max_width=3, trials_per_width=6, seed=10)
        self.assertGreaterEqual(qv["certified_quantum_volume"], 8)


if __name__ == "__main__":
    unittest.main()
