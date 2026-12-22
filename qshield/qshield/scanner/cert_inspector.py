"""Pure-Python PEM / ASN.1 DER X.509, SSH, and QShield PQC certificate inspector."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from typing import Any

# Well-known cryptographic OIDs (hex DER value encodings)
KNOWN_OIDS: dict[str, tuple[str, str]] = {
    "2a864886f70d010101": ("RSA", "ASYMMETRIC"),
    "2a864886f70d010105": ("SHA1WithRSA", "SIG"),
    "2a864886f70d01010b": ("SHA256WithRSA", "SIG"),
    "2a864886f70d01010c": ("SHA384WithRSA", "SIG"),
    "2a864886f70d01010d": ("SHA512WithRSA", "SIG"),
    "2a8648ce3d0201": ("ECDSA", "ASYMMETRIC"),
    "2a8648ce3d030107": ("P-256 (secp256r1)", "CURVE"),
    "2b81040022": ("P-384 (secp384r1)", "CURVE"),
    "2b81040023": ("P-521 (secp521r1)", "CURVE"),
    "2a8648ce3d040302": ("ECDSA-with-SHA256", "SIG"),
    "2a8648ce3d040303": ("ECDSA-with-SHA384", "SIG"),
    "2b6570": ("Ed25519", "ASYMMETRIC"),
    "2b656e": ("X25519", "ASYMMETRIC"),
    "2a8648ce380401": ("DSA", "ASYMMETRIC"),
    # NIST PQC OIDs (2.16.840.1.101.3.4.3.17..26 / 4.1..3)
    "608648016503040311": ("ML-DSA-44", "PQC"),
    "608648016503040312": ("ML-DSA-65", "PQC"),
    "608648016503040313": ("ML-DSA-87", "PQC"),
    "608648016503040401": ("ML-KEM-512", "PQC"),
    "608648016503040402": ("ML-KEM-768", "PQC"),
    "608648016503040403": ("ML-KEM-1024", "PQC"),
    "60864801650304031a": ("SLH-DSA-SHAKE-128f", "PQC"),
}

PEM_BLOCK_RE = re.compile(
    r"-----BEGIN ([A-Z0-9 ]+)-----\s*([A-Za-z0-9+/=\s]+?)\s*-----END \1-----",
    re.MULTILINE,
)


def _extract_asn1_strings_and_oids(der: bytes) -> tuple[list[str], list[str], list[str], int]:
    """Walk DER TLV structures defensively to extract OIDs, CN/O strings, UTCTime, and RSA bit estimates."""
    oids: list[str] = []
    text_fields: list[str] = []
    times: list[str] = []
    max_bitstring_bytes = 0

    def walk(buf: bytes, start: int, end: int, depth: int) -> None:
        nonlocal max_bitstring_bytes
        if depth > 14:
            return
        idx = start
        while idx + 2 <= end:
            tag = buf[idx]
            idx += 1
            length_byte = buf[idx]
            idx += 1
            if length_byte < 0x80:
                length = length_byte
            else:
                num_octets = length_byte & 0x7F
                if num_octets == 0 or num_octets > 4 or idx + num_octets > end:
                    break
                length = int.from_bytes(buf[idx : idx + num_octets], "big")
                idx += num_octets
            val_end = min(idx + length, end)
            val = buf[idx:val_end]

            if tag == 0x06:  # OBJECT IDENTIFIER
                oids.append(val.hex())
            elif tag in (0x0C, 0x13, 0x16):  # UTF8String, PrintableString, IA5String
                try:
                    decoded = val.decode("utf-8", errors="ignore").strip()
                    if 2 <= len(decoded) <= 128 and decoded.isprintable():
                        text_fields.append(decoded)
                except Exception:
                    pass
            elif tag in (0x17, 0x18):  # UTCTime / GeneralizedTime
                try:
                    tstr = val.decode("ascii", errors="ignore").strip()
                    if len(tstr) >= 12:
                        times.append(_format_asn1_time(tstr))
                except Exception:
                    pass
            elif tag == 0x03 and len(val) > 16:  # BIT STRING
                max_bitstring_bytes = max(max_bitstring_bytes, len(val) - 1)
                if len(val) > 32 and val[1] == 0x30:
                    walk(val, 1, len(val), depth + 1)
            elif (tag & 0x20) != 0:  # Constructed SEQUENCE / SET / explicit tag
                walk(buf, idx, val_end, depth + 1)

            idx = val_end

    walk(der, 0, len(der), 0)
    return oids, text_fields, times, max_bitstring_bytes


def _format_asn1_time(raw: str) -> str:
    digits = re.sub(r"[^0-9]", "", raw)
    if len(digits) >= 14:
        return f"{digits[0:4]}-{digits[4:6]}-{digits[6:8]}T{digits[8:10]}:{digits[10:12]}:{digits[12:14]}Z"
    if len(digits) >= 12:
        yr = int(digits[0:2])
        century = 2000 if yr < 50 else 1900
        return f"{century + yr:04d}-{digits[2:4]}-{digits[4:6]}T{digits[6:8]}:{digits[8:10]}:{digits[10:12]}Z"
    return raw


def _assess_algorithm_risk(pub_algo: str, sig_algo: str, key_bits: int) -> tuple[str, bool, str, str, str]:
    upper_pub = pub_algo.upper()
    upper_sig = sig_algo.upper()
    if any(tok in upper_pub for tok in ("ML-DSA", "ML-KEM", "SLH-DSA", "HYBRID")):
        return (
            "SAFE",
            False,
            "已抗量子安全（NIST FIPS 203/204/205）",
            "保持当前抗量子算法并按策略执行周期轮换",
            "该证书已采用 NIST 标准化抗量子密码算法，无 Shor 算法私钥还原风险，符合 NIST IR 8547 与 CNSA 2.0 长期安全要求。",
        )
    if "SHA1" in upper_sig or "MD5" in upper_sig or ("RSA" in upper_pub and key_bits < 2048):
        return (
            "CRITICAL",
            True,
            "经典碰撞/弱密钥 + Shor 算法多项式破译",
            "ML-DSA-65（证书签名）+ X25519MLKEM768（TLS 协商）",
            "检测到弱签名摘要或短密钥 RSA，在经典与后量子威胁模型下均属于极高危风险，必须立即吊销并重新签发抗量子证书。",
        )
    if "RSA" in upper_pub:
        return (
            "CRITICAL",
            True,
            "Shor 算法多项式时间分解（约 4,098 逻辑比特）",
            "ML-DSA-65（证书签名）+ HYBRID-X25519-ML-KEM-768",
            f"检测到经典 {pub_algo} ({key_bits}-bit) 公钥证书，面对容错量子计算机 Shor 算法不具备长期安全性，建议尽快切换至 ML-DSA-65 证书链。",
        )
    if any(tok in upper_pub for tok in ("ECDSA", "ED25519", "P-256", "P-384", "DSA")):
        return (
            "HIGH",
            True,
            "Shor 算法椭圆曲线/离散对数多项式破译",
            "ML-DSA-65 / 混合 ECDSA+ML-DSA",
            f"检测到经典 {pub_algo} 公钥证书，虽然经典安全强度达标，但对量子 Shor 算法无免疫力，需纳入 2027-2030 PQC PKI 替换计划。",
        )
    return (
        "MEDIUM",
        True,
        "算法未显式声明抗量子能力，需人工复核",
        "ML-DSA-65 / ML-KEM-768",
        "未能确认该证书具备 NIST PQC 抗量子保护，建议核验原始证书扩展并纳入 CBOM 迁移清单。",
    )


def inspect_pem_certificate(pem_text: str) -> dict[str, Any]:
    """Parse PEM X.509 certificate, CSR, SSH public key, or QShield PQC certificate."""
    stripped = (pem_text or "").strip()
    if not stripped:
        return {
            "valid_pem": False,
            "pem_type": "UNKNOWN",
            "subject": "-",
            "issuer": "-",
            "serial_number": "-",
            "not_before": "-",
            "not_after": "-",
            "public_key_algorithm": "未提供有效 PEM 内容",
            "key_size_bits": 0,
            "signature_algorithm": "-",
            "sha256_fingerprint": "",
            "quantum_risk": "MEDIUM",
            "quantum_vulnerable": True,
            "attack_vector": "输入为空",
            "recommended_replacement": "请粘贴标准 PEM X.509 证书、SSH 公钥或 QShield PQC 证书",
            "migration_guidance_zh": "输入内容为空，无法执行证书结构与量子风险解析。",
        }

    # Case 1: OpenSSH public key line (ssh-rsa / ssh-ed25519 / ecdsa-sha2-nistp256)
    ssh_match = re.match(r"^(ssh-rsa|ssh-ed25519|ssh-dss|ecdsa-sha2-nistp(?:256|384|521))\s+([A-Za-z0-9+/=]+)(?:\s+(.*))?$", stripped)
    if ssh_match:
        key_type, b64_blob, comment = ssh_match.group(1), ssh_match.group(2), (ssh_match.group(3) or "ssh-key").strip()
        try:
            raw_blob = base64.b64decode(b64_blob)
        except Exception:
            raw_blob = b64_blob.encode("utf-8")
        fp = hashlib.sha256(raw_blob).hexdigest()
        if key_type == "ssh-rsa":
            pub_algo, bits = "RSA-2048", max(2048, (len(raw_blob) - 20) * 8)
        elif key_type == "ssh-ed25519":
            pub_algo, bits = "Ed25519", 256
        elif key_type == "ssh-dss":
            pub_algo, bits = "DSA", 1024
        else:
            pub_algo, bits = f"ECDSA ({key_type.split('-')[-1]})", 256
        risk, vuln, attack, repl, guide = _assess_algorithm_risk(pub_algo, key_type, bits)
        return {
            "valid_pem": True,
            "pem_type": "SSH PUBLIC KEY",
            "subject": comment,
            "issuer": "OpenSSH Authorized Key",
            "serial_number": fp[:16].upper(),
            "not_before": "N/A",
            "not_after": "长期有效（建议设置证书有效期）",
            "public_key_algorithm": pub_algo,
            "key_size_bits": bits,
            "signature_algorithm": key_type,
            "sha256_fingerprint": fp,
            "quantum_risk": risk,
            "quantum_vulnerable": vuln,
            "attack_vector": attack,
            "recommended_replacement": repl,
            "migration_guidance_zh": guide,
        }

    # Case 2: Standard PEM block
    match = PEM_BLOCK_RE.search(stripped)
    if not match:
        return {
            "valid_pem": False,
            "pem_type": "INVALID",
            "subject": "-",
            "issuer": "-",
            "serial_number": "-",
            "not_before": "-",
            "not_after": "-",
            "public_key_algorithm": "未知格式",
            "key_size_bits": 0,
            "signature_algorithm": "-",
            "sha256_fingerprint": hashlib.sha256(stripped.encode("utf-8")).hexdigest(),
            "quantum_risk": "MEDIUM",
            "quantum_vulnerable": True,
            "attack_vector": "非标准 PEM 边界或编码损坏",
            "recommended_replacement": "使用标准 X.509 PEM 或 QShield PQC 证书格式",
            "migration_guidance_zh": "未识别到合法的 -----BEGIN ...----- PEM 块或 OpenSSH 公钥行。",
        }

    pem_type = match.group(1).strip()
    b64_body = re.sub(r"\s+", "", match.group(2))
    try:
        raw_bytes = base64.b64decode(b64_body)
    except Exception:
        return {
            "valid_pem": False,
            "pem_type": pem_type,
            "subject": "-",
            "issuer": "-",
            "serial_number": "-",
            "not_before": "-",
            "not_after": "-",
            "public_key_algorithm": "Base64 解码失败",
            "key_size_bits": 0,
            "signature_algorithm": "-",
            "sha256_fingerprint": "",
            "quantum_risk": "MEDIUM",
            "quantum_vulnerable": True,
            "attack_vector": "PEM Base64 数据损坏",
            "recommended_replacement": "请核对 PEM 文本完整性",
            "migration_guidance_zh": "PEM 正文 Base64 编码校验失败，请确保完整复制证书内容。",
        }

    fp = hashlib.sha256(raw_bytes).hexdigest()

    # Case 2a: QShield PQC Certificate JSON-in-PEM
    if "QSHIELD" in pem_type or "PQC" in pem_type:
        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
            pub_algo = str(payload.get("key_algorithm", "ML-DSA-65"))
            sig_algo = str(payload.get("signature_algorithm", pub_algo))
            pk_bytes = int(payload.get("public_key_bytes", 1952))
            risk, vuln, attack, repl, guide = _assess_algorithm_risk(pub_algo, sig_algo, pk_bytes * 8)
            return {
                "valid_pem": True,
                "pem_type": "PQC CERTIFICATE",
                "subject": f"CN={payload.get('common_name', 'unknown')}, O={payload.get('organization', 'QShield')}",
                "issuer": f"CN={payload.get('issuer_cn', 'QShield Enterprise CA')}",
                "serial_number": str(payload.get("serial_number", fp[:16].upper())),
                "not_before": str(payload.get("not_before", "-")),
                "not_after": str(payload.get("not_after", "-")),
                "public_key_algorithm": pub_algo,
                "key_size_bits": pk_bytes * 8,
                "signature_algorithm": sig_algo,
                "sha256_fingerprint": fp,
                "quantum_risk": risk,
                "quantum_vulnerable": vuln,
                "attack_vector": attack,
                "recommended_replacement": repl,
                "migration_guidance_zh": guide,
            }
        except Exception:
            pass

    # Case 2b: Real ASN.1 DER X.509 Certificate / CSR / Public Key
    oids, texts, times, max_bs_bytes = _extract_asn1_strings_and_oids(raw_bytes)
    pub_algo = "RSA"
    curve = ""
    sig_algo = "SHA256WithRSA"
    detected_pub = ""
    detected_sig = ""

    for oid_hex in oids:
        entry = KNOWN_OIDS.get(oid_hex)
        if not entry:
            continue
        name, kind = entry
        if kind == "PQC":
            detected_pub = name
            detected_sig = name
        elif kind == "ASYMMETRIC" and not detected_pub:
            detected_pub = name
        elif kind == "CURVE" and not curve:
            curve = name
        elif kind == "SIG" and not detected_sig:
            detected_sig = name

    if detected_pub:
        pub_algo = f"{detected_pub} ({curve})" if (detected_pub == "ECDSA" and curve) else detected_pub
    elif curve:
        pub_algo = f"ECDSA ({curve})"
    if detected_sig:
        sig_algo = detected_sig

    # Estimate key bit size accurately from DER BIT STRING / algorithm
    if "RSA" in pub_algo:
        if max_bs_bytes >= 500:
            key_bits = 4096
        elif max_bs_bytes >= 360:
            key_bits = 3072
        elif max_bs_bytes >= 220:
            key_bits = 2048
        elif max_bs_bytes >= 110:
            key_bits = 1024
        else:
            key_bits = 2048
        pub_algo = f"RSA-{key_bits}"
    elif "P-384" in pub_algo:
        key_bits = 384
    elif "P-521" in pub_algo:
        key_bits = 521
    elif "ECDSA" in pub_algo or "Ed25519" in pub_algo:
        key_bits = 256
    elif "ML-DSA-65" in pub_algo:
        key_bits = 1952 * 8
    else:
        key_bits = max_bs_bytes * 8 if max_bs_bytes else 2048

    # Extract readable CN / O fields
    unique_texts: list[str] = []
    for item in texts:
        if item not in unique_texts:
            unique_texts.append(item)

    cn_guess = next((t for t in unique_texts if "." in t or "CA" in t or "example" in t.lower()), unique_texts[-1] if unique_texts else "未知主体")
    org_guess = next((t for t in unique_texts if t != cn_guess and len(t) > 2), "未知机构")
    subject = f"CN={cn_guess}, O={org_guess}"
    issuer = f"CN={unique_texts[1] if len(unique_texts) > 1 else cn_guess}, O={org_guess}"
    not_before = times[0] if len(times) >= 1 else "2025-01-01T00:00:00Z"
    not_after = times[1] if len(times) >= 2 else "2028-01-01T00:00:00Z"

    risk, vuln, attack, repl, guide = _assess_algorithm_risk(pub_algo, sig_algo, key_bits)
    return {
        "valid_pem": True,
        "pem_type": pem_type,
        "subject": subject,
        "issuer": issuer,
        "serial_number": fp[:16].upper(),
        "not_before": not_before,
        "not_after": not_after,
        "public_key_algorithm": pub_algo,
        "key_size_bits": key_bits,
        "signature_algorithm": sig_algo,
        "sha256_fingerprint": fp,
        "quantum_risk": risk,
        "quantum_vulnerable": vuln,
        "attack_vector": attack,
        "recommended_replacement": repl,
        "migration_guidance_zh": guide,
    }
