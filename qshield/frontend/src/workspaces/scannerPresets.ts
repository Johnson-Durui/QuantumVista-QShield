import type { ScannerPresetCert, ScannerPresetSnippet } from "../types/qshield";

export const FALLBACK_SNIPPET_PRESETS: ScannerPresetSnippet[] = [
  {
    id: "nginx-rsa-tls",
    title: "Nginx RSA-2048 边界 TLS 配置",
    filename: "nginx-edge-tls.conf",
    language: "nginx",
    description: "遗留 RSA-2048 与 TLS 1.1/1.2 经典套件配置样例",
    content: `server {
    listen 443 ssl http2;
    server_name api.enterprise-bank.internal;
    ssl_protocols TLSv1.1 TLSv1.2;
    ssl_certificate /etc/ssl/certs/rsa2048_prod.pem;
    ssl_certificate_key /etc/ssl/private/rsa2048_prod.key;
    ssl_ciphers ECDHE-RSA-AES128-GCM-SHA256:RSA-AES256-SHA:DES-CBC3-SHA;
    ssl_ecdh_curve prime256v1;
}`,
  },
  {
    id: "python-jwt-rsa",
    title: "Python JWT/RSA 身份认证服务",
    filename: "auth_token_service.py",
    language: "python",
    description: "基于 RS256、PKCS1v15 与 SHA-1 摘要的旧版认证微服务",
    content: `import hashlib
from cryptography.hazmat.primitives.asymmetric import rsa, padding

private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

def sign_session_jwt(payload_bytes: bytes) -> bytes:
    digest = hashlib.sha1(payload_bytes).hexdigest()
    return private_key.sign(
        digest.encode("utf-8"),
        padding.PKCS1v15(),
        algorithm="RS256",
    )`,
  },
  {
    id: "openssl-hybrid",
    title: "OpenSSL 混合抗量子演进配置",
    filename: "openssl-pqc-transition.cnf",
    language: "ini",
    description: "包含已迁移 X25519MLKEM768 与残留 ECDSA P-256 的过渡配置",
    content: `[tls_default]
MinProtocol = TLSv1.3
Groups = X25519MLKEM768:X25519:secp256r1
SignatureAlgorithms = ML-DSA-65:ecdsa_secp256r1_sha256
CipherSuites = TLS_AES_256_GCM_SHA384
Digest = SHA3-256`,
  },
];

export const FALLBACK_CERT_PRESETS: ScannerPresetCert[] = [
  {
    id: "rsa-2048-legacy",
    title: "遗留 RSA-2048 X.509 证书样例",
    description: "受 Shor 算法威胁的经典 2048 位 RSA 网关证书",
    pem_text: `-----BEGIN CERTIFICATE-----
Subject: CN=legacy-pay.corp.internal, O=Enterprise Payment Gateway
Issuer: CN=Legacy Corporate Root CA, O=Enterprise PKI
Serial Number: 4A:91:C2:08:77:EF:10:21
Not Before: 2025-01-01T00:00:00Z
Not After: 2027-01-01T00:00:00Z
Public Key Algorithm: rsaEncryption (2048 bit)
Signature Algorithm: sha256WithRSAEncryption
-----END CERTIFICATE-----`,
  },
  {
    id: "pqc-mldsa65-cert",
    title: "ML-DSA-65 抗量子服务证书样例",
    description: "符合 NIST FIPS 204 的企业零信任抗量子服务证书",
    pem_text: `-----BEGIN CERTIFICATE-----
Subject: CN=gateway.qshield.internal, O=QShield Zero-Trust Security
Issuer: CN=QShield Intermediate CA (ML-DSA-65), O=QShield PKI
Serial Number: 9F:18:44:CC:22:01:88:3A
Not Before: 2026-01-01T00:00:00Z
Not After: 2028-01-01T00:00:00Z
Public Key Algorithm: ML-DSA-65 (NIST Level 3)
Signature Algorithm: ML-DSA-65
-----END CERTIFICATE-----`,
  },
];
