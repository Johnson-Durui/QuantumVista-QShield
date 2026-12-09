"""BitcoinQuantumService — orchestrates Engine 7 for the REST API, CLI ``doctor``/``demo``/``bench`` & examples."""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from typing import TYPE_CHECKING, Any

from qshield.bitcoin import audit as audit_mod
from qshield.bitcoin import encoding as enc
from qshield.bitcoin import reference as ref
from qshield.bitcoin import weights as wt
from qshield.bitcoin.native import PQC_STANDARDS, BitcoinNative, canonical_pqc_alg

if TYPE_CHECKING:
    from qshield.core.native_bridge import NativePQCCore

ENGINE_NAME = "QShield C++20 Engine 7 · secp256k1 ECDSA / BIP-340 Schnorr + BIP-360 P2QRH Hybrid PQC"
ENGINE_ID = "bitcoin_secp256k1_pqc"

DESTINATION_TYPES: dict[str, str] = {
    "P2QRH-ML-DSA-65": "ML-DSA-65",
    "P2QRH-ML-DSA-44": "ML-DSA-44",
    "P2QRH-SLH-DSA-128s": "SLH-DSA-SHAKE-128s",
}
TAMPER_MODES = ("none", "classical_sig", "pqc_sig", "sighash")
TAMPER_ERROR_CODES: dict[str, str] = {
    "classical_sig": "E_CLASSICAL_SCHNORR_SIG_INVALID",
    "pqc_sig": "E_PQC_SIG_INVALID",
    "sighash": "E_SIGHASH_BINDING_MISMATCH",
}

# Block #9 coinbase output (first-ever P2PK coins, later spent to Hal Finney in block #170)
SATOSHI_BLOCK9_PUBKEY_HEX = (
    "0411db93e1dcdb8a016b49840f8c53bc1eb68a382e97b1482ecad7b148a6909a5c"
    "b2e0eaddfb84ccf9744464f82e160bfa9b8b64f9d4c03f999b8643f656b412a3"
)
# BIP-341 wallet test vector key-path internal key (scriptPubKey #0)
BIP341_INTERNAL_KEY_HEX = "d6889cb081036e0faefa3a35157ad71086b123b2b144b649798b494c300a961d"

SIGHASH_TAG = b"QShield/P2QRH/v1/sighash"


def _risk_rank(level: str) -> int:
    return {"SAFE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}.get(level, 2)


class BitcoinQuantumService:
    """High-level Bitcoin quantum-exposure & P2QRH hybrid-migration service backed by C++20 Engine 7."""

    def __init__(self, core: NativePQCCore) -> None:
        self.core = core
        self._verify_us_cache: dict[str, float] | None = None
        self._bench_cache: dict[str, Any] | None = None
        self._preset_cache: list[dict[str, Any]] | None = None

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @property
    def native(self) -> BitcoinNative | None:
        return getattr(self.core, "bitcoin", None)

    @property
    def loaded(self) -> bool:
        return self.native is not None

    def _require_native(self) -> BitcoinNative:
        nat = self.native
        if nat is None:
            raise RuntimeError("C++20 Engine 7 (bitcoin_secp256k1_pqc) 未加载：请先运行 python cpp_core/build_native.py")
        return nat

    def _sha256d(self, data: bytes) -> bytes:
        nat = self.native
        return nat.sha256d(data) if nat else hashlib.sha256(hashlib.sha256(data).digest()).digest()

    def _hash160(self, data: bytes) -> bytes:
        nat = self.native
        if nat:
            return nat.hash160(data)
        return hashlib.new("ripemd160", hashlib.sha256(data).digest()).digest()

    def _pubkeys(self, seckey: bytes) -> tuple[bytes, bytes, bytes]:
        nat = self.native
        return nat.pubkey(seckey) if nat else ref.pubkey_formats(seckey)

    def _tweak(self, xonly: bytes) -> tuple[bytes, int]:
        nat = self.native
        return nat.taproot_tweak(xonly) if nat else ref.taproot_tweak(xonly)

    @staticmethod
    def _random_seckey() -> bytes:
        while True:
            k = secrets.token_bytes(32)
            if 1 <= int.from_bytes(k, "big") < ref.N:
                return k

    @staticmethod
    def _pqc_seed(alg: str, material: bytes) -> bytes:
        return hashlib.shake_256(b"QShield/P2QRH/v1/pqc-seed|" + alg.encode("utf-8") + b"|" + material).digest(64)

    # ------------------------------------------------------------------
    # KATs, timings & status
    # ------------------------------------------------------------------
    def kat_report(self) -> dict[str, Any]:
        nat = self.native
        if nat is None:
            return {"total": 0, "passed": 0, "suites": [], "rc": -4}
        return nat.kat_selftest()

    def kat_suites(self) -> list[dict[str, Any]]:
        rep = self.kat_report()
        return [
            {
                "suite": s.get("suite", ""),
                "passed": bool(s.get("ok", False)),
                "detail": f"{s.get('passed', 0)}/{s.get('total', 0)} 向量通过 · {s.get('detail', '')}",
                "checks_passed": int(s.get("passed", 0)),
                "checks_total": int(s.get("total", 0)),
            }
            for s in rep.get("suites", [])
        ]

    def measured_verify_us(self) -> dict[str, float]:
        """Live single-thread verify latencies (µs) for the scheme-comparison table (cached per process)."""
        if self._verify_us_cache is not None:
            return self._verify_us_cache
        nat = self.native
        if nat is None:
            return {}
        bench = nat.batch_bench(40, 0)
        out: dict[str, float] = {"ecdsa": bench["ecdsa_verify_us"], "schnorr": bench["schnorr_verify_us"]}
        sighash = nat.sha256d(b"QShield verify-latency probe")
        seckey = hashlib.sha256(b"QShield/verify-probe").digest()
        for alg in ("ML-DSA-44", "ML-DSA-65", "SLH-DSA-SHAKE-128s"):
            pk, sk = nat.pqc_keygen(alg, self._pqc_seed(alg, b"verify-probe"))
            res = nat.hybrid_sign(alg, seckey, sk, pk, sighash, b"\x00" * 32)
            reps = 5
            t0 = time.perf_counter()
            for _ in range(reps):
                nat.hybrid_verify(alg, res["xonly_pubkey"], pk, res["commitment"], sighash, res["schnorr_sig"], res["pqc_sig"])
            hybrid_us = (time.perf_counter() - t0) * 1e6 / reps
            out[alg] = round(max(1.0, hybrid_us - out["schnorr"]), 2)
        self._bench_cache = bench
        self._verify_us_cache = out
        return out

    def status(self) -> dict[str, Any]:
        rep = self.kat_report()
        suites = self.kat_suites()
        verify_us = self.measured_verify_us()
        total = int(rep.get("total", 0))
        passed = int(rep.get("passed", 0))
        return {
            "engine_loaded": self.loaded,
            "engine_id": ENGINE_ID,
            "engine_name": ENGINE_NAME,
            "engine_version": "2.0.0",
            "kats_total": total,
            "kats_passed": passed,
            "all_passed": self.loaded and total > 0 and passed == total,
            "kat_suites": suites,
            "scheme_comparison": wt.scheme_comparison(verify_us),
            "benchmark": self._bench_cache or {},
            "standards": [
                "NIST FIPS 180-4 SHA-256", "ISO/IEC 10118-3 RIPEMD-160", "SEC 2 secp256k1", "RFC 6979",
                "BIP-340", "BIP-341", "BIP-173", "BIP-350", "BIP-360 (draft P2QRH)", "NIST FIPS 202 SHA3-256",
                "NIST FIPS 204 ML-DSA", "NIST FIPS 205 SLH-DSA",
            ],
        }

    # ------------------------------------------------------------------
    # Key generation & address exposure matrix
    # ------------------------------------------------------------------
    def keygen_addresses(self, private_key_hex: str | None = None, pqc_alg: str = "ML-DSA-65") -> dict[str, Any]:
        nat = self._require_native()
        alg = canonical_pqc_alg(pqc_alg)
        if alg not in ("ML-DSA-44", "ML-DSA-65", "SLH-DSA-SHAKE-128s", "SLH-DSA-SHAKE-128f", "ML-DSA-87"):
            raise ValueError(f"不支持的 PQC 算法：{pqc_alg}")
        if private_key_hex:
            hx = private_key_hex.strip().lower().removeprefix("0x")
            try:
                seckey = bytes.fromhex(hx)
            except ValueError as exc:
                raise ValueError("private_key_hex 必须为 64 位十六进制字符串") from exc
            if len(seckey) != 32:
                raise ValueError("private_key_hex 必须为 32 字节（64 个十六进制字符）")
        else:
            seckey = self._random_seckey()
        c33, u65, x32 = nat.pubkey(seckey)  # raises ValueError if outside [1, n-1]
        h160 = nat.hash160(c33)
        out_x, parity = nat.taproot_tweak(x32)
        pqc_pk, _pqc_sk = nat.pqc_keygen(alg, self._pqc_seed(alg, seckey))
        commit = nat.p2qrh_commitment(alg, pqc_pk)

        p2pk_spk = enc.p2pk_script(u65)
        p2pkh = enc.p2pkh_address(h160, nat.sha256d)
        p2wpkh = enc.p2wpkh_address(h160)
        p2tr = enc.p2tr_address(out_x)
        p2qrh = enc.p2qrh_address(commit)
        pqc_name = alg.replace("SLH-DSA-SHAKE-", "SLH-DSA-")
        formats = [
            {
                "format_id": "P2PK",
                "label": "P2PK（中本聪早期裸公钥）",
                "address_or_script": p2pk_spk.hex(),
                "script_pubkey_hex": p2pk_spk.hex(),
                "pubkey_exposed_at_rest": True,
                "at_rest_attack": "Shor ECDLP：65 字节裸公钥永久暴露在链上，CRQC 可离线恢复私钥",
                "in_transit_attack": "无需抢跑——公钥自创建起即已暴露",
                "risk_level": "CRITICAL",
                "recommendation": "最高优先级迁移至 P2QRH（BIP-340 + ML-DSA-65 混合见证）",
            },
            {
                "format_id": "P2PKH",
                "label": "P2PKH（1... Base58Check）",
                "address_or_script": p2pkh,
                "script_pubkey_hex": enc.p2pkh_script(h160).hex(),
                "pubkey_exposed_at_rest": False,
                "at_rest_attack": "仅暴露 HASH160：Grover 原像搜索约 2^80 次量子查询，不可行",
                "in_transit_attack": "花费时公钥进入内存池：Shor 须在约 600 s 出块窗口内完成并 RBF 抢跑",
                "risk_level": "MEDIUM",
                "recommendation": "严禁地址重用；花费即迁移至 P2QRH",
            },
            {
                "format_id": "P2WPKH",
                "label": "P2WPKH（bc1q... SegWit v0 / BIP-173 Bech32）",
                "address_or_script": p2wpkh,
                "script_pubkey_hex": enc.p2wpkh_script(h160).hex(),
                "pubkey_exposed_at_rest": False,
                "at_rest_attack": "仅暴露 HASH160：Grover 平方加速后仍约 2^80，不可行",
                "in_transit_attack": "见证中揭示 33 字节公钥：600 s 内存池抢跑窗口（拥堵时更长）",
                "risk_level": "MEDIUM",
                "recommendation": "严禁地址重用；规划 P2QRH 迁移",
            },
            {
                "format_id": "P2TR",
                "label": "P2TR Taproot（bc1p... SegWit v1 / BIP-350 Bech32m）",
                "address_or_script": p2tr,
                "script_pubkey_hex": enc.p2tr_script(out_x).hex(),
                "pubkey_exposed_at_rest": True,
                "at_rest_attack": "BIP-341 输出密钥 Q=P+tG 以 32 字节 x-only 形式直接写入 scriptPubKey：Shor ECDLP 可离线攻击",
                "in_transit_attack": "无需抢跑——密钥路径公钥在链上静态暴露",
                "risk_level": "HIGH",
                "recommendation": "在 CRQC 出现前迁移至 P2QRH；或冻结密钥路径仅保留抗量子脚本路径",
            },
            {
                "format_id": "P2QRH",
                "label": f"P2QRH（BIP-360 草案，SHA3-256 承诺 + {pqc_name} 抗量子金库，bc1r... SegWit v3）",
                "address_or_script": p2qrh,
                "script_pubkey_hex": enc.p2qrh_script(commit).hex(),
                "pubkey_exposed_at_rest": False,
                "at_rest_attack": "链上仅有 32 字节 SHA3-256 承诺：Grover 上限 2^128，无 Shor 攻击面",
                "in_transit_attack": f"花费时揭示 {pqc_name} 公钥：格/哈希签名无已知多项式量子攻击",
                "risk_level": "SAFE",
                "recommendation": "目标格式：保持 BIP-340 + PQC 双签名混合见证与密钥轮换",
            },
        ]
        pqc_display = alg.replace("SLH-DSA-SHAKE-", "SLH-DSA-")
        return {
            "engine": ENGINE_ID,
            "native_cpp20": True,
            "private_key_hex": seckey.hex(),
            "compressed_pubkey_hex": c33.hex(),
            "uncompressed_pubkey_hex": u65.hex(),
            "xonly_pubkey_hex": x32.hex(),
            "taproot_output_key_hex": out_x.hex(),
            "taproot_output_parity": parity,
            "hash160_hex": h160.hex(),
            "pqc_alg": pqc_display,
            "pqc_alg_canonical": alg,
            "pqc_standard": PQC_STANDARDS[alg],
            "pqc_pubkey_bytes": len(pqc_pk),
            "pqc_commitment_sha3_256": commit.hex(),
            "formats": formats,
        }

    # ------------------------------------------------------------------
    # UTXO portfolio audit
    # ------------------------------------------------------------------
    def default_utxo_preset(self) -> list[dict[str, Any]]:
        if self._preset_cache is not None:
            return [dict(u) for u in self._preset_cache]
        sat_pk = bytes.fromhex(SATOSHI_BLOCK9_PUBKEY_HEX)
        sat_addr = enc.p2pkh_address(self._hash160(sat_pk), self._sha256d)
        tr_out, _ = self._tweak(bytes.fromhex(BIP341_INTERNAL_KEY_HEX))

        def demo_c33(tag: bytes) -> bytes:
            return self._pubkeys(hashlib.sha256(b"QShield/demo|" + tag).digest())[0]

        hot = enc.p2pkh_address(self._hash160(demo_c33(b"exchange-hot-wallet")), self._sha256d)
        reused_sw = enc.p2wpkh_address(self._hash160(demo_c33(b"reused-segwit")))
        cold = enc.p2wpkh_address(self._hash160(demo_c33(b"cold-storage")))
        nat = self.native
        if nat is not None:
            vault_pk, _ = nat.pqc_keygen("ML-DSA-65", self._pqc_seed("ML-DSA-65", b"demo-vault"))
            vault_commit = nat.p2qrh_commitment("ML-DSA-65", vault_pk)
        else:
            vault_commit = hashlib.sha3_256(b"QShield/demo|p2qrh-vault").digest()
        preset = [
            {"label": "中本聪 Block #9 Coinbase（P2PK 裸公钥）", "script_type": "P2PK", "address": sat_addr,
             "btc_amount": 50.0, "pubkey_reused": False, "address_reused": False},
            {"label": "Taproot 钱包（bc1p x-only 输出密钥）", "script_type": "P2TR", "address": enc.p2tr_address(tr_out),
             "btc_amount": 12.5, "pubkey_reused": False, "address_reused": False},
            {"label": "交易所热钱包（1... 地址重用）", "script_type": "P2PKH", "address": hot,
             "btc_amount": 85.0, "pubkey_reused": True, "address_reused": True},
            {"label": "个人 SegWit 钱包（bc1q 地址重用）", "script_type": "P2WPKH", "address": reused_sw,
             "btc_amount": 4.2, "pubkey_reused": True, "address_reused": True},
            {"label": "冷存储金库（bc1q 从未花费）", "script_type": "P2WPKH", "address": cold,
             "btc_amount": 120.0, "pubkey_reused": False, "address_reused": False},
            {"label": "P2QRH 抗量子金库（SHA3-256 + ML-DSA-65）", "script_type": "P2QRH",
             "address": enc.p2qrh_address(vault_commit), "btc_amount": 50.0, "pubkey_reused": False, "address_reused": False},
        ]
        self._preset_cache = preset
        return [dict(u) for u in preset]

    def audit_utxos(
        self,
        utxos: list[dict[str, Any]] | None = None,
        qpu_shor_time_sec: float = 420.0,
        mempool_congestion_multiplier: float = 1.0,
    ) -> dict[str, Any]:
        items = utxos if utxos else self.default_utxo_preset()
        report = audit_mod.audit_utxos(items, qpu_shor_time_sec, mempool_congestion_multiplier)
        report["findings"].sort(key=lambda f: (-_risk_rank(f["risk_level"]), -f["btc_amount"]))
        report["preset_used"] = not utxos
        report["model"] = {
            "block_interval_sec": audit_mod.BLOCK_INTERVAL_SEC,
            "normal_blocks_to_confirm": 1,
            "congested_blocks_to_confirm": audit_mod.congested_blocks(mempool_congestion_multiplier),
            "formula": "P_snipe(t) = exp(-t / (600 * k))  (Poisson confirmation race)",
        }
        return report

    # ------------------------------------------------------------------
    # BIP-360 / P2QRH hybrid migration signing with 1-bit tamper drills
    # ------------------------------------------------------------------
    def hybrid_migrate(
        self,
        utxo_txid: str,
        vout: int = 0,
        amount_btc: float = 1.0,
        destination_type: str = "P2QRH-ML-DSA-65",
        tamper_mode: str = "none",
    ) -> dict[str, Any]:
        nat = self._require_native()
        if destination_type not in DESTINATION_TYPES:
            raise ValueError(f"destination_type 必须为 {', '.join(DESTINATION_TYPES)}")
        if tamper_mode not in TAMPER_MODES:
            raise ValueError(f"tamper_mode 必须为 {', '.join(TAMPER_MODES)}")
        txid_hex = (utxo_txid.strip().lower().removeprefix("0x")
                    or "0437cd7f8525ceed2324359c2d0ba26006d92d856a9c20fa0241106ee5a597c9")
        try:
            txid = bytes.fromhex(txid_hex)
        except ValueError as exc:
            raise ValueError("utxo_txid 必须为 64 位十六进制字符串") from exc
        if len(txid) != 32:
            raise ValueError("utxo_txid 必须为 32 字节（64 个十六进制字符）")
        if not (0 <= int(vout) <= 0xFFFFFFFF):
            raise ValueError("vout 超出范围")
        amount_sats = int(round(float(amount_btc) * 100_000_000))
        if amount_sats <= 0 or amount_sats > 21_000_000 * 100_000_000:
            raise ValueError("amount_btc 必须在 (0, 21,000,000] 范围内")

        alg = DESTINATION_TYPES[destination_type]
        seckey = self._random_seckey()
        pqc_pk, pqc_sk = nat.pqc_keygen(alg)
        commit = nat.p2qrh_commitment(alg, pqc_pk)
        dest_spk = enc.p2qrh_script(commit)
        hybrid_w = wt.spend_weight("P2QRH-HYBRID", alg, outputs=1, output_type="P2QRH")
        fee_sats = hybrid_w.vbytes * 10
        preimage = (
            SIGHASH_TAG
            + txid[::-1]
            + int(vout).to_bytes(4, "little")
            + amount_sats.to_bytes(8, "little")
            + max(0, amount_sats - fee_sats).to_bytes(8, "little")
            + bytes([len(dest_spk)]) + dest_spk
        )
        sighash = nat.sha256d(preimage)

        t0 = time.perf_counter()
        signed = nat.hybrid_sign(alg, seckey, pqc_sk, pqc_pk, sighash)
        sign_ms = (time.perf_counter() - t0) * 1000.0

        ssig = bytearray(signed["schnorr_sig"])
        psig = bytearray(signed["pqc_sig"])
        verify_sighash = bytearray(sighash)
        if tamper_mode == "classical_sig":
            ssig[17] ^= 0x01
        elif tamper_mode == "pqc_sig":
            psig[len(psig) // 2] ^= 0x01
        elif tamper_mode == "sighash":
            verify_sighash[0] ^= 0x01

        t0 = time.perf_counter()
        ver = nat.hybrid_verify(
            alg, signed["xonly_pubkey"], pqc_pk, signed["commitment"], bytes(verify_sighash), bytes(ssig), bytes(psig)
        )
        verify_ms = (time.perf_counter() - t0) * 1000.0

        overall = bool(ver["valid"])
        if overall:
            error_code = None
        elif tamper_mode in TAMPER_ERROR_CODES:
            error_code = TAMPER_ERROR_CODES[tamper_mode]
        elif not ver["commitment_ok"]:
            error_code = "E_P2QRH_COMMITMENT_MISMATCH"
        elif not ver["classical_ok"]:
            error_code = "E_CLASSICAL_SCHNORR_SIG_INVALID"
        else:
            error_code = "E_PQC_SIG_INVALID"

        legacy_w = wt.spend_weight("P2WPKH", outputs=1, output_type="P2WPKH")
        msg_zh = (
            f"C++20 原生双重验真通过：BIP-340 Schnorr 与 {alg} 均通过 SHA3-256 承诺锚点校验"
            if overall
            else f"C++20 原生防篡改拦截生效（{tamper_mode} -> {error_code}）：混合见证交易已被拒绝"
        )
        return {
            "migration_id": f"mig-{uuid.uuid4().hex[:12]}",
            "message_zh": msg_zh,
            "engine": ENGINE_ID,
            "native_cpp20": True,
            "utxo_txid": txid_hex,
            "vout": int(vout),
            "amount_btc": amount_sats / 100_000_000,
            "destination_type": destination_type,
            "destination_address": enc.p2qrh_address(commit),
            "destination_script_hex": dest_spk.hex(),
            "sighash_sha256d_hex": sighash.hex(),
            "classical_scheme": "BIP-340 Schnorr (secp256k1 x-only)",
            "classical_pubkey_hex": signed["xonly_pubkey"].hex(),
            "classical_sig_hex": bytes(ssig).hex(),
            "classical_sig_bytes": len(ssig),
            "classical_verified": bool(ver["classical_ok"]),
            "pqc_scheme": f"{PQC_STANDARDS[alg]} {alg}",
            "pqc_pubkey_bytes": len(pqc_pk),
            "pqc_sig_bytes": len(psig),
            "pqc_sig_preview_hex": bytes(psig[:48]).hex(),
            "pqc_verified": bool(ver["pqc_ok"]),
            "pqc_commitment_sha3_256": commit.hex(),
            "commitment_verified": bool(ver["commitment_ok"]),
            "commit_reveal_sha3_anchor": signed["anchor"].hex(),
            "overall_verified": overall,
            "tamper_mode": tamper_mode,
            "tamper_intercepted": tamper_mode != "none" and not overall,
            "error_code": error_code,
            "weight_metrics": {
                "legacy_vbytes": legacy_w.vbytes,
                "legacy_scheme": "ECDSA P2WPKH 1-in/1-out",
                "hybrid_witness_wu": hybrid_w.witness_bytes,
                "hybrid_weight_wu": hybrid_w.weight,
                "hybrid_vbytes": hybrid_w.vbytes,
                "vbytes_overhead_ratio": round(hybrid_w.vbytes / legacy_w.vbytes, 2),
                "fee_sats_at_10_sat_vb": fee_sats,
                "max_tx_per_4mb_block": hybrid_w.max_tx_per_block,
                "sign_time_ms": round(sign_ms, 3),
                "verify_time_ms": round(verify_ms, 3),
            },
        }

    # ------------------------------------------------------------------
    # Benchmarks
    # ------------------------------------------------------------------
    def bench(self, iterations: int = 200) -> dict[str, Any]:
        nat = self._require_native()
        core_bench = nat.batch_bench(max(10, min(int(iterations), 5000)), 0)
        hybrid_rows = []
        sighash = nat.sha256d(b"QShield P2QRH bench sighash")
        seckey = hashlib.sha256(b"QShield/bench").digest()
        for alg in ("ML-DSA-44", "ML-DSA-65", "SLH-DSA-SHAKE-128s"):
            pk, sk = nat.pqc_keygen(alg, self._pqc_seed(alg, b"bench"))
            reps = 1 if alg.startswith("SLH") else 10
            t0 = time.perf_counter()
            res: dict[str, bytes] = {}
            for _ in range(reps):
                res = nat.hybrid_sign(alg, seckey, sk, pk, sighash)
            sign_ms = (time.perf_counter() - t0) * 1000.0 / reps
            t0 = time.perf_counter()
            ok = True
            for _ in range(reps):
                ok &= nat.hybrid_verify(alg, res["xonly_pubkey"], pk, res["commitment"], sighash,
                                        res["schnorr_sig"], res["pqc_sig"])["valid"]
            verify_ms = (time.perf_counter() - t0) * 1000.0 / reps
            tw = wt.spend_weight("P2QRH-HYBRID", alg)
            hybrid_rows.append(
                {
                    "scheme": f"BIP-340 Schnorr + {alg}",
                    "sign_ms": round(sign_ms, 3),
                    "verify_ms": round(verify_ms, 3),
                    "witness_bytes": tw.witness_bytes,
                    "vbytes": tw.vbytes,
                    "verified": bool(ok),
                }
            )
        return {"engine": ENGINE_ID, "secp256k1": core_bench, "p2qrh_hybrid": hybrid_rows}
