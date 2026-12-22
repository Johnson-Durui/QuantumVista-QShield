"""
示例 03：BB84 量子密钥分发协议与黑客窃听实时阻断
运行: python examples/03_bb84_quantum_security.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from quantumvista import run_bb84_protocol


def main() -> None:
    print("=== 场景 A：安全光纤量子信道 (无黑客潜伏) ===")
    safe_session = run_bb84_protocol(num_photons=512, eavesdrop_rate=0.0, channel_noise=0.01, seed=42)
    print(f"筛选同基比特数: {safe_session.sifted_length}, 量子误码率 QBER: {safe_session.qber:.2%}")
    print(f"窃听警报状态: {safe_session.eavesdropper_detected} -> 成功生成 {len(safe_session.final_key_bits)} 位安全量子密钥")
    payload = safe_session.encrypt_message("国盾量子干线：核心金融清算报文 ￥100,000,000")
    print(f"一次一密密文 (Hex): {payload['cipher_hex'][:48]}...")
    print(f"接收端无损解密结果: {payload['decrypted_text']}\n")

    print("=== 场景 B：黑客 Eve 开启 100% 截获-重发窃听攻击 ===")
    hacked_session = run_bb84_protocol(num_photons=512, eavesdrop_rate=1.0, channel_noise=0.01, seed=42)
    print(f"筛选同基比特数: {hacked_session.sifted_length}, 量子误码率 QBER: {hacked_session.qber:.2%} (理论期望 ~25%)")
    print(f"窃听警报状态: {hacked_session.eavesdropper_detected} -> 自动销毁本轮密钥并阻断业务传输！")


if __name__ == "__main__":
    main()
