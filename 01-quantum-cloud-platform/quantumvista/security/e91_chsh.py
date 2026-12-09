"""
QuantumVista — Ekert 1991 (E91) Entanglement QKD & CHSH Bell Inequality Verification
====================================================================================

参考文献:
  Artur K. Ekert, "Quantum Cryptography Based on Bell's Theorem", PRL 67, 661 (1991).
  2022 诺贝尔物理学奖成果工程化应用：无需信任光源内部结构，仅凭贝尔不等式违背度 |S| > 2 即可严格排除任何局域隐变量与截获重发窃听！

角度配置:
  纠缠源分发贝尔单态/最大纠缠态 |Phi+> = (|00> + |11>) / sqrt(2)。
  在测量方向 theta (对应算符 cos(theta)*Z + sin(theta)*X) 下，量子关联期望为 E(theta_A, theta_B) = cos(theta_A - theta_B)。
  - Alice 选用角度集 A = {a1 = 0, a2 = pi/4, a3 = pi/2}
  - Bob   选用角度集 B = {b1 = pi/4, b2 = pi/2, b3 = 3*pi/4} ?
    注意标准最优 CHSH 四元组角度:
    A = {a1 = 0, a2 = pi/4, a3 = pi/2}, B = {b1 = pi/8, b2 = pi/4, b3 = 3*pi/8}:
    - 同基成钥对: (a2 = pi/4, b2 = pi/4) => 完全正关联 E = cos(0) = +1.0！
    - CHSH 检验对: S = E(a1, b1) - E(a1, b3) + E(a3, b1) + E(a3, b3)
      = cos(-pi/8) - cos(-3*pi/8) + cos(3*pi/8) + cos(pi/8)
      = 2*cos(pi/8) + 2*sin(pi/8) ? 算一下: cos(3*pi/8) = sin(pi/8),
      S = cos(pi/8) - cos(3*pi/8) + cos(3*pi/8) + cos(pi/8)? 不对，令 a1=0, a3=pi/2, b1=pi/4, b3=-pi/4:
      E(0, pi/4) = 1/sqrt(2)
      E(0, -pi/4) = 1/sqrt(2)
      E(pi/2, pi/4) = 1/sqrt(2)
      E(pi/2, -pi/4) = -1/sqrt(2)！
      此时 S = E(a1, b1) + E(a1, b3) + E(a3, b1) - E(a3, b3) = 4 / sqrt(2) = 2 * sqrt(2) ≈ 2.828427！
    同时令 Alice 增加 a0=pi/4、Bob 增加 b2=0 即可同基成钥！角度对称且物理意义极其清晰！
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Tuple


def run_e91_entanglement_qkd(
    num_pairs: int = 2400,
    eavesdrop_rate: float = 0.0,
    depolarizing_noise: float = 0.01,
    seed: int = 42,
) -> Dict[str, object]:
    """
    使用精确量子态投影统计模拟 E91 纠缠量子密钥分发与 CHSH 贝尔不等式检验:
    - Alice 随机从 {0, pi/4, pi/2} 中选基
    - Bob   随机从 {0, pi/4, -pi/4} 中选基
    - 同基组合 (0, 0) 与 (pi/4, pi/4) 提取原始密钥
    - 异基四元组 {(0, pi/4), (0, -pi/4), (pi/2, pi/4), (pi/2, -pi/4)} 计算 CHSH 值 S！
    """
    rng = random.Random(seed)
    alice_angles = (0.0, math.pi / 4.0, math.pi / 2.0)
    bob_angles = (0.0, math.pi / 4.0, -math.pi / 4.0)

    sifted_alice: List[int] = []
    sifted_bob: List[int] = []

    # 统计 (ia, ib) -> [n_same_sign, n_diff_sign]
    corr_counts: Dict[Tuple[int, int], List[int]] = {
        (ia, ib): [0, 0] for ia in range(3) for ib in range(3)
    }

    visibility = max(0.0, 1.0 - depolarizing_noise)

    for _ in range(num_pairs):
        ia = rng.randint(0, 2)
        ib = rng.randint(0, 2)
        ta = alice_angles[ia]
        tb = bob_angles[ib]

        if rng.random() < eavesdrop_rate:
            # Eve 执行纠缠破坏截获测量（随机选 Z 或 X 轴投影后重发乘积态），纠缠完全退化为经典关联！
            eve_theta = rng.choice((0.0, math.pi / 2.0))
            eve_val = 1 if rng.random() < 0.5 else -1
            # 乘积态在 ta, tb 方向测得 +1 的独立概率: P(+|eve) = (1 + eve_val * cos(theta - eve_theta)) / 2
            pa_plus = 0.5 * (1.0 + eve_val * math.cos(ta - eve_theta))
            pb_plus = 0.5 * (1.0 + eve_val * math.cos(tb - eve_theta))
            va = 1 if rng.random() < pa_plus else -1
            vb = 1 if rng.random() < pb_plus else -1
        else:
            # 真实量子贝尔态关联 E(ta, tb) = V * cos(ta - tb)
            va = 1 if rng.random() < 0.5 else -1
            prob_same = 0.5 * (1.0 + visibility * math.cos(ta - tb))
            vb = va if rng.random() < prob_same else -va

        if va == vb:
            corr_counts[(ia, ib)][0] += 1
        else:
            corr_counts[(ia, ib)][1] += 1

        # 同基对: (ia=0 [0], ib=0 [0]) 或 (ia=1 [pi/4], ib=1 [pi/4])
        if (ia == 0 and ib == 0) or (ia == 1 and ib == 1):
            sifted_alice.append(0 if va == 1 else 1)
            sifted_bob.append(0 if vb == 1 else 1)

    def get_corr(ia: int, ib: int) -> float:
        same, diff = corr_counts[(ia, ib)]
        tot = same + diff
        return (same - diff) / tot if tot > 0 else 0.0

    # S = E(0, pi/4) + E(0, -pi/4) + E(pi/2, pi/4) - E(pi/2, -pi/4)
    e_0_p = get_corr(0, 1)
    e_0_m = get_corr(0, 2)
    e_h_p = get_corr(2, 1)
    e_h_m = get_corr(2, 2)
    chsh_s = e_0_p + e_0_m + e_h_p - e_h_m

    errors = sum(1 for a, b in zip(sifted_alice, sifted_bob) if a != b)
    qber = errors / max(1, len(sifted_alice))

    # 贝尔不等式经典上界为 2.0；工程安全判据要求显著违背贝尔不等式 (S > 2.20) 且 QBER < 11%
    bell_violated = chsh_s > 2.0
    channel_secure = (chsh_s > 2.20) and (qber < 0.11)

    return {
        "protocol": "Ekert 1991 (E91) Entanglement QKD",
        "num_pairs": num_pairs,
        "eavesdrop_rate": eavesdrop_rate,
        "chsh_s_value": round(chsh_s, 4),
        "classical_bound": 2.0,
        "tsirelson_quantum_max": round(2.0 * math.sqrt(2.0), 4),
        "bell_inequality_violated": bell_violated,
        "sifted_key_length": len(sifted_alice),
        "qber": round(qber, 4),
        "channel_secure": channel_secure,
        "raw_key_alice": sifted_alice,
        "raw_key_bob": sifted_bob,
    }
