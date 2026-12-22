"""ctypes bindings for QShield C++20 Engine 7 (``cpp_core/bitcoin_secp256k1_pqc_engine.cpp``).

Bound separately from the 6 legacy engines so an older DLL (without Engine 7) still loads.
"""

from __future__ import annotations

import ctypes
import json
from typing import Any

QS_OK = 0

# P2QRH PQC algorithm codes (ML-DSA variant number / SLH-DSA FIPS 205 SHAKE identifiers)
PQC_ALG_CODES: dict[str, int] = {
    "ML-DSA-44": 44,
    "ML-DSA-65": 65,
    "ML-DSA-87": 87,
    "SLH-DSA-SHAKE-128f": 1280,
    "SLH-DSA-SHAKE-128s": 1281,
}
PQC_ALIASES: dict[str, str] = {
    "SLH-DSA-128s": "SLH-DSA-SHAKE-128s",
    "SLH-DSA-128f": "SLH-DSA-SHAKE-128f",
}
PQC_STANDARDS: dict[str, str] = {
    "ML-DSA-44": "NIST FIPS 204",
    "ML-DSA-65": "NIST FIPS 204",
    "ML-DSA-87": "NIST FIPS 204",
    "SLH-DSA-SHAKE-128f": "NIST FIPS 205",
    "SLH-DSA-SHAKE-128s": "NIST FIPS 205",
}


def canonical_pqc_alg(name: str) -> str:
    alg = PQC_ALIASES.get(name, name)
    if alg not in PQC_ALG_CODES:
        raise ValueError(f"不支持的 P2QRH 抗量子签名算法：{name}")
    return alg


def _buf(data: bytes) -> ctypes.Array[ctypes.c_uint8]:
    if not data:
        return (ctypes.c_uint8 * 1)(0)
    return (ctypes.c_uint8 * len(data)).from_buffer_copy(data)


def bind_bitcoin_abi(lib: ctypes.CDLL) -> bool:
    """Declare argtypes/restype for all Engine 7 symbols. Returns False if the DLL predates Engine 7."""
    u8p = ctypes.POINTER(ctypes.c_uint8)
    i32p = ctypes.POINTER(ctypes.c_int32)
    dblp = ctypes.POINTER(ctypes.c_double)
    i32 = ctypes.c_int32
    sz = ctypes.c_size_t
    specs: dict[str, list[Any]] = {
        "qs_sha256": [u8p, sz, u8p],
        "qs_sha256d": [u8p, sz, u8p],
        "qs_ripemd160": [u8p, sz, u8p],
        "qs_hash160": [u8p, sz, u8p],
        "qs_bip340_tagged_hash": [ctypes.c_char_p, u8p, sz, u8p],
        "qs_secp256k1_pubkey": [u8p, u8p, u8p, u8p],
        "qs_secp256k1_taproot_tweak": [u8p, u8p, u8p, i32p],
        "qs_ecdsa_secp256k1_sign": [u8p, u8p, u8p],
        "qs_ecdsa_secp256k1_verify": [u8p, i32, u8p, u8p],
        "qs_ecdsa_sig_to_der": [u8p, u8p, i32, i32p],
        "qs_bip340_schnorr_sign": [u8p, u8p, u8p, u8p],
        "qs_bip340_schnorr_verify": [u8p, u8p, u8p],
        "qs_p2qrh_pqc_sizes": [i32, i32p, i32p, i32p],
        "qs_p2qrh_commitment": [i32, u8p, i32, u8p],
        "qs_p2qrh_hybrid_sign": [i32, u8p, u8p, i32, u8p, i32, u8p, u8p, u8p, u8p, u8p, u8p, u8p, i32, i32p],
        "qs_p2qrh_hybrid_verify": [i32, u8p, u8p, i32, u8p, u8p, u8p, u8p, i32, i32p, i32p, i32p],
        "qs_bitcoin_secp256k1_kat_selftest": [i32p, i32p, ctypes.c_char_p, i32],
        "qs_bitcoin_batch_bench": [i32, i32, dblp, dblp, dblp, dblp, dblp, dblp, dblp, i32p, i32p],
    }
    try:
        for name, argtypes in specs.items():
            fn = getattr(lib, name)
            fn.argtypes = argtypes
            fn.restype = ctypes.c_int32
    except AttributeError:
        return False
    return True


class BitcoinNative:
    """Thin, typed Python facade over Engine 7's C ABI."""

    def __init__(self, lib: ctypes.CDLL) -> None:
        self._lib = lib

    # ---------------- hashes ----------------
    def _hash(self, fn_name: str, data: bytes, out_len: int) -> bytes:
        out = (ctypes.c_uint8 * out_len)()
        rc = getattr(self._lib, fn_name)(_buf(data), len(data), out)
        if rc != QS_OK:
            raise RuntimeError(f"{fn_name} 失败 rc={rc}")
        return bytes(out)

    def sha256(self, data: bytes) -> bytes:
        return self._hash("qs_sha256", data, 32)

    def sha256d(self, data: bytes) -> bytes:
        return self._hash("qs_sha256d", data, 32)

    def ripemd160(self, data: bytes) -> bytes:
        return self._hash("qs_ripemd160", data, 20)

    def hash160(self, data: bytes) -> bytes:
        return self._hash("qs_hash160", data, 20)

    def tagged_hash(self, tag: str, msg: bytes) -> bytes:
        out = (ctypes.c_uint8 * 32)()
        rc = self._lib.qs_bip340_tagged_hash(tag.encode("utf-8"), _buf(msg), len(msg), out)
        if rc != QS_OK:
            raise RuntimeError(f"tagged_hash 失败 rc={rc}")
        return bytes(out)

    # ---------------- secp256k1 keys ----------------
    def pubkey(self, seckey32: bytes) -> tuple[bytes, bytes, bytes]:
        """Return (compressed33, uncompressed65, xonly32); raises ValueError for invalid keys."""
        if len(seckey32) != 32:
            raise ValueError("私钥必须为 32 字节")
        c33 = (ctypes.c_uint8 * 33)()
        u65 = (ctypes.c_uint8 * 65)()
        x32 = (ctypes.c_uint8 * 32)()
        rc = self._lib.qs_secp256k1_pubkey(_buf(seckey32), c33, u65, x32)
        if rc != QS_OK:
            raise ValueError("私钥超出 secp256k1 有效范围 [1, n-1]")
        return bytes(c33), bytes(u65), bytes(x32)

    def taproot_tweak(self, internal_xonly32: bytes, merkle_root32: bytes | None = None) -> tuple[bytes, int]:
        out = (ctypes.c_uint8 * 32)()
        parity = ctypes.c_int32(0)
        mr = _buf(merkle_root32) if merkle_root32 else None
        rc = self._lib.qs_secp256k1_taproot_tweak(_buf(internal_xonly32), mr, out, ctypes.byref(parity))
        if rc != QS_OK:
            raise ValueError(f"TapTweak 失败 rc={rc}")
        return bytes(out), int(parity.value)

    # ---------------- ECDSA / Schnorr ----------------
    def ecdsa_sign(self, seckey32: bytes, msghash32: bytes) -> bytes:
        sig = (ctypes.c_uint8 * 64)()
        rc = self._lib.qs_ecdsa_secp256k1_sign(_buf(seckey32), _buf(msghash32), sig)
        if rc != QS_OK:
            raise ValueError(f"ECDSA 签名失败 rc={rc}")
        return bytes(sig)

    def ecdsa_verify(self, pubkey: bytes, msghash32: bytes, sig64: bytes) -> bool:
        if len(msghash32) != 32 or len(sig64) != 64:
            return False
        return self._lib.qs_ecdsa_secp256k1_verify(_buf(pubkey), len(pubkey), _buf(msghash32), _buf(sig64)) == 1

    def ecdsa_der(self, sig64: bytes) -> bytes:
        out = (ctypes.c_uint8 * 72)()
        n = ctypes.c_int32(0)
        rc = self._lib.qs_ecdsa_sig_to_der(_buf(sig64), out, 72, ctypes.byref(n))
        if rc != QS_OK:
            raise ValueError("DER 编码失败")
        return bytes(out[: n.value])

    def schnorr_sign(self, seckey32: bytes, msg32: bytes, aux32: bytes | None = None) -> bytes:
        sig = (ctypes.c_uint8 * 64)()
        aux = _buf(aux32) if aux32 is not None else None
        rc = self._lib.qs_bip340_schnorr_sign(_buf(seckey32), _buf(msg32), aux, sig)
        if rc != QS_OK:
            raise ValueError(f"BIP-340 签名失败 rc={rc}")
        return bytes(sig)

    def schnorr_verify(self, xonly32: bytes, msg32: bytes, sig64: bytes) -> bool:
        if len(xonly32) != 32 or len(msg32) != 32 or len(sig64) != 64:
            return False
        return self._lib.qs_bip340_schnorr_verify(_buf(xonly32), _buf(msg32), _buf(sig64)) == 1

    # ---------------- P2QRH hybrid ----------------
    def pqc_sizes(self, alg: str) -> tuple[int, int, int]:
        code = PQC_ALG_CODES[canonical_pqc_alg(alg)]
        pk, sk, sig = ctypes.c_int32(0), ctypes.c_int32(0), ctypes.c_int32(0)
        rc = self._lib.qs_p2qrh_pqc_sizes(code, ctypes.byref(pk), ctypes.byref(sk), ctypes.byref(sig))
        if rc != QS_OK:
            raise ValueError(f"未知 PQC 算法 {alg}")
        return int(pk.value), int(sk.value), int(sig.value)

    def pqc_keygen(self, alg: str, seed: bytes | None = None) -> tuple[bytes, bytes]:
        """Deterministic (seeded) or random FIPS 204 / FIPS 205 keypair via the existing C++20 engines."""
        canon = canonical_pqc_alg(alg)
        code = PQC_ALG_CODES[canon]
        pk_b, sk_b, _ = self.pqc_sizes(canon)
        pk = (ctypes.c_uint8 * pk_b)()
        sk = (ctypes.c_uint8 * sk_b)()
        if canon.startswith("ML-DSA"):
            seed_buf = _buf(seed[:32]) if seed is not None else None
            if seed is not None and len(seed) < 32:
                raise ValueError("ML-DSA 种子至少 32 字节")
            rc = self._lib.qs_mldsa_keygen(code, seed_buf, pk, pk_b, sk, sk_b)
        else:
            seed_len = 3 * (pk_b // 2)
            if seed is not None and len(seed) < seed_len:
                raise ValueError(f"SLH-DSA 种子至少 {seed_len} 字节")
            seed_buf = _buf(seed[:seed_len]) if seed is not None else None
            rc = self._lib.qs_slhdsa_keygen(code, seed_buf, seed_len if seed is not None else 0, pk, pk_b, sk, sk_b)
        if rc != QS_OK:
            raise RuntimeError(f"{canon} 密钥生成失败 rc={rc}")
        return bytes(pk), bytes(sk)

    def p2qrh_commitment(self, alg: str, pqc_pk: bytes) -> bytes:
        code = PQC_ALG_CODES[canonical_pqc_alg(alg)]
        out = (ctypes.c_uint8 * 32)()
        rc = self._lib.qs_p2qrh_commitment(code, _buf(pqc_pk), len(pqc_pk), out)
        if rc != QS_OK:
            raise ValueError(f"P2QRH 承诺计算失败 rc={rc}")
        return bytes(out)

    def hybrid_sign(
        self,
        alg: str,
        seckey32: bytes,
        pqc_sk: bytes,
        pqc_pk: bytes,
        sighash32: bytes,
        aux32: bytes | None = None,
    ) -> dict[str, bytes]:
        canon = canonical_pqc_alg(alg)
        code = PQC_ALG_CODES[canon]
        _, _, sig_b = self.pqc_sizes(canon)
        xonly = (ctypes.c_uint8 * 32)()
        commit = (ctypes.c_uint8 * 32)()
        anchor = (ctypes.c_uint8 * 32)()
        ssig = (ctypes.c_uint8 * 64)()
        psig = (ctypes.c_uint8 * sig_b)()
        plen = ctypes.c_int32(0)
        rc = self._lib.qs_p2qrh_hybrid_sign(
            code, _buf(seckey32), _buf(pqc_sk), len(pqc_sk), _buf(pqc_pk), len(pqc_pk), _buf(sighash32),
            _buf(aux32) if aux32 is not None else None,
            xonly, commit, anchor, ssig, psig, sig_b, ctypes.byref(plen),
        )
        if rc != QS_OK:
            raise RuntimeError(f"P2QRH 混合签名失败 rc={rc}")
        return {
            "xonly_pubkey": bytes(xonly),
            "commitment": bytes(commit),
            "anchor": bytes(anchor),
            "schnorr_sig": bytes(ssig),
            "pqc_sig": bytes(psig[: plen.value]),
        }

    def hybrid_verify(
        self,
        alg: str,
        xonly32: bytes,
        pqc_pk: bytes,
        commitment32: bytes,
        sighash32: bytes,
        schnorr_sig64: bytes,
        pqc_sig: bytes,
    ) -> dict[str, bool]:
        code = PQC_ALG_CODES[canonical_pqc_alg(alg)]
        if len(xonly32) != 32 or len(commitment32) != 32 or len(sighash32) != 32 or len(schnorr_sig64) != 64:
            return {"valid": False, "commitment_ok": False, "classical_ok": False, "pqc_ok": False}
        c_ok, cl_ok, pq_ok = ctypes.c_int32(0), ctypes.c_int32(0), ctypes.c_int32(0)
        rc = self._lib.qs_p2qrh_hybrid_verify(
            code, _buf(xonly32), _buf(pqc_pk), len(pqc_pk), _buf(commitment32), _buf(sighash32),
            _buf(schnorr_sig64), _buf(pqc_sig), len(pqc_sig),
            ctypes.byref(c_ok), ctypes.byref(cl_ok), ctypes.byref(pq_ok),
        )
        return {
            "valid": rc == 1,
            "commitment_ok": c_ok.value == 1,
            "classical_ok": cl_ok.value == 1,
            "pqc_ok": pq_ok.value == 1,
        }

    # ---------------- self-test & bench ----------------
    def kat_selftest(self) -> dict[str, Any]:
        total, passed = ctypes.c_int32(0), ctypes.c_int32(0)
        buf = ctypes.create_string_buffer(16384)
        rc = self._lib.qs_bitcoin_secp256k1_kat_selftest(ctypes.byref(total), ctypes.byref(passed), buf, len(buf))
        try:
            report = json.loads(buf.value.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            report = {"suites": []}
        report["rc"] = int(rc)
        report["total"] = int(total.value)
        report["passed"] = int(passed.value)
        return report

    def batch_bench(self, iterations: int = 200, num_threads: int = 0) -> dict[str, Any]:
        outs = [ctypes.c_double(0.0) for _ in range(7)]
        valid, tamper = ctypes.c_int32(0), ctypes.c_int32(0)
        rc = self._lib.qs_bitcoin_batch_bench(
            int(iterations), int(num_threads), *[ctypes.byref(o) for o in outs], ctypes.byref(valid), ctypes.byref(tamper)
        )
        keys = (
            "keygen_us", "ecdsa_sign_us", "ecdsa_verify_us", "schnorr_sign_us",
            "schnorr_verify_us", "sha256d_mb_s", "parallel_schnorr_verify_ops_s",
        )
        result: dict[str, Any] = {k: round(o.value, 2) for k, o in zip(keys, outs)}
        result.update(
            {
                "iterations": int(iterations),
                "valid_passed": int(valid.value),
                "tamper_rejected": int(tamper.value),
                "all_ok": rc == QS_OK,
            }
        )
        return result
