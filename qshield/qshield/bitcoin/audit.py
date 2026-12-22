"""UTXO quantum-exposure auditor & Poisson mempool RBF quantum-sniping probability model.

Exposure tiers (defensive analysis only):
  AT_REST_PUBKEY_EXPOSED     — public key already on-chain (P2PK, P2TR output key, reused P2PKH/P2WPKH):
                               a CRQC can run Shor's ECDLP at leisure, no race required.
  MEMPOOL_EXPOSURE_ON_SPEND  — key hidden behind HASH160 until spent; the spend reveals the key in the
                               mempool and an attacker must derive it and RBF-replace before confirmation.
  QUANTUM_SAFE               — P2QRH commitment to a NIST PQC key (ML-DSA / SLH-DSA): no Shor exposure.

Mempool race model: block arrivals are Poisson with mean interval 600 s. A spend that must wait for
``k`` blocks confirms after an Erlang(k, 1/600) time T_c, so the attacker (Shor runtime t) wins with
P_snipe(t) = P(T_c > t) = sum_{i<k} e^{-t/600} (t/600)^i / i!.
"""

from __future__ import annotations

import math
from typing import Any

BLOCK_INTERVAL_SEC = 600.0
RACE_CURVE_POINTS_SEC: tuple[float, ...] = (
    30.0,
    60.0,
    120.0,
    180.0,
    300.0,
    420.0,
    600.0,
    900.0,
    1200.0,
    1800.0,
    3600.0,
    7200.0,
    14400.0,
    28800.0,
    43200.0,
    86400.0,
)

SUPPORTED_SCRIPT_TYPES = ("P2PK", "P2PKH", "P2SH", "P2WPKH", "P2WSH", "P2TR", "P2QRH")


def erlang_survival(t_sec: float, k_blocks: int, interval_sec: float = BLOCK_INTERVAL_SEC) -> float:
    """P(confirmation time > t) when k Poisson block arrivals (mean interval) are required."""
    t = max(0.0, float(t_sec))
    k = max(1, int(k_blocks))
    lam_t = t / interval_sec
    term = math.exp(-lam_t)
    total = term
    for i in range(1, k):
        term *= lam_t / i
        total += term
    return min(1.0, max(0.0, total))


def blocks_to_confirm(congestion_multiplier: float) -> int:
    """Blocks a fee-competitive spend waits for: 1 in a clear mempool, more under congestion."""
    return max(1, int(math.ceil(float(congestion_multiplier) - 1e-9)))


def congested_blocks(congestion_multiplier: float) -> int:
    return max(3, int(math.ceil(3.0 * float(congestion_multiplier) - 1e-9)))


def poisson_snipe_prob(t_sec: float, mean_window_sec: float = BLOCK_INTERVAL_SEC) -> float:
    """P(block confirmation time T_c > t) = exp(-t / (600 * k)) under Poisson block/fee-queue window."""
    t = max(0.0, float(t_sec))
    window = max(1.0, float(mean_window_sec))
    return min(1.0, max(0.0, math.exp(-t / window)))


def snipe_probability(shor_time_sec: float, congestion_multiplier: float = 1.0) -> float:
    mult = max(0.1, float(congestion_multiplier))
    return poisson_snipe_prob(shor_time_sec, BLOCK_INTERVAL_SEC * mult)


def mempool_race_curve(congestion_multiplier: float = 1.0) -> list[dict[str, float]]:
    cong_mult = max(6.0, float(congestion_multiplier))
    return [
        {
            "shor_runtime_sec": t,
            "normal_mempool_snipe_prob": round(poisson_snipe_prob(t, BLOCK_INTERVAL_SEC), 6),
            "congested_mempool_snipe_prob": round(poisson_snipe_prob(t, BLOCK_INTERVAL_SEC * cong_mult), 6),
        }
        for t in RACE_CURVE_POINTS_SEC
    ]


def classify_utxo(script_type: str, pubkey_reused: bool) -> tuple[str, str, bool]:
    """Return (exposure_class, risk_level, shor_exposed_now)."""
    st = script_type.upper()
    if st == "P2QRH":
        return "QUANTUM_SAFE", "SAFE", False
    if st == "P2PK":
        return "AT_REST_PUBKEY_EXPOSED", "CRITICAL", True
    if st == "P2TR":
        return "AT_REST_PUBKEY_EXPOSED", "HIGH", True
    if pubkey_reused:
        return "AT_REST_PUBKEY_EXPOSED", "CRITICAL", True
    return "MEMPOOL_EXPOSURE_ON_SPEND", "MEDIUM", False


MIGRATION_ACTIONS: dict[str, str] = {
    "P2PK": "裸公钥已上链：立即以 BIP-340 + ML-DSA-65 混合见证迁移至 P2QRH 抗量子金库（最高优先级）",
    "P2TR": "Taproot 输出密钥为链上 x-only 公钥：在 CRQC 出现前迁移至 P2QRH，或采用 commit-reveal 抗量子脚本路径",
    "REUSED": "地址重用已暴露公钥：停止重用，尽快迁移至一次性 P2QRH 地址",
    "FRESH": "公钥受 HASH160 保护：保持不重用；花费时使用高费率/私有中继缩短内存池窗口，并规划 P2QRH 迁移",
    "P2QRH": "已处于 SHA3-256 承诺 + NIST PQC 保护：保持密钥轮换与审计即可",
}


def audit_utxos(
    utxos: list[dict[str, Any]],
    qpu_shor_time_sec: float = 420.0,
    mempool_congestion_multiplier: float = 1.0,
) -> dict[str, Any]:
    snipe_p = snipe_probability(qpu_shor_time_sec, mempool_congestion_multiplier)
    findings: list[dict[str, Any]] = []
    total = at_rest = mempool = safe = 0.0
    weighted_risk = 0.0
    for u in utxos:
        st = str(u.get("script_type", "P2WPKH")).upper()
        if st not in SUPPORTED_SCRIPT_TYPES:
            raise ValueError(f"不支持的脚本类型：{st}（支持 {', '.join(SUPPORTED_SCRIPT_TYPES)}）")
        amount = float(u.get("btc_amount", 0.0))
        if amount < 0 or not math.isfinite(amount):
            raise ValueError("btc_amount 必须为非负有限数")
        reused = bool(u.get("pubkey_reused", u.get("address_reused", False)))
        exposure, risk, exposed_now = classify_utxo(st, reused)
        total += amount
        if exposure == "AT_REST_PUBKEY_EXPOSED":
            at_rest += amount
            weighted_risk += amount
            prob_on_spend = 1.0
        elif exposure == "MEMPOOL_EXPOSURE_ON_SPEND":
            mempool += amount
            weighted_risk += amount * snipe_p
            prob_on_spend = snipe_p
            if snipe_p < 0.05:
                risk = "LOW"
        else:
            safe += amount
            prob_on_spend = 0.0
        if st == "P2QRH":
            action = MIGRATION_ACTIONS["P2QRH"]
        elif st in ("P2PK", "P2TR"):
            action = MIGRATION_ACTIONS[st]
        else:
            action = MIGRATION_ACTIONS["REUSED" if reused else "FRESH"]
        findings.append(
            {
                "label": str(u.get("label", st)),
                "script_type": st,
                "address": str(u.get("address", "")),
                "btc_amount": round(amount, 8),
                "pubkey_reused": reused,
                "exposure_class": exposure,
                "risk_level": risk,
                "shor_exposed_now": exposed_now,
                "snipe_prob_on_spend": round(prob_on_spend, 6),
                "migration_action": action,
            }
        )
    score = round(100.0 * weighted_risk / total, 2) if total > 0 else 0.0
    return {
        "summary": {
            "total_btc": round(total, 8),
            "at_rest_vulnerable_btc": round(at_rest, 8),
            "mempool_snipe_vulnerable_btc": round(mempool, 8),
            "quantum_safe_btc": round(safe, 8),
            "portfolio_risk_score": score,
            "mempool_snipe_probability": round(snipe_p, 6),
            "qpu_shor_time_sec": float(qpu_shor_time_sec),
            "mempool_congestion_multiplier": float(mempool_congestion_multiplier),
            "blocks_to_confirm": blocks_to_confirm(mempool_congestion_multiplier),
            "utxo_count": len(findings),
        },
        "mempool_race_curve": mempool_race_curve(mempool_congestion_multiplier),
        "findings": findings,
    }
