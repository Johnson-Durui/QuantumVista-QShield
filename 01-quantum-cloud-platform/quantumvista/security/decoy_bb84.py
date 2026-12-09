"""
QuantumVista — Decoy-State Fiber BB84 QKD & GLLP Secret Key Rate Engine (诱骗态光纤量子密钥分发)
=================================================================================================

参考文献:
  Hoi-Kwong Lo, Xiongfeng Ma, and Kai Chen, "Decoy State Quantum Key Distribution",
  Physical Review Letters 94, 230504 (2005). (商用京沪干线等城域/干线光纤 QKD 核心协议)

解决的核心工业痛点:
  实用化 QKD 采用弱相干激光脉冲 (WCP)，光子数服从泊松分布 P(n|mu) = exp(-mu) * mu^n / n!。
  若窃听者 Eve 实施 **光子数分离攻击 (Photon-Number-Splitting, PNS)**：阻断部分单光子脉冲、从多光子脉冲中剥离一颗光子留存，
  传统 BB84 误码率依然为 0%，无法察觉窃听！
  本模块通过随机混发三种光强：信号态 (mu=0.5)、弱诱骗态 (nu=0.12)、真空态 (omega=0.0)，
  实时监控各光强增益 Q_mu, Q_nu 并用 Ma-Lo 解析下界公式紧凑估计单光子成码率 Y_1^L 与 GLLP 安全密钥率！
"""

from __future__ import annotations

import math
from typing import Dict, List


def binary_entropy(p: float) -> float:
    """香农二元熵函数 H_2(p) = -p log2(p) - (1-p) log2(1-p)."""
    if p <= 1e-12 or p >= 1.0 - 1e-12:
        return 0.0
    return -p * math.log2(p) - (1.0 - p) * math.log2(1.0 - p)


def analyze_decoy_state_bb84(
    distance_km: float = 50.0,
    fiber_loss_db_km: float = 0.20,
    detector_efficiency: float = 0.25,
    dark_count_prob: float = 1e-6,
    optical_misalignment_err: float = 0.012,
    mu_signal: float = 0.50,
    nu_decoy: float = 0.12,
    pns_attack_active: bool = False,
) -> Dict[str, object]:
    """
    计算指定光纤距离下的三强度诱骗态 BB84 增益、误码率、单光子下界 Y_1^L 以及渐近安全成码率 R_GLLP (bits/pulse)。
    支持开启 `pns_attack_active=True` 对比光子数分离攻击如何被诱骗态机制当场识破！
    """
    if not (0.0 < nu_decoy < mu_signal and nu_decoy + 1e-6 < mu_signal):
        raise ValueError("Decoy intensity nu must satisfy 0 < nu < mu.")

    # 光纤信道总透过率 eta = eta_det * 10^(-alpha * L / 10)
    channel_transmittance = 10.0 ** (-fiber_loss_db_km * distance_km / 10.0)
    eta = detector_efficiency * channel_transmittance
    y0 = 2.0 * dark_count_prob

    def yield_and_err_n(n: int) -> tuple[float, float]:
        if n == 0:
            return (y0, 0.5)
        if pns_attack_active:
            # PNS 攻击模型: Eve 严重压制 n=1 单光子脉冲通过率，同时对 n>=2 多光子脉冲使用低损超导旁路透明转发！
            if n == 1:
                yn = 0.05 * eta + y0
            else:
                yn = min(0.95, 4.5 * eta)
        else:
            yn = 1.0 - (1.0 - y0) * ((1.0 - eta) ** n)
        en = (0.5 * y0 + optical_misalignment_err * (yn - y0)) / max(1e-15, yn)
        return (yn, en)

    def gain_and_qber(intensity: float) -> tuple[float, float]:
        q_tot = 0.0
        qe_tot = 0.0
        for n in range(12):
            pn = math.exp(-intensity) * (intensity ** n) / math.factorial(n)
            yn, en = yield_and_err_n(n)
            q_tot += pn * yn
            qe_tot += pn * yn * en
        return (q_tot, qe_tot / max(1e-15, q_tot))

    q_mu, e_mu = gain_and_qber(mu_signal)
    q_nu, e_nu = gain_and_qber(nu_decoy)
    q_vac, _ = gain_and_qber(0.0)

    # Ma et al. (PRA 2005) 紧凑解析单光子产率下界 Y_1^L 与相位误码上界 e_1^U:
    denom = mu_signal * nu_decoy - nu_decoy * nu_decoy
    term = (
        q_nu * math.exp(nu_decoy)
        - q_mu * math.exp(mu_signal) * ((nu_decoy / mu_signal) ** 2)
        - ((mu_signal * mu_signal - nu_decoy * nu_decoy) / (mu_signal * mu_signal)) * q_vac
    )
    y1_lower = max(0.0, (mu_signal / denom) * term)
    q1_lower = mu_signal * math.exp(-mu_signal) * y1_lower

    if y1_lower <= 1e-12:
        e1_upper = 0.5
        secret_key_rate = 0.0
    else:
        e1_upper = min(0.5, max(0.0, (e_nu * q_nu * math.exp(nu_decoy) - 0.5 * q_vac) / (nu_decoy * y1_lower)))
        # GLLP 安全成码率公式 (含纠错协商效率因子 f_ec = 1.16 与基比对因子 q = 0.5)
        f_ec = 1.16
        raw_rate = 0.5 * (-q_mu * f_ec * binary_entropy(e_mu) + q1_lower * max(0.0, 1.0 - binary_entropy(e1_upper)))
        secret_key_rate = max(0.0, raw_rate)

    # 诚实信道理论单光子产率期望 y1_honest = eta + y0，若实测下界显著坍塌则判定遭受 PNS 攻击！
    expected_honest_y1 = eta + y0
    pns_anomaly_detected = (y1_lower < 0.45 * expected_honest_y1) or (secret_key_rate <= 0.0 and e_mu < 0.05 and distance_km < 90.0)

    return {
        "distance_km": distance_km,
        "signal_gain_Q_mu": q_mu,
        "decoy_gain_Q_nu": q_nu,
        "overall_qber_E_mu": e_mu,
        "single_photon_yield_lower_Y1L": y1_lower,
        "expected_honest_Y1": expected_honest_y1,
        "single_photon_error_upper_e1U": e1_upper,
        "gllp_secret_key_rate_per_pulse": secret_key_rate,
        "estimated_kbps_at_1ghz_clock": round(secret_key_rate * 1e6, 2),
        "pns_attack_detected": pns_anomaly_detected,
    }


def compute_qkd_rate_vs_distance(max_km: float = 140.0, step_km: float = 10.0) -> List[Dict[str, float]]:
    """计算 0 ~ max_km 光纤距离下的诱骗态安全成码率衰减曲线."""
    curve: List[Dict[str, float]] = []
    d = 0.0
    while d <= max_km + 1e-6:
        rep = analyze_decoy_state_bb84(distance_km=d)
        curve.append(
            {
                "distance_km": d,
                "secret_key_rate": float(rep["gllp_secret_key_rate_per_pulse"]),
                "kbps_at_1ghz": float(rep["estimated_kbps_at_1ghz_clock"]),
                "qber": float(rep["overall_qber_E_mu"]),
            }
        )
        d += step_km
    return curve
