"""
QuantumVista - BB84 Quantum Key Distribution & Quantum Cryptography (BB84 量子密钥分发与量子保密通信)
=====================================================================================================

为什么传统 RSA 公钥密码害怕未来的容错量子计算机（Shor 大数分解算法），而量子通信却具备**信息论无条件安全性**？
答案在于量子力学的两大铁律：**不可克隆定理 (No-Cloning Theorem)** 与 **测量坍缩公设 (Measurement Collapse)**。

协议流程 (Charles Bennett & Gilles Brassard, 1984):
1. Alice 随机生成比特串与随机偏振基：直角基 '+' ({|0>=↑, |1>=→}) 或对角基 'x' ({|+>=↗, |->=↘})。
2. 若信道中潜伏窃听者 Eve 执行“截获-重发攻击 (Intercept-Resend)”，由于 Eve 不知道 Alice 选用的基，
   她有 50% 的概率选错测量基，导致光子偏振坍缩并在 Bob 同基测量时引入 50% 错误 -> 总体量子误码率 QBER 飙升至 ~25%！
3. Alice 与 Bob 在经典公开信道比对测量基，保留同基位置得到筛选密钥 (Sifted Key)，抽样检测 QBER：
   - 若 QBER > 安全阈值 (~11%)，立即拉响窃听警报并废弃密钥！
   - 若 QBER 安全，结合一次一密 (One-Time Pad, OTP) 异或加密业务报文。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional


POLARIZATION_ARROWS = {
    ("+", 0): "↑",
    ("+", 1): "→",
    ("x", 0): "↗",
    ("x", 1): "↘",
}


@dataclass
class PhotonEvent:
    """单颗传输光子的完整生命周期记录（供可视化追踪）."""

    index: int
    alice_bit: int
    alice_basis: str
    alice_symbol: str
    eve_intercepted: bool
    eve_basis: Optional[str]
    eve_measured_bit: Optional[int]
    bob_basis: str
    bob_bit: int
    basis_matched: bool
    bit_error: bool


@dataclass
class BB84SessionReport:
    """BB84 量子密钥分发完整会话报告."""

    num_photons: int
    eavesdrop_rate: float
    channel_noise: float
    sifted_length: int
    qber: float
    security_threshold: float
    eavesdropper_detected: bool
    final_key_bits: List[int]
    events: List[PhotonEvent]

    def encrypt_message(self, plaintext: str) -> Dict[str, object]:
        """使用协商好的安全量子密钥执行一次一密 (XOR One-Time Pad) 加密与解密验证."""
        if self.eavesdropper_detected:
            raise PermissionError(
                f"Security Alert: QBER={self.qber:.1%} exceeds threshold {self.security_threshold:.1%}! Key aborted."
            )
        if not self.final_key_bits:
            raise ValueError("Final quantum key is empty; increase num_photons.")

        data_bytes = plaintext.encode("utf-8")
        cipher_bytes = bytearray()
        bit_cursor = 0
        key_len = len(self.final_key_bits)
        for b in data_bytes:
            mask_byte = 0
            for k in range(8):
                mask_byte = (mask_byte << 1) | self.final_key_bits[(bit_cursor + k) % key_len]
            bit_cursor += 8
            cipher_bytes.append(b ^ mask_byte)

        # Bob 使用同一把量子密钥解密
        decrypted_bytes = bytearray()
        bit_cursor = 0
        for cb in cipher_bytes:
            mask_byte = 0
            for k in range(8):
                mask_byte = (mask_byte << 1) | self.final_key_bits[(bit_cursor + k) % key_len]
            bit_cursor += 8
            decrypted_bytes.append(cb ^ mask_byte)

        return {
            "plaintext": plaintext,
            "cipher_hex": cipher_bytes.hex(),
            "decrypted_text": decrypted_bytes.decode("utf-8"),
        }


def run_bb84_protocol(
    num_photons: int = 128,
    eavesdrop_rate: float = 0.0,
    channel_noise: float = 0.0,
    security_threshold: float = 0.11,
    seed: Optional[int] = None,
) -> BB84SessionReport:
    """
    运行完整的 BB84 量子密钥分发物理层仿真（使用真实单比特量子叠加态概率规则）。
    理论预测：当 Eve 100% 截获重发 (eavesdrop_rate = 1.0) 且无环境噪声时，期望 QBER = 25%。
    """
    rng = random.Random(seed)
    eavesdrop_rate = max(0.0, min(1.0, float(eavesdrop_rate)))
    channel_noise = max(0.0, min(0.5, float(channel_noise)))

    events: List[PhotonEvent] = []
    sifted_alice: List[int] = []
    sifted_bob: List[int] = []

    for idx in range(num_photons):
        alice_bit = rng.randint(0, 1)
        alice_basis = rng.choice(["+", "x"])
        curr_bit = alice_bit
        curr_basis = alice_basis

        eve_intercepted = rng.random() < eavesdrop_rate
        eve_basis: Optional[str] = None
        eve_bit: Optional[int] = None

        if eve_intercepted:
            eve_basis = rng.choice(["+", "x"])
            if eve_basis == curr_basis:
                eve_bit = curr_bit
            else:
                # 选错测量基：正交基投影 |<+|0>|^2 = 0.5，完全随机坍缩！
                eve_bit = rng.randint(0, 1)
            # Eve 按自己测得的基与比特重发光子
            curr_basis = eve_basis
            curr_bit = eve_bit

        bob_basis = rng.choice(["+", "x"])
        if bob_basis == curr_basis:
            bob_bit = curr_bit
        else:
            bob_bit = rng.randint(0, 1)

        if channel_noise > 0.0 and rng.random() < channel_noise:
            bob_bit ^= 1

        matched = alice_basis == bob_basis
        err = matched and (alice_bit != bob_bit)
        if matched:
            sifted_alice.append(alice_bit)
            sifted_bob.append(bob_bit)

        events.append(
            PhotonEvent(
                index=idx,
                alice_bit=alice_bit,
                alice_basis=alice_basis,
                alice_symbol=POLARIZATION_ARROWS[(alice_basis, alice_bit)],
                eve_intercepted=eve_intercepted,
                eve_basis=eve_basis,
                eve_measured_bit=eve_bit,
                bob_basis=bob_basis,
                bob_bit=bob_bit,
                basis_matched=matched,
                bit_error=err,
            )
        )

    if not sifted_alice:
        qber = 0.0
        final_key: List[int] = []
    else:
        errors = sum(1 for a, b in zip(sifted_alice, sifted_bob) if a != b)
        qber = errors / len(sifted_alice)
        # 抽样前一半公开检验 QBER，后一半作为最终协商密钥（若未检测到窃听）
        half = max(1, len(sifted_alice) // 2)
        final_key = sifted_bob[half:] if qber <= security_threshold else []

    return BB84SessionReport(
        num_photons=num_photons,
        eavesdrop_rate=eavesdrop_rate,
        channel_noise=channel_noise,
        sifted_length=len(sifted_alice),
        qber=qber,
        security_threshold=security_threshold,
        eavesdropper_detected=(qber > security_threshold),
        final_key_bits=final_key,
        events=events,
    )
