"""SegWit weight / vbyte calculator for classical and BIP-360 / P2QRH post-quantum Bitcoin spends.

Model: canonical 1-input / 2-output transaction (BIP-141 weight = 4 x base bytes + witness bytes,
vbytes = ceil(weight / 4), consensus block limit 4,000,000 WU).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

BLOCK_WEIGHT_LIMIT = 4_000_000

# (pk_bytes, sig_bytes) per NIST FIPS 204 / 205 and Bitcoin standards
PQC_SIZES: dict[str, tuple[int, int]] = {
    "ML-DSA-44": (1312, 2420),
    "ML-DSA-65": (1952, 3309),
    "ML-DSA-87": (2592, 4627),
    "SLH-DSA-SHAKE-128s": (32, 7856),
    "SLH-DSA-SHAKE-128f": (32, 17088),
}

OUTPUT_SPK_LEN: dict[str, int] = {
    "P2PKH": 25,
    "P2WPKH": 22,
    "P2TR": 34,
    "P2QRH": 34,
}


def varint_len(n: int) -> int:
    if n < 0xFD:
        return 1
    if n <= 0xFFFF:
        return 3
    if n <= 0xFFFFFFFF:
        return 5
    return 9


def push_len(n: int) -> int:
    """Bytes for a witness stack item (compact-size length prefix + payload)."""
    return varint_len(n) + n


@dataclass(frozen=True)
class TxWeight:
    input_type: str
    base_bytes: int
    witness_bytes: int

    @property
    def weight(self) -> int:
        return 4 * self.base_bytes + self.witness_bytes

    @property
    def vbytes(self) -> int:
        return math.ceil(self.weight / 4)

    @property
    def max_tx_per_block(self) -> int:
        return BLOCK_WEIGHT_LIMIT // self.weight

    def as_dict(self) -> dict[str, int | str]:
        return {
            "input_type": self.input_type,
            "base_bytes": self.base_bytes,
            "witness_bytes": self.witness_bytes,
            "weight_wu": self.weight,
            "vbytes": self.vbytes,
            "max_tx_per_4mb_block": self.max_tx_per_block,
        }


def _base_bytes(script_sig_len: int, outputs: int, output_spk_len: int) -> int:
    tx_in = 36 + varint_len(script_sig_len) + script_sig_len + 4
    tx_out = outputs * (8 + varint_len(output_spk_len) + output_spk_len)
    return 4 + varint_len(1) + tx_in + varint_len(outputs) + tx_out + 4


def spend_weight(
    input_type: str,
    pqc_alg: str | None = None,
    outputs: int = 2,
    output_type: str | None = None,
) -> TxWeight:
    """Weight of a 1-in/N-out transaction spending ``input_type``.

    input_type: P2PKH | P2WPKH | P2TR | P2QRH-PQC (PQC-only) | P2QRH-HYBRID (Schnorr + PQC)
    """
    ecdsa_der_sig = 72  # 71-byte typical DER + 1 sighash-type byte (upper bound 73)
    out_type = output_type or ("P2PKH" if input_type == "P2PKH" else "P2WPKH" if input_type == "P2WPKH" else "P2TR")
    spk = OUTPUT_SPK_LEN.get(out_type, 34)
    if input_type == "P2PKH":
        script_sig = 1 + ecdsa_der_sig + 1 + 33
        return TxWeight(input_type, _base_bytes(script_sig, outputs, spk), 0)
    if input_type == "P2WPKH":
        witness = 2 + varint_len(2) + push_len(ecdsa_der_sig) + push_len(33)
        return TxWeight(input_type, _base_bytes(0, outputs, spk), witness)
    if input_type == "P2TR":
        witness = 2 + varint_len(1) + push_len(64)
        return TxWeight(input_type, _base_bytes(0, outputs, spk), witness)
    if pqc_alg is None or pqc_alg not in PQC_SIZES:
        raise ValueError(f"P2QRH 需要指定受支持的 PQC 算法：{pqc_alg}")
    pk_b, sig_b = PQC_SIZES[pqc_alg]
    if input_type == "P2QRH-PQC":
        witness = 2 + varint_len(2) + push_len(sig_b) + push_len(pk_b)
        return TxWeight(f"P2QRH-{pqc_alg}", _base_bytes(0, outputs, spk), witness)
    if input_type == "P2QRH-HYBRID":
        # witness stack: [schnorr_sig(64), xonly_pk(32), pqc_sig, pqc_pk]
        witness = 2 + varint_len(4) + push_len(64) + push_len(32) + push_len(sig_b) + push_len(pk_b)
        return TxWeight(f"P2QRH-Schnorr+{pqc_alg}", _base_bytes(0, outputs, spk), witness)
    raise ValueError(f"未知输入类型：{input_type}")


def scheme_comparison(verify_us: dict[str, float] | None = None) -> list[dict[str, object]]:
    """Schnorr / ECDSA vs ML-DSA / SLH-DSA witness size & 4 MWU block-capacity trade-off table."""
    vu = verify_us or {}
    rows: list[tuple[str, str, int, int, TxWeight, bool, str]] = [
        ("ECDSA-secp256k1 (P2WPKH)", "SEC 2 / RFC 6979 / BIP-143", 33, 72, spend_weight("P2WPKH", output_type="P2TR"), False, "ecdsa"),
        ("Schnorr BIP-340 (P2TR key-path)", "BIP-340 / BIP-341", 32, 64, spend_weight("P2TR"), False, "schnorr"),
        ("ML-DSA-44 (P2QRH)", "NIST FIPS 204", 1312, 2420, spend_weight("P2QRH-PQC", "ML-DSA-44"), True, "ML-DSA-44"),
        ("ML-DSA-65 (P2QRH)", "NIST FIPS 204", 1952, 3309, spend_weight("P2QRH-PQC", "ML-DSA-65"), True, "ML-DSA-65"),
        ("SLH-DSA-128s / FIPS 205 SHAKE (P2QRH)", "NIST FIPS 205", 32, 7856, spend_weight("P2QRH-PQC", "SLH-DSA-SHAKE-128s"), True, "SLH-DSA-SHAKE-128s"),
        ("Hybrid Schnorr + ML-DSA-44 (P2QRH)", "BIP-340 + FIPS 204 + BIP-360", 32 + 1312, 64 + 2420,
         spend_weight("P2QRH-HYBRID", "ML-DSA-44"), True, "hybrid:ML-DSA-44"),
        ("Hybrid Schnorr + ML-DSA-65 (P2QRH)", "BIP-340 + FIPS 204 + BIP-360", 32 + 1952, 64 + 3309,
         spend_weight("P2QRH-HYBRID", "ML-DSA-65"), True, "hybrid:ML-DSA-65"),
        ("Hybrid Schnorr + SLH-DSA-128s (P2QRH)", "BIP-340 + FIPS 205 + BIP-360", 32 + 32, 64 + 7856,
         spend_weight("P2QRH-HYBRID", "SLH-DSA-SHAKE-128s"), True, "hybrid:SLH-DSA-SHAKE-128s"),
    ]
    out: list[dict[str, object]] = []
    for scheme, standard, pk_b, sig_b, tw, qsafe, key in rows:
        if key.startswith("hybrid:"):
            alg = key.split(":", 1)[1]
            v = vu.get("schnorr", 0.0) + vu.get(alg, 0.0)
        else:
            v = vu.get(key, 0.0)
        out.append(
            {
                "scheme": scheme,
                "standard": standard,
                "pubkey_bytes": pk_b,
                "sig_bytes": sig_b,
                "witness_bytes": tw.witness_bytes,
                "weight_wu": tw.weight,
                "segwit_vbytes": tw.vbytes,
                "max_tx_per_4mb_block": tw.max_tx_per_block,
                "quantum_safe": qsafe,
                "verify_us": round(float(v), 2),
            }
        )
    return out
