"""Rules for finding cryptography that a quantum computer would break, or that is already weak.

Each rule matches how real code calls a library (not a bare word), so comments,
prose and variable names do not count. The corpus in tests/test_scanner.py
measures how many ordinary samples are found and how many harmless lines are
wrongly flagged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

QUANTUM = "quantum-vulnerable"   # broken by Shor's algorithm on a large fault-tolerant quantum computer
WEAK = "weak today"              # already broken or deprecated without any quantum computer

KEX_ADVICE = "ML-KEM-768 (FIPS 203), or a hybrid with X25519 during the transition"
SIG_ADVICE = "ML-DSA-65 (FIPS 204), or SLH-DSA (FIPS 205) for long-lived roots"


@dataclass(frozen=True)
class Rule:
    id: str
    algorithm: str
    severity: str
    advice: str
    pattern: re.Pattern


def _r(rule_id: str, algorithm: str, severity: str, advice: str, regex: str, flags: int = 0) -> Rule:
    return Rule(rule_id, algorithm, severity, advice, re.compile(regex, flags))


RULES: list[Rule] = [
    # ---------------------------------------------------------------- RSA
    _r("rsa-python", "RSA", QUANTUM, SIG_ADVICE, r"\brsa\.generate_private_key\s*\(|\bRSA\.(generate|import_key|construct)\s*\("),
    _r("rsa-go", "RSA", QUANTUM, SIG_ADVICE, r"\brsa\.(GenerateKey|GenerateMultiPrimeKey|SignPKCS1v15|SignPSS|EncryptOAEP|EncryptPKCS1v15)\s*\("),
    _r("rsa-java", "RSA", QUANTUM, SIG_ADVICE,
       r"(KeyPairGenerator|KeyFactory|Cipher)\.getInstance\(\s*\"RSA|Signature\.getInstance\(\s*\"[A-Za-z0-9]*with(RSA|RSAandMGF1)"),
    _r("rsa-node", "RSA", QUANTUM, SIG_ADVICE, r"generateKeyPair(Sync)?\(\s*['\"](rsa|rsa-pss)['\"]"),
    _r("rsa-webcrypto", "RSA", QUANTUM, SIG_ADVICE, r"name\s*:\s*['\"](RSA-OAEP|RSA-PSS|RSASSA-PKCS1-v1_5)['\"]"),
    _r("rsa-openssl-c", "RSA", QUANTUM, SIG_ADVICE, r"\bRSA_generate_key(_ex)?\s*\(|\bEVP_PKEY_RSA\b|\bEVP_RSA_gen\s*\("),
    _r("rsa-rust", "RSA", QUANTUM, SIG_ADVICE, r"\bRsaKeyPair\b|\bRsaPrivateKey::new\b"),
    _r("rsa-dotnet", "RSA", QUANTUM, SIG_ADVICE, r"\bRSA\.Create\s*\(|\bnew\s+RSACryptoServiceProvider\b"),
    _r("rsa-ruby", "RSA", QUANTUM, SIG_ADVICE, r"OpenSSL::PKey::RSA\.(new|generate)\b"),
    _r("rsa-php", "RSA", QUANTUM, SIG_ADVICE, r"\bOPENSSL_KEYTYPE_RSA\b"),
    _r("rsa-jwt", "RSA", QUANTUM, SIG_ADVICE, r"algorithms?\s*[=:]\s*\[?\s*['\"](RS|PS)(256|384|512)['\"]"),
    _r("rsa-terraform", "RSA", QUANTUM, SIG_ADVICE, r"algorithm\s*=\s*\"RSA\""),
    _r("rsa-cli", "RSA", QUANTUM, SIG_ADVICE, r"\bopenssl\s+(genrsa|rsautl)\b|-newkey\s+rsa:|\bssh-keygen\b[^\n]*-t\s+rsa\b"),
    _r("rsa-ssh", "RSA", QUANTUM, SIG_ADVICE, r"\b(ssh-rsa|rsa-sha2-256|rsa-sha2-512)\b"),
    _r("rsa-pem", "RSA", QUANTUM, SIG_ADVICE, r"-----BEGIN RSA (PRIVATE|PUBLIC) KEY-----"),
    _r("rsa-tls-suite", "RSA", QUANTUM, SIG_ADVICE, r"\b(ECDHE|DHE)-RSA-[A-Z0-9-]+|\bTLS_RSA_WITH_[A-Z0-9_]+"),
    # ---------------------------------------------------- elliptic curves
    _r("ec-python", "ECDSA/ECDH", QUANTUM, SIG_ADVICE,
       r"\bec\.generate_private_key\s*\(|\bec\.(SECP256R1|SECP384R1|SECP521R1|SECP256K1)\b|\bECC\.generate\s*\("),
    _r("ec-go", "ECDSA/ECDH", QUANTUM, SIG_ADVICE, r"\becdsa\.GenerateKey\s*\(|\belliptic\.P(224|256|384|521)\s*\(\)|\becdh\.P(256|384|521)\s*\(\)"),
    _r("ec-java", "ECDSA/ECDH", QUANTUM, KEX_ADVICE,
       r"(KeyPairGenerator|KeyAgreement|KeyFactory)\.getInstance\(\s*\"(EC|ECDH|ECDSA)\"|Signature\.getInstance\(\s*\"[A-Za-z0-9]*withECDSA"),
    _r("ec-node", "ECDSA/ECDH", QUANTUM, KEX_ADVICE, r"\bcreateECDH\s*\(|generateKeyPair(Sync)?\(\s*['\"]ec['\"]"),
    _r("ec-webcrypto", "ECDSA/ECDH", QUANTUM, KEX_ADVICE, r"name\s*:\s*['\"](ECDSA|ECDH)['\"]"),
    _r("ec-openssl-c", "ECDSA/ECDH", QUANTUM, KEX_ADVICE,
       r"\bEC_KEY_new_by_curve_name\s*\(|\bNID_X9_62_prime256v1\b|\bNID_secp(256k1|384r1|521r1)\b|\bEVP_PKEY_EC\b"),
    _r("ec-dotnet", "ECDSA/ECDH", QUANTUM, SIG_ADVICE, r"\bECDsa\.Create\s*\(|\bECDiffieHellman\.Create\s*\("),
    _r("ec-curve-name", "ECDSA/ECDH", QUANTUM, KEX_ADVICE, r"['\"](prime256v1|secp256r1|secp256k1|secp384r1|secp521r1|P-256|P-384|P-521)['\"]"),
    _r("ec-yaml", "ECDSA/ECDH", QUANTUM, SIG_ADVICE, r"^\s*algorithm\s*:\s*['\"]?ECDSA['\"]?\s*$", re.M),
    _r("ec-jwt", "ECDSA/ECDH", QUANTUM, SIG_ADVICE, r"algorithms?\s*[=:]\s*\[?\s*['\"]ES(256|256K|384|512)['\"]"),
    _r("ec-ssh-tls", "ECDSA/ECDH", QUANTUM, KEX_ADVICE, r"\becdsa-sha2-nistp(256|384|521)\b|\becdh-sha2-nistp\d+\b|\bECDHE-(ECDSA|RSA)-"),
    _r("ec-pem", "ECDSA/ECDH", QUANTUM, SIG_ADVICE, r"-----BEGIN EC PRIVATE KEY-----"),
    _r("ec-cli", "ECDSA/ECDH", QUANTUM, SIG_ADVICE, r"\bopenssl\s+ecparam\b|-newkey\s+ec:|\bssh-keygen\b[^\n]*-t\s+ecdsa\b"),
    # ------------------------------------------------- Curve25519 / Ed25519
    _r("x25519", "X25519", QUANTUM, KEX_ADVICE,
       r"\bX25519PrivateKey\b|\bx25519\.(GenerateKey|NewKeyFromSeed)\b|\bcurve25519-sha256\b|['\"]X25519['\"]"),
    _r("ed25519", "Ed25519", QUANTUM, SIG_ADVICE,
       r"\bEd25519PrivateKey\b|\bed25519\.(GenerateKey|NewKeyFromSeed|Sign)\s*\(|\bssh-ed25519\b|['\"]Ed25519['\"]|\bssh-keygen\b[^\n]*-t\s+ed25519\b"),
    # ----------------------------------------------- Diffie-Hellman and DSA
    _r("dh", "Diffie-Hellman", QUANTUM, KEX_ADVICE,
       r"\bdh\.generate_parameters\s*\(|\bcreateDiffieHellman\s*\(|getInstance\(\s*\"(DH|DiffieHellman)\"|\bdiffie-hellman-group\d+|\bDH_generate_parameters"),
    _r("dsa", "DSA", QUANTUM, SIG_ADVICE, r"\bdsa\.generate_private_key\s*\(|getInstance\(\s*\"DSA\"|\bssh-dss\b|\bDSA_generate_key\s*\("),
    # --------------------------------------------------------- weak today
    _r("md5", "MD5", WEAK, "SHA-256 or SHA3-256",
       r"\bhashlib\.md5\s*\(|getInstance\(\s*\"MD5\"|createHash\(\s*['\"]md5['\"]|\bMD5_(Init|Update|Final)\b|\bMD5\s*\(|Digest::MD5\b|\bmd5\s*\(\s*\$"),
    _r("sha1", "SHA-1", WEAK, "SHA-256 or SHA3-256",
       r"\bhashlib\.sha1\s*\(|getInstance\(\s*\"SHA-?1\"|createHash\(\s*['\"]sha1['\"]|\bSHA1withRSA\b|\bSHA1_(Init|Update|Final)\b"),
    _r("des", "DES/3DES", WEAK, "AES-256-GCM",
       r"getInstance\(\s*\"(DES|DESede|TripleDES)|\balgorithms\.TripleDES\b|\bDES3?\.new\s*\(|\bdes-ede3(-cbc)?\b|\bDES-CBC3-SHA\b"),
    _r("rc4", "RC4", WEAK, "AES-256-GCM", r"\b(ARC4|RC4)\.new\s*\(|getInstance\(\s*\"(RC4|ARCFOUR)\"|\bRC4-(SHA|MD5)\b"),
    _r("tls-old", "TLS 1.0/1.1", WEAK, "TLS 1.3",
       r"\bssl_protocols\b[^;\n]*\bTLSv1(\.1)?(?![.\d])|\bPROTOCOL_TLSv1(_1)?\b|\bTLSv1_(0|1)\b|\bMinVersion\s*:\s*tls\.VersionTLS1[01]\b"),
]

# Post-quantum algorithms are listed in the inventory but are not findings.
PQC = re.compile(r"\b(ML-KEM-(512|768|1024)|ML-DSA-(44|65|87)|SLH-DSA-[A-Za-z0-9-]+|Kyber(512|768|1024)|Dilithium[235]|X25519MLKEM768)\b")
