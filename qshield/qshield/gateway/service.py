"""Hybrid Envelope Encryption (X25519+ML-KEM-768+AES-256-GCM), PQC Signing, and TLS 1.3 Analysis."""

from __future__ import annotations

import base64
import time
import uuid
from typing import Any

from qshield.core.native_bridge import ALGORITHM_SPECS, NativePQCCore
from qshield.kms.service import KMSService


def _flip_byte(data: bytes, index: int) -> bytes:
    """Flip one byte in data at index (modulo length) for deterministic tamper verification."""
    if not data:
        return b"\x01"
    arr = bytearray(data)
    pos = index % len(arr)
    arr[pos] ^= 0xFF
    return bytes(arr)


class GatewayService:
    """Executes real PQC hybrid envelope crypto, digital signatures, and TLS 1.3 benchmarks."""

    def __init__(self, core: NativePQCCore, kms: KMSService) -> None:
        self.core = core
        self.kms = kms

    def envelope_encrypt(
        self,
        plaintext: str,
        aad: str = "",
        key_id: str | None = None,
    ) -> dict[str, Any]:
        """Encrypt plaintext with HYBRID-X25519-ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM."""
        if key_id:
            mat = self.kms.resolve_key_material(key_id=key_id, allow_revoked=False)
        else:
            try:
                mat = self.kms.resolve_key_material(alias="prod-api-hybrid-kem", allow_revoked=False)
            except (KeyError, ValueError):
                mat = self.kms.resolve_key_material(algorithm_prefix="HYBRID-X25519-ML-KEM-768", allow_revoked=False)

        if mat["algorithm"] != "HYBRID-X25519-ML-KEM-768":
            raise ValueError(f"混合信封加密需要 HYBRID-X25519-ML-KEM-768 密钥，当前密钥算法为 {mat['algorithm']}")

        pt_bytes = plaintext.encode("utf-8")
        aad_bytes = (aad or "").encode("utf-8")
        t0 = time.perf_counter()
        env, native = self.core.hybrid_encrypt(mat["public_key"], pt_bytes, aad_bytes)
        elapsed_us = (time.perf_counter() - t0) * 1e6

        envelope_id = f"env_{uuid.uuid4().hex[:12]}"
        total_bytes = (
            len(env["x25519_ephemeral_pk"])
            + len(env["mlkem_ciphertext"])
            + len(env["nonce"])
            + len(env["ciphertext"])
            + len(env["auth_tag"])
        )

        self.kms.append_audit_event(
            action="ENVELOPE_ENCRYPT",
            resource_type="gateway",
            resource_id=envelope_id,
            detail_zh=f"使用密钥 {mat['alias']} (v{mat['version']}) 封装混合密文信封（明文 {len(pt_bytes)} B，信封总长 {total_bytes} B）",
        )

        return {
            "envelope_id": envelope_id,
            "key_id": mat["key_id"],
            "key_alias": mat["alias"],
            "key_version": mat["version"],
            "algorithm": "HYBRID-X25519-ML-KEM-768+HKDF-SHA3-256+AES-256-GCM",
            "aad": aad or "",
            "envelope": {
                "x25519_ephemeral_pk_hex": env["x25519_ephemeral_pk"].hex(),
                "mlkem_ciphertext_b64": base64.b64encode(env["mlkem_ciphertext"]).decode("ascii"),
                "nonce_hex": env["nonce"].hex(),
                "ciphertext_b64": base64.b64encode(env["ciphertext"]).decode("ascii"),
                "auth_tag_hex": env["auth_tag"].hex(),
            },
            "byte_breakdown": {
                "plaintext_bytes": len(pt_bytes),
                "x25519_pk_bytes": len(env["x25519_ephemeral_pk"]),
                "mlkem_ct_bytes": len(env["mlkem_ciphertext"]),
                "nonce_bytes": len(env["nonce"]),
                "ciphertext_bytes": len(env["ciphertext"]),
                "auth_tag_bytes": len(env["auth_tag"]),
                "total_envelope_bytes": total_bytes,
            },
            "elapsed_us": round(elapsed_us, 2),
            "native_cpp20": native,
        }

    def envelope_decrypt(
        self,
        key_id: str,
        envelope: dict[str, str],
        aad: str = "",
        key_version: int | None = None,
        tamper_byte_index: int | None = None,
        tamper_target: str = "ciphertext",
    ) -> tuple[bool, dict[str, Any]]:
        """Decrypt & authenticate hybrid envelope. Returns ``(ok, payload)``; False => HTTP 400."""
        t0 = time.perf_counter()
        # Allow decrypting with retained historical key versions (or even revoked keys for archival read)
        mat = self.kms.resolve_key_material(key_id=key_id, version=key_version, allow_revoked=True)

        try:
            x25519_pk = bytes.fromhex(envelope["x25519_ephemeral_pk_hex"])
            mlkem_ct = base64.b64decode(envelope["mlkem_ciphertext_b64"])
            nonce = bytes.fromhex(envelope["nonce_hex"])
            ciphertext = base64.b64decode(envelope["ciphertext_b64"])
            auth_tag = bytes.fromhex(envelope["auth_tag_hex"])
        except Exception as exc:
            elapsed_us = (time.perf_counter() - t0) * 1e6
            return False, {
                "verified": False,
                "authenticated": False,
                "error_code": "MALFORMED_ENVELOPE_ENCODING",
                "message_zh": f"密文信封字段编码格式无效：{exc}",
                "tampered_target": "encoding",
                "elapsed_us": round(elapsed_us, 2),
            }

        aad_bytes = (aad or "").encode("utf-8")
        applied_tamper: str | None = None
        if tamper_byte_index is not None:
            idx = int(tamper_byte_index)
            target = (tamper_target or "ciphertext").strip().lower()
            applied_tamper = target
            if target == "mlkem_ct":
                mlkem_ct = _flip_byte(mlkem_ct, idx)
            elif target == "auth_tag":
                auth_tag = _flip_byte(auth_tag, idx)
            elif target == "x25519_pk":
                x25519_pk = _flip_byte(x25519_pk, idx)
            elif target == "aad":
                aad_bytes = _flip_byte(aad_bytes or b"aad", idx)
            else:
                ciphertext = _flip_byte(ciphertext, idx)

        plaintext_bytes, native = self.core.hybrid_decrypt(
            recipient_sk=mat["secret_key"],
            recipient_pk=mat["public_key"],
            x25519_ephemeral_pk=x25519_pk,
            mlkem_ciphertext=mlkem_ct,
            nonce=nonce,
            ciphertext=ciphertext,
            aad=aad_bytes,
            auth_tag=auth_tag,
        )
        elapsed_us = (time.perf_counter() - t0) * 1e6

        if plaintext_bytes is None:
            self.kms.append_audit_event(
                action="ENVELOPE_TAMPER_REJECT",
                resource_type="gateway",
                resource_id=key_id,
                detail_zh=f"拦截到混合信封认证失败（密钥 {mat['alias']} v{mat['version']}，篡改目标：{applied_tamper or '密文/标签/AAD'}），AES-256-GCM 常量时间标签校验拒绝解密",
            )
            return False, {
                "verified": False,
                "authenticated": False,
                "error_code": "GCM_AUTH_TAG_MISMATCH",
                "message_zh": "AES-256-GCM 认证标签校验失败：检测到密文、KEM 封包或 AAD 被篡改，已安全拒绝解密",
                "tampered_target": applied_tamper,
                "elapsed_us": round(elapsed_us, 2),
                "native_cpp20": native,
            }

        try:
            decoded_pt = plaintext_bytes.decode("utf-8")
        except UnicodeDecodeError:
            decoded_pt = base64.b64encode(plaintext_bytes).decode("ascii")

        return True, {
            "verified": True,
            "authenticated": True,
            "plaintext": decoded_pt,
            "key_id": mat["key_id"],
            "key_version": mat["version"],
            "elapsed_us": round(elapsed_us, 2),
            "native_cpp20": native,
            "message_zh": "混合信封解密与 AES-256-GCM 认证标签校验通过",
        }

    def sign_message(
        self,
        message: str,
        key_id: str | None = None,
        algorithm: str | None = None,
    ) -> dict[str, Any]:
        """Sign arbitrary message with ML-DSA-44/65/87 or SLH-DSA-SHAKE-128f."""
        mat: dict[str, Any] | None = None
        if key_id:
            mat = self.kms.resolve_key_material(key_id=key_id, allow_revoked=False)
            algo = mat["algorithm"]
        else:
            algo = (algorithm or "ML-DSA-65").strip()
            spec = ALGORITHM_SPECS.get(algo)
            if spec is None or spec.family != "SIGNATURE":
                raise ValueError(f"不支持的签名算法：{algo}（可选：ML-DSA-44, ML-DSA-65, ML-DSA-87, SLH-DSA-SHAKE-128f）")
            try:
                mat = self.kms.resolve_key_material(algorithm_prefix=algo, allow_revoked=False)
            except (KeyError, ValueError):
                # Auto-provision a persistent signing key in KMS for the requested algorithm
                created = self.kms.create_key(
                    alias=f"gateway-auto-{algo.lower()}-{uuid.uuid4().hex[:6]}",
                    algorithm=algo,
                    purpose="gateway_signing",
                    description=f"网关按需自动签发的 {algo} 抗量子数字签章密钥",
                )
                mat = self.kms.resolve_key_material(key_id=created["key_id"], allow_revoked=False)

        spec = ALGORITHM_SPECS.get(algo)
        if spec is None or spec.family != "SIGNATURE":
            raise ValueError(f"所选密钥算法 {algo} 不支持数字签名操作")

        msg_bytes = message.encode("utf-8")
        msg_hash = self.core.sha3_256(msg_bytes).hex()
        t0 = time.perf_counter()
        sig_bytes, native = self.core.sign(algo, mat["secret_key"], mat["public_key"], msg_bytes)
        elapsed_us = (time.perf_counter() - t0) * 1e6

        self.kms.append_audit_event(
            action="PQC_SIGN",
            resource_type="gateway",
            resource_id=mat["key_id"],
            detail_zh=f"使用 {mat['alias']} ({algo} v{mat['version']}) 生成抗量子数字签名（签名长 {len(sig_bytes)} B，SHA3 摘要 {msg_hash[:12]}）",
        )

        return {
            "key_id": mat["key_id"],
            "key_alias": mat["alias"],
            "key_version": mat["version"],
            "algorithm": algo,
            "message_sha3_256": msg_hash,
            "signature_b64": base64.b64encode(sig_bytes).decode("ascii"),
            "signature_bytes": len(sig_bytes),
            "public_key_hex": mat["public_key"].hex(),
            "elapsed_us": round(elapsed_us, 2),
            "native_cpp20": native,
        }

    def verify_message(
        self,
        message: str,
        signature_b64: str,
        key_id: str | None = None,
        key_version: int | None = None,
        public_key_hex: str | None = None,
        algorithm: str | None = None,
    ) -> dict[str, Any]:
        """Verify PQC signature over message using KMS key or raw public_key_hex."""
        t0 = time.perf_counter()
        resolved_key_id: str | None = key_id
        if key_id:
            mat = self.kms.resolve_key_material(key_id=key_id, version=key_version, allow_revoked=True)
            pub_bytes = mat["public_key"]
            algo = mat["algorithm"]
        elif public_key_hex and algorithm:
            try:
                pub_bytes = bytes.fromhex(public_key_hex)
            except ValueError as exc:
                raise ValueError(f"公钥 Hex 格式无效：{exc}") from exc
            algo = algorithm.strip()
        else:
            raise ValueError("验签需提供 key_id，或同时提供 public_key_hex 与 algorithm")

        msg_bytes = message.encode("utf-8")
        msg_hash = self.core.sha3_256(msg_bytes).hex()

        try:
            sig_bytes = base64.b64decode(signature_b64)
        except Exception:
            elapsed_us = (time.perf_counter() - t0) * 1e6
            return {
                "verified": False,
                "algorithm": algo,
                "key_id": resolved_key_id,
                "message_sha3_256": msg_hash,
                "elapsed_us": round(elapsed_us, 2),
                "native_cpp20": self.core.loaded,
                "message_zh": "验签失败：签名 Base64 格式无效",
            }

        ok, native = self.core.verify(algo, pub_bytes, msg_bytes, sig_bytes)
        elapsed_us = (time.perf_counter() - t0) * 1e6
        return {
            "verified": ok,
            "algorithm": algo,
            "key_id": resolved_key_id,
            "message_sha3_256": msg_hash,
            "elapsed_us": round(elapsed_us, 2),
            "native_cpp20": native,
            "message_zh": (
                f"{algo} 抗量子数字签名校验通过，消息完整且身份可信"
                if ok
                else f"{algo} 验签失败：消息内容或签名数据已被篡改，校验未通过"
            ),
        }

    def analyze_tls_handshake(self, iterations: int = 50, mtu_bytes: int = 1500) -> dict[str, Any]:
        """Run live C++20 TLS 1.3 classical vs hybrid PQC handshake analysis."""
        return self.core.tls_handshake_bench(iterations=iterations, mtu_bytes=mtu_bytes)
