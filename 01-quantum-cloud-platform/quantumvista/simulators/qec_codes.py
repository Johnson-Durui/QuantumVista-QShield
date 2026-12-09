"""
QuantumVista — Fault-Tolerant Quantum Error Correction Codes (容错量子纠错码套件)
==========================================================================================

超越入门级 3-Qubit 单类纠错码，完整实现真正能够同时纠正**任意单比特泡利错误 (X, Y, Z)** 的两大工业级纠错码：
1. Steane [[7, 1, 3]] CSS 码 (基于经典 [7, 4, 3] 汉明码对偶构造，表面码/色码先驱)
2. Shor [[9, 1, 3]] 九比特级联纠错码 (Peter Shor 1995 年里程碑编码)
3. 物理错误率 p vs 逻辑错误率 p_L 蒙特卡洛伪阈值曲线评估 (Pseudo-Threshold Verification: p_L ~ c * p^2 < p)
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Tuple

from .stabilizer import StabilizerSimulator


# Steane [[7,1,3]] 码的三个 4-权重汉明奇偶校验支集 (0-indexed qubits 0..6):
# g1 支集: {0, 2, 4, 6} -> 二进制位 1 (001, 011, 101, 111 -> 1,3,5,7 => 0-indexed: 0,2,4,6)
# g2 支集: {1, 2, 5, 6} -> 二进制位 2 (010, 011, 110, 111 -> 2,3,6,7 => 0-indexed: 1,2,5,6)
# g3 支集: {3, 4, 5, 6} -> 二进制位 4 (100, 101, 110, 111 -> 4,5,6,7 => 0-indexed: 3,4,5,6)
STEANE_PARITY_SUPPORTS: Tuple[Tuple[int, ...], ...] = (
    (0, 2, 4, 6),
    (1, 2, 5, 6),
    (3, 4, 5, 6),
)


def _encode_steane_logical_state(sim: StabilizerSimulator, logical_state: str = "+") -> None:
    """
    在 qubits 0..6 上制备 Steane [[7,1,3]] 逻辑码字 |0>_L, |1>_L, |+>_L 或 |->_L。
    标准编码电路:
      在校验主元 q[0], q[1], q[3] 上施加 H 形成 8 组偶权重码字叠加，再用 CNOT 扩散至汉明校验集！
      验证每个校验支集的交集大小:
        |{0,2,4,6} ∩ {1,2,5,6}| = |{2,6}| = 2 (偶数!) -> X 型与 Z 型生成元全部严格对易！
    """
    # 先制备 |0>_L (所有 Z 型稳定子为 +1，所有 X 型稳定子为 +1，且 Z_L = Z0..Z6 = +1)
    # 主元为 {0, 1, 3}：
    # q0 控制 {2, 4, 6}; q1 控制 {2, 5, 6}; q3 控制 {4, 5, 6}
    sim.h(0).h(1).h(3)
    for t in (2, 4, 6):
        sim.cx(0, t)
    for t in (2, 5, 6):
        sim.cx(1, t)
    for t in (4, 5, 6):
        sim.cx(3, t)

    # 横向容错逻辑门 (Transversal Logical Gates):
    # X_L = X^{\otimes 7}, Z_L = Z^{\otimes 7}, H_L = H^{\otimes 7}
    if logical_state == "1":
        for q in range(7):
            sim.x_gate(q)
    elif logical_state == "+":
        for q in range(7):
            sim.h(q)
    elif logical_state == "-":
        for q in range(7):
            sim.x_gate(q)
            sim.h(q)


def run_steane_7qubit_qec(
    logical_state: str = "+",
    injected_pauli: str = "Y",         # 'I' | 'X' | 'Y' | 'Z'
    corrupted_qubit: int = 4,          # 0 .. 6
) -> Dict[str, object]:
    """
    使用 13 颗量子比特（7 数据比特 q[0..6] + 3 颗 Z-伴随式辅助比特 q[7..9] + 3 颗 X-伴随式辅助比特 q[10..12]）
    完整模拟 Steane [[7, 1, 3]] 容错纠错流程！
    重点亮点：即使注入的是同时包含比特翻转与相位翻转的 **Y 错误 (Y = iXZ)**，
    Z 校验子与 X 校验子也能同时返回汉明码二进制地址 `corrupted_qubit + 1`，一次性把 X 和 Z 全部完美修复！
    """
    if not (0 <= corrupted_qubit <= 6):
        raise ValueError("corrupted_qubit for Steane [[7,1,3]] must be in [0, 6].")

    sim = StabilizerSimulator(13, seed=2026)
    _encode_steane_logical_state(sim, logical_state=logical_state)

    # 注入任意单比特泡利错误
    err = injected_pauli.upper()
    if err == "X":
        sim.x_gate(corrupted_qubit)
    elif err == "Y":
        sim.y_gate(corrupted_qubit)
    elif err == "Z":
        sim.z_gate(corrupted_qubit)
    elif err != "I":
        raise ValueError(f"Unsupported Pauli error: {injected_pauli}")

    # 1. 提取 Z 型稳定子伴随式 (抓 X / Y 分量错误) -> 辅助比特 q[7], q[8], q[9]
    for idx, support in enumerate(STEANE_PARITY_SUPPORTS):
        anc = 7 + idx
        for dq in support:
            sim.cx(dq, anc)
    z_syn = [sim.measure(7 + idx)[0] for idx in range(3)]

    # 2. 提取 X 型稳定子伴随式 (抓 Z / Y 分量错误) -> 辅助比特 q[10], q[11], q[12]
    for idx, support in enumerate(STEANE_PARITY_SUPPORTS):
        anc = 10 + idx
        sim.h(anc)
        for dq in support:
            sim.cx(anc, dq)
        sim.h(anc)
    x_syn = [sim.measure(10 + idx)[0] for idx in range(3)]

    # 汉明码伴随式解码: 地址 addr = s0 + 2*s1 + 4*s2 (若 addr > 0，则受损比特为 addr - 1)
    x_err_addr = z_syn[0] + 2 * z_syn[1] + 4 * z_syn[2]
    z_err_addr = x_syn[0] + 2 * x_syn[1] + 4 * x_syn[2]

    diagnosed_x_qubit = (x_err_addr - 1) if x_err_addr > 0 else None
    diagnosed_z_qubit = (z_err_addr - 1) if z_err_addr > 0 else None

    if diagnosed_x_qubit is not None:
        sim.x_gate(diagnosed_x_qubit)
    if diagnosed_z_qubit is not None:
        sim.z_gate(diagnosed_z_qubit)

    # 横向验证逻辑算符测量结果是否 100% 恢复原始逻辑态
    if logical_state in ("+", "-"):
        for q in range(7):
            sim.h(q)
    measured_data = [sim.measure(q)[0] for q in range(7)]
    logical_parity = sum(measured_data) % 2
    expected_parity = 1 if logical_state in ("1", "-") else 0

    return {
        "code": "Steane [[7, 1, 3]] CSS",
        "logical_state": logical_state,
        "injected_error": f"{err} on q[{corrupted_qubit}]" if err != "I" else "None",
        "z_stabilizer_syndrome": "".join(map(str, z_syn)),
        "x_stabilizer_syndrome": "".join(map(str, x_syn)),
        "diagnosed_x_flip_qubit": diagnosed_x_qubit,
        "diagnosed_z_flip_qubit": diagnosed_z_qubit,
        "logical_readout": logical_parity,
        "logical_preserved": (logical_parity == expected_parity),
    }


def run_shor_9qubit_qec(
    logical_state: str = "+",
    injected_pauli: str = "Y",
    corrupted_qubit: int = 5,
) -> Dict[str, object]:
    """
    模拟 Peter Shor [[9, 1, 3]] 九比特级联纠错码（9 数据比特 q[0..8] + 8 伴随式辅助比特 q[9..16]）：
    内层 3 组三比特比特翻转码捕获任意 X 错误，外层三簇相位翻转码捕获任意簇上的 Z 错误，二者组合可纠正任意单比特 X/Y/Z 错误！
    """
    if not (0 <= corrupted_qubit <= 8):
        raise ValueError("corrupted_qubit for Shor [[9,1,3]] must be in [0, 8].")

    sim = StabilizerSimulator(17, seed=99)
    # 制备逻辑初态于 q[0]
    if logical_state == "1":
        sim.x_gate(0)
    elif logical_state == "+":
        sim.h(0)
    elif logical_state == "-":
        sim.x_gate(0).h(0)

    # 外层相位码编码: q0 -> (q0, q3, q6) 并转入 |+++>/|--->
    sim.cx(0, 3).cx(0, 6)
    for leader in (0, 3, 6):
        sim.h(leader)
        # 内层重复码编码: leader -> (leader, leader+1, leader+2)
        sim.cx(leader, leader + 1).cx(leader, leader + 2)

    err = injected_pauli.upper()
    if err == "X":
        sim.x_gate(corrupted_qubit)
    elif err == "Y":
        sim.y_gate(corrupted_qubit)
    elif err == "Z":
        sim.z_gate(corrupted_qubit)

    # 1. 提取三组内层 Z 伴随式 (6 颗辅助比特 q[9..14]) 定位并修复任意 X 分量
    fixed_x: Optional[int] = None
    for block in range(3):
        base_q = 3 * block
        a0, a1 = 9 + 2 * block, 10 + 2 * block
        sim.cx(base_q, a0).cx(base_q + 1, a0)
        sim.cx(base_q + 1, a1).cx(base_q + 2, a1)
        s0, s1 = sim.measure(a0)[0], sim.measure(a1)[0]
        if (s0, s1) == (1, 0):
            fixed_x = base_q
            sim.x_gate(base_q)
        elif (s0, s1) == (1, 1):
            fixed_x = base_q + 1
            sim.x_gate(base_q + 1)
        elif (s0, s1) == (0, 1):
            fixed_x = base_q + 2
            sim.x_gate(base_q + 2)

    # 2. 提取外层六体 X 稳定子伴随式 X0X1X2X3X4X5 (q[15]) 与 X3X4X5X6X7X8 (q[16]) 定位并修复 Z 分量
    sim.h(15).h(16)
    for q in range(6):
        sim.cx(15, q)
    for q in range(3, 9):
        sim.cx(16, q)
    sim.h(15).h(16)
    ps0, ps1 = sim.measure(15)[0], sim.measure(16)[0]

    fixed_z_block: Optional[int] = None
    if (ps0, ps1) == (1, 0):
        fixed_z_block = 0
        sim.z_gate(0)
    elif (ps0, ps1) == (1, 1):
        fixed_z_block = 1
        sim.z_gate(3)
    elif (ps0, ps1) == (0, 1):
        fixed_z_block = 2
        sim.z_gate(6)

    # 逆向解码回 q[0] 验证逻辑态无损还原
    for leader in (0, 3, 6):
        sim.cx(leader, leader + 2).cx(leader, leader + 1)
        sim.h(leader)
    sim.cx(0, 6).cx(0, 3)

    if logical_state in ("+", "-"):
        sim.h(0)
    out_bit = sim.measure(0)[0]
    expected_bit = 1 if logical_state in ("1", "-") else 0

    return {
        "code": "Shor [[9, 1, 3]] Concatenated",
        "logical_state": logical_state,
        "injected_error": f"{err} on q[{corrupted_qubit}]" if err != "I" else "None",
        "diagnosed_x_qubit": fixed_x,
        "diagnosed_z_cluster": fixed_z_block,
        "logical_preserved": (out_bit == expected_bit),
    }


def evaluate_steane_threshold_curve(
    physical_error_rates: Tuple[float, ...] = (0.005, 0.01, 0.02, 0.04, 0.07, 0.10),
    trials_per_point: int = 300,
    seed: int = 123,
) -> Dict[str, object]:
    """
    蒙特卡洛评估 Steane [[7,1,3]] 码在独立去极化信道下的逻辑错误率曲线:
    在数据块 7 颗物理比特上以概率 p 独立注入随机 {X, Y, Z} 错误，
    证明当物理错误率 p 低于伪阈值时，纠错后的逻辑错误率 p_L ~ 21 * p^2 显著低于未编码裸比特错误率！
    """
    rng = random.Random(seed)
    logical_rates: List[float] = []
    unencoded_rates: List[float] = []

    for p in physical_error_rates:
        failures = 0
        for _ in range(trials_per_point):
            sim = StabilizerSimulator(13, seed=rng.randint(1, 10_000_000))
            _encode_steane_logical_state(sim, logical_state="0")
            # 7 颗数据比特独立经历去极化信道
            for q in range(7):
                if rng.random() < p:
                    pauli = rng.choice(("X", "Y", "Z"))
                    if pauli == "X":
                        sim.x_gate(q)
                    elif pauli == "Y":
                        sim.y_gate(q)
                    else:
                        sim.z_gate(q)

            for idx, sup in enumerate(STEANE_PARITY_SUPPORTS):
                for dq in sup:
                    sim.cx(dq, 7 + idx)
            z_syn = [sim.measure(7 + idx)[0] for idx in range(3)]
            x_addr = z_syn[0] + 2 * z_syn[1] + 4 * z_syn[2]
            if x_addr > 0:
                sim.x_gate(x_addr - 1)

            bits = [sim.measure(q)[0] for q in range(7)]
            if (sum(bits) % 2) != 0:
                failures += 1

        logical_rates.append(failures / trials_per_point)
        # 单裸比特在去极化信道下发生翻转 (X 或 Y) 的概率为 2p/3
        unencoded_rates.append((2.0 / 3.0) * p)

    return {
        "code": "Steane [[7, 1, 3]]",
        "trials_per_point": trials_per_point,
        "physical_error_rates": list(physical_error_rates),
        "logical_error_rates": logical_rates,
        "unencoded_flip_rates": unencoded_rates,
    }
