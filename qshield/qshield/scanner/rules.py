"""Cryptographic asset detection rules, migration patches, and enterprise presets."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CryptoRule:
    """Single compiled cryptographic asset detection rule."""

    rule_id: str
    algorithm: str
    category: str  # ASYMMETRIC_KEX | SIGNATURE | HASH | SYMMETRIC | PROTOCOL | PQC_READY
    severity: str  # CRITICAL | HIGH | MEDIUM | SAFE
    quantum_threat: str
    rationale_zh: str
    recommended_algorithm: str
    cwe: str
    pattern: re.Pattern[str]
    patch_template_after: str


CRYPTO_RULES: tuple[CryptoRule, ...] = (
    # --- CRITICAL: Quantum-broken or classically broken primitives ---
    CryptoRule(
        rule_id="QS-RSA-1024",
        algorithm="RSA-1024",
        category="ASYMMETRIC_KEX",
        severity="CRITICAL",
        quantum_threat="Shor 算法多项式破译（经典亦已不安全）",
        rationale_zh="RSA-1024 密钥长度低于 NIST SP 800-131A 最低合规线，且在量子 Shor 算法下可被多项式时间分解，存在极高先窃取后解密（HNDL）风险。",
        recommended_algorithm="ML-KEM-768（密钥封装） / ML-DSA-65（数字签名）",
        cwe="CWE-326",
        pattern=re.compile(
            r"(?i)(?:rsa[_-]?1024|key_size\s*=\s*1024|RSA\.generate\(\s*1024|openssl\s+genrsa\s+.*1024|ssh-rsa\s+.*1024)"
        ),
        patch_template_after="key = qshield.kms.create_key(alias='svc-kem', algorithm='HYBRID-X25519-ML-KEM-768')",
    ),
    CryptoRule(
        rule_id="QS-RSA-2048",
        algorithm="RSA-2048",
        category="ASYMMETRIC_KEX",
        severity="CRITICAL",
        quantum_threat="Shor 算法多项式破译",
        rationale_zh="RSA-2048 依赖大整数分解难题，NIST IR 8547 计划于 2030 年后逐步弃用并在 2035 年禁用；长期机密业务面临 HNDL 窃听归档威胁。",
        recommended_algorithm="HYBRID-X25519-ML-KEM-768 / ML-DSA-65",
        cwe="CWE-327",
        pattern=re.compile(
            r"(?i)(?:rsa[_-]?2048|key_size\s*=\s*2048|RSA\.generate\(\s*2048|RS256|RS384|RS512|ssl_ciphers\s+[^;\n]*\bRSA\b|RSA_WITH_|openssl\s+genrsa\s+.*2048|rsa\.generate_private_key)"
        ),
        patch_template_after="# 替换为抗量子混合封装或 ML-DSA-65 签名\n# JWT/签名: algorithm='ML-DSA-65' | TLS 密钥交换: ssl_ecdh_curve X25519MLKEM768:X25519;",
    ),
    CryptoRule(
        rule_id="QS-RSA-4096",
        algorithm="RSA-4096",
        category="ASYMMETRIC_KEX",
        severity="HIGH",
        quantum_threat="Shor 算法多项式破译",
        rationale_zh="RSA-4096 虽提升经典计算复杂度，但面对量子 Shor 算法仅增加常数倍比特开销，无法提供抗量子安全保障。",
        recommended_algorithm="ML-KEM-1024 / ML-DSA-87",
        cwe="CWE-327",
        pattern=re.compile(
            r"(?i)(?:rsa[_-]?4096|key_size\s*=\s*4096|RSA\.generate\(\s*4096|openssl\s+genrsa\s+.*4096)"
        ),
        patch_template_after="key = qshield.kms.create_key(alias='archive-kem', algorithm='ML-KEM-1024')",
    ),
    CryptoRule(
        rule_id="QS-DSA",
        algorithm="DSA",
        category="SIGNATURE",
        severity="CRITICAL",
        quantum_threat="Shor 算法多项式破译",
        rationale_zh="经典 DSA 基于有限域离散对数问题，NIST FIPS 186-5 已停止核准新签发，且完全易受量子 Shor 算法攻击。",
        recommended_algorithm="ML-DSA-65（NIST FIPS 204）",
        cwe="CWE-327",
        pattern=re.compile(r"(?i)(?:\bssh-dss\b|dsa\.generate_private_key|\bDSA_SHA1\b|\bDSS1\b)"),
        patch_template_after="# 迁移至 NIST FIPS 204 ML-DSA-65\nsig = qshield.gateway.sign(message, algorithm='ML-DSA-65')",
    ),
    CryptoRule(
        rule_id="QS-MD5",
        algorithm="MD5",
        category="HASH",
        severity="CRITICAL",
        quantum_threat="经典已破译（碰撞攻击）",
        rationale_zh="MD5 已被证实存在实用级碰撞攻击，严禁用于完整性校验、签名摘要或证书指纹。",
        recommended_algorithm="SHA3-256 / SHA-256",
        cwe="CWE-328",
        pattern=re.compile(r"(?i)(?:hashlib\.md5\b|crypto\.createHash\(\s*['\"]md5['\"]|MessageDigest\.getInstance\(\s*['\"]MD5['\"]|\bmd5\.New\(\)|\bEVP_md5\b)"),
        patch_template_after="digest = hashlib.sha3_256(payload).hexdigest()",
    ),
    CryptoRule(
        rule_id="QS-SHA1",
        algorithm="SHA-1",
        category="HASH",
        severity="CRITICAL",
        quantum_threat="经典已破译（SHAttered 碰撞）+ Grover 削弱",
        rationale_zh="SHA-1 存在公开前缀碰撞实例（SHAttered），在 TLS/代码签名及长期审计场景中均属高危合规缺陷。",
        recommended_algorithm="SHA3-256 / SHA-384",
        cwe="CWE-328",
        pattern=re.compile(r"(?i)(?:hashlib\.sha1\b|crypto\.createHash\(\s*['\"]sha1['\"]|MessageDigest\.getInstance\(\s*['\"]SHA-?1['\"]|\bsha1\.New\(\)|\bSHA1WithRSA\b|\bEVP_sha1\b)"),
        patch_template_after="digest = hashlib.sha3_256(payload).hexdigest()",
    ),
    CryptoRule(
        rule_id="QS-3DES-RC4",
        algorithm="3DES / RC4",
        category="SYMMETRIC",
        severity="CRITICAL",
        quantum_threat="经典已破译（Sweet32 / 偏置攻击）",
        rationale_zh="3DES 存在 64-bit 分组 Sweet32 碰撞缺陷，RC4 存在密钥流偏置漏洞，在经典与后量子安全基线中均必须立即禁用。",
        recommended_algorithm="AES-256-GCM",
        cwe="CWE-327",
        pattern=re.compile(r"(?i)(?:\b3DES\b|\bDES-CBC3\b|\bDESede\b|\bRC4\b|\bARC4\b|algorithms\.TripleDES)"),
        patch_template_after="# 替换为经认证加密 AES-256-GCM\nciphertext, tag = qshield.aes256_gcm_encrypt(key, nonce, plaintext, aad)",
    ),
    CryptoRule(
        rule_id="QS-TLS-LEGACY",
        algorithm="TLS 1.0 / 1.1",
        category="PROTOCOL",
        severity="CRITICAL",
        quantum_threat="协议已废弃且不支持 PQC 混合密钥协商",
        rationale_zh="TLS 1.0/1.1 已被 RFC 8996 正式废弃，缺乏前向保密与 AEAD 保障，无法启用 X25519MLKEM768 混合密钥交换。",
        recommended_algorithm="TLS 1.3 + X25519MLKEM768",
        cwe="CWE-327",
        pattern=re.compile(r"(?i)(?:\bTLSv1(?:\.0|\.1)?\b(?!\.2|\.3)|\bSSLv[23]\b|PROTOCOL_TLSv1(?:_1)?\b|MinVersion:\s*tls\.VersionTLS1[01])"),
        patch_template_after="ssl_protocols TLSv1.3;\nssl_ecdh_curve X25519MLKEM768:X25519;",
    ),
    # --- HIGH: Classical elliptic-curve / DH algorithms vulnerable to Shor ---
    CryptoRule(
        rule_id="QS-ECDSA",
        algorithm="ECDSA (P-256 / P-384)",
        category="SIGNATURE",
        severity="HIGH",
        quantum_threat="Shor 算法多项式破译（椭圆曲线离散对数）",
        rationale_zh="ECDSA 基于椭圆曲线离散对数难题，容错量子计算机运行 Shor 算法仅需约 2,330 逻辑量子比特即可破译 P-256 私钥。",
        recommended_algorithm="ML-DSA-65 / 混合 ECDSA+ML-DSA",
        cwe="CWE-327",
        pattern=re.compile(
            r"(?i)(?:\bECDSA\b|ec\.SECP256R1|ec\.SECP384R1|ec\.generate_private_key|\bES256\b|\bES384\b|\bprime256v1\b|\bsecp256r1\b|\bsecp384r1\b|elliptic\.P256|ecdsa-sha2-nistp)"
        ),
        patch_template_after="# 升级为 NIST FIPS 204 ML-DSA-65 抗量子数字签名\nsig = qshield.gateway.sign(payload, algorithm='ML-DSA-65')",
    ),
    CryptoRule(
        rule_id="QS-ED25519",
        algorithm="Ed25519",
        category="SIGNATURE",
        severity="HIGH",
        quantum_threat="Shor 算法多项式破译（Curve25519 离散对数）",
        rationale_zh="Ed25519 虽具有优秀的经典抗侧信道特性，但同样基于椭圆曲线离散对数难题，面对 CRQC 量子计算威胁需规划迁移至 ML-DSA。",
        recommended_algorithm="ML-DSA-44 / ML-DSA-65",
        cwe="CWE-327",
        pattern=re.compile(r"(?i)(?:\bEd25519\b|Ed25519PrivateKey|ssh-ed25519|ed25519\.GenerateKey)"),
        patch_template_after="# 升级为 ML-DSA-65 或混合签名策略\nsig = qshield.gateway.sign(payload, algorithm='ML-DSA-65')",
    ),
    CryptoRule(
        rule_id="QS-DH-ECDH",
        algorithm="DH / ECDH / 纯 X25519",
        category="ASYMMETRIC_KEX",
        severity="HIGH",
        quantum_threat="Shor 算法多项式破译（HNDL 流量回溯解密）",
        rationale_zh="纯经典 DH/ECDH/X25519 密钥交换建立的会话密钥一旦被录存，未来可用量子计算机回溯还原明文，应升级为 X25519+ML-KEM-768 混合协商。",
        recommended_algorithm="HYBRID-X25519-ML-KEM-768",
        cwe="CWE-327",
        pattern=re.compile(
            r"(?i)(?:\bECDHE[-_](?:RSA|ECDSA)\b|\bDHE[-_]RSA\b|ssl_ecdh_curve\s+(?!.*MLKEM)(?:X25519|prime256v1|secp384r1)|dh\.generate_parameters|X25519PrivateKey\.generate\b)"
        ),
        patch_template_after="ssl_ecdh_curve X25519MLKEM768:X25519; # IETF 混合抗量子密钥协商",
    ),
    # --- MEDIUM: Grover-weakened or aging protocol/symmetric ---
    CryptoRule(
        rule_id="QS-AES-128",
        algorithm="AES-128",
        category="SYMMETRIC",
        severity="MEDIUM",
        quantum_threat="Grover 算法安全强度减半（128 -> 64 bit 等效）",
        rationale_zh="Grover 量子搜索算法可将 AES-128 穷举复杂度降至 O(2^64)，CNSA 2.0 要求核心机密数据直接采用 256-bit 密钥长度的 AES-256-GCM。",
        recommended_algorithm="AES-256-GCM",
        cwe="CWE-326",
        pattern=re.compile(r"(?i)(?:\bAES[-_]?128(?:[-_](?:GCM|CBC|CTR))?\b|AES128-GCM-SHA256)"),
        patch_template_after="TLS_AES_256_GCM_SHA384 # 升级至 256-bit 抗 Grover 强度",
    ),
    CryptoRule(
        rule_id="QS-TLS-12",
        algorithm="TLS 1.2",
        category="PROTOCOL",
        severity="MEDIUM",
        quantum_threat="缺少原生 IETF PQC 混合密钥交换扩展",
        rationale_zh="TLS 1.2 协议握手结构不兼容现代 X25519MLKEM768 混合密钥共享扩展，建议升级至 TLS 1.3。",
        recommended_algorithm="TLS 1.3 + X25519MLKEM768",
        cwe="CWE-327",
        pattern=re.compile(r"(?i)(?:\bTLSv1\.2\b|VersionTLS12|PROTOCOL_TLSv1_2)"),
        patch_template_after="ssl_protocols TLSv1.3;\nssl_ecdh_curve X25519MLKEM768:X25519;",
    ),
    # --- SAFE: Quantum-resistant / NIST PQC standards ---
    CryptoRule(
        rule_id="QS-ML-KEM",
        algorithm="ML-KEM (FIPS 203)",
        category="PQC_READY",
        severity="SAFE",
        quantum_threat="已抗量子安全（NIST FIPS 203 格密钥封装）",
        rationale_zh="已采用 NIST FIPS 203 标准化 ML-KEM（含 X25519MLKEM768 混合模式），可抵御 Shor 量子攻击与 HNDL 风险。",
        recommended_algorithm="保持 ML-KEM-768 / ML-KEM-1024 并定期密钥轮换",
        cwe="N/A",
        pattern=re.compile(r"(?i)(?:\bML[-_]?KEM[-_]?(?:512|768|1024)\b|X25519MLKEM768|Kyber(?:512|768|1024))"),
        patch_template_after="# 已符合 NIST FIPS 203 抗量子密钥封装标准，无需替换",
    ),
    CryptoRule(
        rule_id="QS-ML-DSA",
        algorithm="ML-DSA (FIPS 204)",
        category="PQC_READY",
        severity="SAFE",
        quantum_threat="已抗量子安全（NIST FIPS 204 格数字签名）",
        rationale_zh="已采用 NIST FIPS 204 标准化 ML-DSA 格签名算法，满足 CNSA 2.0 与 NIST IR 8547 长期签名合规要求。",
        recommended_algorithm="保持 ML-DSA-65 / ML-DSA-87",
        cwe="N/A",
        pattern=re.compile(r"(?i)(?:\bML[-_]?DSA[-_]?(?:44|65|87)\b|Dilithium[235])"),
        patch_template_after="# 已符合 NIST FIPS 204 抗量子数字签名标准，无需替换",
    ),
    CryptoRule(
        rule_id="QS-SLH-DSA",
        algorithm="SLH-DSA (FIPS 205)",
        category="PQC_READY",
        severity="SAFE",
        quantum_threat="已抗量子安全（NIST FIPS 205 哈希无状态签名）",
        rationale_zh="已采用基于纯哈希安全假设的 NIST FIPS 205 SLH-DSA，适用于根 CA 与固件长期信任锚。",
        recommended_algorithm="保持 SLH-DSA-SHAKE-128f / 256f",
        cwe="N/A",
        pattern=re.compile(r"(?i)(?:\bSLH[-_]?DSA(?:[-_](?:SHAKE|SHA2)[-_](?:128|192|256)[fs])?\b|SPHINCS\+)"),
        patch_template_after="# 已符合 NIST FIPS 205 抗量子哈希签名标准，无需替换",
    ),
    CryptoRule(
        rule_id="QS-AES-256-GCM",
        algorithm="AES-256-GCM",
        category="PQC_READY",
        severity="SAFE",
        quantum_threat="已抗量子安全（Grover 后仍具 128-bit 安全强度）",
        rationale_zh="AES-256-GCM 满足 CNSA 2.0 抗量子对称加密基线，同时提供认证加密完整性保护。",
        recommended_algorithm="保持 AES-256-GCM（配合唯一 96-bit Nonce）",
        cwe="N/A",
        pattern=re.compile(r"(?i)(?:\bAES[-_]?256[-_]?GCM\b|TLS_AES_256_GCM_SHA384)"),
        patch_template_after="# 已符合 CNSA 2.0 对称加密基线",
    ),
    CryptoRule(
        rule_id="QS-SHA3",
        algorithm="SHA3-256 / SHA3-512",
        category="PQC_READY",
        severity="SAFE",
        quantum_threat="已抗量子安全（NIST FIPS 202 Keccak 海绵结构）",
        rationale_zh="SHA3-256/512 具备抗长度扩展攻击能力并在后量子碰撞攻击下维持高安全裕度。",
        recommended_algorithm="保持 SHA3-256 / SHA3-512",
        cwe="N/A",
        pattern=re.compile(r"(?i)(?:\bSHA3[-_](?:256|384|512)\b|hashlib\.sha3_256|SHAKE(?:128|256))"),
        patch_template_after="# 已符合 NIST FIPS 202 哈希安全标准",
    ),
)


SNIPPET_PRESETS: list[dict[str, str]] = [
    {
        "id": "nginx-rsa-tls",
        "title": "Nginx 生产边缘网关 TLS 配置（含 RSA-2048 与遗留协议）",
        "filename": "deploy/nginx/edge-gateway.conf",
        "language": "nginx",
        "description": "典型政企核心入口 Nginx 配置，存在 TLSv1.1/1.2、ECDHE-RSA-AES128-GCM 及纯 X25519 密钥交换暴露面。",
        "content": (
            "server {\n"
            "    listen 443 ssl http2;\n"
            "    server_name api.fin-core.example.com;\n\n"
            "    ssl_certificate     /etc/ssl/certs/fin_core_rsa2048.pem;\n"
            "    ssl_certificate_key /etc/ssl/private/fin_core_rsa2048.key;\n\n"
            "    # 遗留兼容性配置：高危 TLSv1.1 与非抗量子套件\n"
            "    ssl_protocols TLSv1.1 TLSv1.2;\n"
            "    ssl_ciphers ECDHE-RSA-AES128-GCM-SHA256:RSA+AES128:DES-CBC3-SHA;\n"
            "    ssl_ecdh_curve prime256v1;\n"
            "    ssl_prefer_server_ciphers on;\n"
            "}\n"
        ),
    },
    {
        "id": "python-jwt-rsa-auth",
        "title": "Python 身份认证与签章微服务（RSA-2048 / ECDSA / SHA-1）",
        "filename": "services/auth/token_signer.py",
        "language": "python",
        "description": "包含 RSA-2048 密钥生成、JWT RS256 签发、ECDSA P-256 校验与遗留 SHA-1/MD5 摘要的服务端代码。",
        "content": (
            "import hashlib\n"
            "from cryptography.hazmat.primitives.asymmetric import rsa, ec\n\n"
            "def bootstrap_service_keys():\n"
            "    # 传统 RSA-2048 签名私钥（面临 Shor 算法风险）\n"
            "    signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)\n"
            "    # 椭圆曲线 P-256 令牌密钥\n"
            "    ec_key = ec.generate_private_key(ec.SECP256R1())\n"
            "    return signing_key, ec_key\n\n"
            "def issue_session_token(payload: bytes) -> dict:\n"
            "    legacy_digest = hashlib.sha1(payload).hexdigest()\n"
            "    cache_tag = hashlib.md5(payload).hexdigest()\n"
            "    return {'alg': 'RS256', 'digest': legacy_digest, 'etag': cache_tag}\n"
        ),
    },
    {
        "id": "openssl-hybrid-migration",
        "title": "OpenSSL 3.5 抗量子混合迁移配置（含新旧并存对照）",
        "filename": "config/openssl/pqc-gateway.cnf",
        "language": "ini",
        "description": "正在进行 PQC 渐进迁移的混合网关配置，包含已达标的 X25519MLKEM768、ML-DSA-65、AES-256-GCM 及待清理的 Ed25519 与 AES-128。",
        "content": (
            "[tls_pqc_profile]\n"
            "MinProtocol = TLSv1.3\n"
            "Groups = X25519MLKEM768:ML-KEM-1024\n"
            "SignatureAlgorithms = ML-DSA-65:SLH-DSA-SHAKE-128f\n"
            "Ciphersuites = TLS_AES_256_GCM_SHA384\n"
            "Digest = SHA3-256\n\n"
            "[legacy_partner_fallback]\n"
            "# 历史合作方回退通道：需在下一季度下线\n"
            "FallbackSignature = Ed25519\n"
            "FallbackCipher = AES-128-GCM\n"
            "LegacyProtocol = TLSv1.2\n"
        ),
    },
]


def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _der_tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(value)) + value


def _build_sample_rsa2048_pem() -> str:
    """Construct a syntactically valid ASN.1 DER X.509 v3 RSA-2048 PEM certificate preset."""
    import base64
    import textwrap

    oid_sha256_rsa = _der_tlv(0x06, bytes.fromhex("2a864886f70d01010b"))
    oid_rsa_enc = _der_tlv(0x06, bytes.fromhex("2a864886f70d010101"))
    oid_cn = _der_tlv(0x06, bytes.fromhex("550403"))
    oid_org = _der_tlv(0x06, bytes.fromhex("55040a"))
    der_null = _der_tlv(0x05, b"")

    sig_alg = _der_tlv(0x30, oid_sha256_rsa + der_null)
    rdn_org = _der_tlv(0x31, _der_tlv(0x30, oid_org + _der_tlv(0x0C, b"FinCore Enterprise Corp")))
    rdn_cn = _der_tlv(0x31, _der_tlv(0x30, oid_cn + _der_tlv(0x0C, b"api.fin-core.example.com")))
    name_seq = _der_tlv(0x30, rdn_org + rdn_cn)
    validity = _der_tlv(0x30, _der_tlv(0x17, b"250101000000Z") + _der_tlv(0x17, b"280101000000Z"))

    # 2048-bit RSA modulus (256 bytes, MSB set -> prepend 0x00 for positive ASN.1 INTEGER)
    rsa_mod = b"\x00\xC5" + bytes((i * 37 + 19) & 0xFF for i in range(255))
    rsa_pub_seq = _der_tlv(0x30, _der_tlv(0x02, rsa_mod) + _der_tlv(0x02, b"\x01\x00\x01"))
    spki = _der_tlv(0x30, _der_tlv(0x30, oid_rsa_enc + der_null) + _der_tlv(0x03, b"\x00" + rsa_pub_seq))

    tbs = _der_tlv(
        0x30,
        _der_tlv(0xA0, _der_tlv(0x02, b"\x02"))  # v3
        + _der_tlv(0x02, bytes.fromhex("019a7b3c5d8e2f4a"))
        + sig_alg
        + name_seq
        + validity
        + name_seq
        + spki,
    )
    fake_sig = _der_tlv(0x03, b"\x00" + bytes((i * 53 + 7) & 0xFF for i in range(256)))
    cert_der = _der_tlv(0x30, tbs + sig_alg + fake_sig)
    b64 = base64.b64encode(cert_der).decode("ascii")
    return "-----BEGIN CERTIFICATE-----\n" + "\n".join(textwrap.wrap(b64, 64)) + "\n-----END CERTIFICATE-----"


CERT_PRESETS: list[dict[str, str]] = [
    {
        "id": "legacy-rsa-2048-cert",
        "title": "传统 RSA-2048 + SHA-256 业务服务器证书（量子高危）",
        "description": "真实 ASN.1 DER 编码的 X.509 v3 RSA-2048 样例证书，用于演示 PEM 解析与量子风险诊断。",
        "pem_text": _build_sample_rsa2048_pem(),
    },
    {
        "id": "pqc-mldsa65-cert",
        "title": "量盾 QShield ML-DSA-65 抗量子服务证书（FIPS 204 合规）",
        "description": "由量盾企业级抗量子 CA 签发的 ML-DSA-65 抗量子证书 PEM，满足 NIST IR 8547 与 CNSA 2.0 要求。",
        "pem_text": (
            "-----BEGIN QSHIELD PQC CERTIFICATE-----\n"
            "eyJjZXJ0X2lkIjoiY2VydF9sZWFmXzAwMSIsInNlcmlhbF9udW1iZXIiOiI3QTk0\n"
            "QkUzQzFFODgwMDAxIiwidGllciI6IkxFQUYiLCJjb21tb25fbmFtZSI6ImFwaS5x\n"
            "c2hpZWxkLmVudGVycHJpc2UubG9jYWwiLCJvcmdhbml6YXRpb24iOiJRU2hpZWxk\n"
            "IEVudGVycHJpc2UiLCJpc3N1ZXJfY24iOiJRU2hpZWxkIENsb3VkIElzc3VhbmNl\n"
            "IENBIEcxIiwia2V5X2FsZ29yaXRobSI6Ik1MLURTQS02NSIsInNpZ25hdHVyZV9h\n"
            "bGdvcml0aG0iOiJNTC1EU0EtNjUiLCJub3RfYmVmb3JlIjoiMjAyNi0wMS0wMVQw\n"
            "MDowMDowMFoiLCJub3RfYWZ0ZXIiOiIyMDI4LTAxLTAxVDAwOjAwOjAwWiIsInB1\n"
            "YmxpY19rZXlfYnl0ZXMiOjE5NTIsInNpZ25hdHVyZV9ieXRlcyI6MzMwOX0=\n"
            "-----END QSHIELD PQC CERTIFICATE-----"
        ),
    },
]
