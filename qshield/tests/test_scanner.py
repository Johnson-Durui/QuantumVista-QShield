"""The scanner against a labelled corpus: 30 ordinary samples of quantum-vulnerable
code in many languages and formats, and harmless lines that must not be flagged.
The corpus started from the audit of 2026-12-22 (which found 12 of 30)."""

from pathlib import Path

import pytest

from qshield.scanner.engine import scan_path, scan_text

VULNERABLE = {
    "py cryptography RSA": ("a.py", "from cryptography.hazmat.primitives.asymmetric import rsa\nk = rsa.generate_private_key(public_exponent=65537, key_size=2048)\n"),
    "py pycryptodome RSA": ("b.py", "from Crypto.PublicKey import RSA\nkey = RSA.generate(2048)\n"),
    "py ec SECP256R1": ("c.py", "from cryptography.hazmat.primitives.asymmetric import ec\nk = ec.generate_private_key(ec.SECP256R1())\n"),
    "py x25519": ("c2.py", "from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey\nk = X25519PrivateKey.generate()\n"),
    "py hashlib md5": ("c3.py", "import hashlib\nd = hashlib.md5(b'x').hexdigest()\n"),
    "py pyjwt RS256": ("d.py", "import jwt\nt = jwt.encode(payload, key, algorithm='RS256')\n"),
    "go rsa.GenerateKey": ("e.go", "k, err := rsa.GenerateKey(rand.Reader, 2048)\n"),
    "go ecdsa P256": ("f.go", "k, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)\n"),
    "go ed25519": ("f2.go", "pub, priv, err := ed25519.GenerateKey(rand.Reader)\n"),
    "java KeyPairGenerator RSA": ("g.java", "KeyPairGenerator g = KeyPairGenerator.getInstance(\"RSA\");\ng.initialize(2048);\n"),
    "java Signature SHA256withRSA": ("h.java", "Signature s = Signature.getInstance(\"SHA256withRSA\");\n"),
    "java ECDH": ("h2.java", "KeyAgreement ka = KeyAgreement.getInstance(\"ECDH\");\n"),
    "node generateKeyPair rsa": ("i.js", "const { publicKey } = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 });\n"),
    "webcrypto RSA-OAEP": ("j.js", "await crypto.subtle.generateKey({ name: 'RSA-OAEP', modulusLength: 2048 }, true, ['encrypt']);\n"),
    "node createECDH": ("k.js", "const e = crypto.createECDH('secp256k1');\n"),
    "C OpenSSL RSA": ("l.c", "RSA_generate_key_ex(rsa, 2048, e, NULL);\n"),
    "C OpenSSL EVP RSA": ("m.c", "EVP_PKEY_CTX *c = EVP_PKEY_CTX_new_id(EVP_PKEY_RSA, NULL);\n"),
    "C OpenSSL EC": ("n.c", "EC_KEY *k = EC_KEY_new_by_curve_name(NID_X9_62_prime256v1);\n"),
    "rust ring rsa": ("o.rs", "let kp = ring::signature::RsaKeyPair::from_pkcs8(der)?;\n"),
    "csharp RSA.Create": ("p.cs", "using var rsa = RSA.Create(2048);\n"),
    "ruby OpenSSL RSA": ("q.rb", "key = OpenSSL::PKey::RSA.new(2048)\n"),
    "php openssl_pkey_new": ("r.php", "$k = openssl_pkey_new(['private_key_type' => OPENSSL_KEYTYPE_RSA, 'private_key_bits' => 2048]);\n"),
    "nginx TLSv1.2 ECDHE": ("s.conf", "ssl_protocols TLSv1.2;\nssl_ciphers ECDHE-RSA-AES128-GCM-SHA256;\n"),
    "sshd HostKeyAlgorithms": ("sshd_config", "HostKeyAlgorithms ssh-rsa,ecdsa-sha2-nistp256\nKexAlgorithms curve25519-sha256\n"),
    "terraform RSA": ("t.tf", "resource \"tls_private_key\" \"k\" { algorithm = \"RSA\" rsa_bits = 2048 }\n"),
    "k8s cert-manager ECDSA": ("u.yaml", "privateKey:\n  algorithm: ECDSA\n  size: 256\n"),
    "openssl genrsa in script": ("v.sh", "openssl genrsa -out k.pem 2048\n"),
    "openssl req newkey": ("w.sh", "openssl req -newkey rsa:2048 -nodes -x509\n"),
    "ssh-keygen": ("x.sh", "ssh-keygen -t rsa -b 2048\n"),
    "PEM file RSA": ("y.pem", "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----\n"),
}

HARMLESS = {
    "comment only": ("n1.py", "# we removed RSA-2048 in 2024\n"),
    "docstring about RSA": ("n2.py", '"""Explains why RSA-2048 is unsafe."""\n'),
    "variable named des": ("n3.py", "des = destination\nmodes = [1,2]\n"),
    "word 'describes'": ("n4.py", "print('This describes nodes')\n"),
    "ML-KEM name in string": ("n5.py", "name = 'ML-KEM-768'\n"),
    "md5 in a comment": ("n6.py", "# md5 is not used here\n"),
    "C comment": ("n7.c", "/* RSA_generate_key_ex(rsa, 2048) was removed */\nint x = 1; // EVP_PKEY_RSA\n"),
    "multi-line docstring": ("n8.py", 'def f():\n    """\n    rsa.generate_private_key() is gone.\n    """\n    return 1\n'),
    "URL in JS": ("n9.js", "const u = 'https://example.com/rsa';\n"),
}


@pytest.mark.parametrize("name", sorted(VULNERABLE))
def test_every_vulnerable_sample_is_found(name):
    filename, text = VULNERABLE[name]
    assert scan_text(text, filename).findings, name


@pytest.mark.parametrize("name", sorted(HARMLESS))
def test_harmless_lines_are_not_findings(name):
    filename, text = HARMLESS[name]
    assert not scan_text(text, filename).findings, name


def test_post_quantum_names_are_listed_but_not_flagged():
    rep = scan_text("name = 'ML-KEM-768'\nsig = 'ML-DSA-65'\n", "n.py")
    assert not rep.findings
    assert [m["name"] for m in rep.post_quantum_mentions] == ["ML-KEM-768", "ML-DSA-65"]


def test_workspace_scan_opens_every_file(tmp_path: Path):
    for filename, text in VULNERABLE.values():
        (tmp_path / filename).write_text(text, encoding="utf-8")
    rep = scan_path(tmp_path)
    assert rep.files_scanned == len(VULNERABLE)
    assert {f.file for f in rep.findings} == {fn for fn, _ in VULNERABLE.values()}


@pytest.mark.parametrize("parent", ["data", "build", "dist", "venv", "node_modules"])
def test_project_inside_a_folder_with_an_excluded_name_is_still_scanned(tmp_path: Path, parent):
    proj = tmp_path / parent / "myapp"
    proj.mkdir(parents=True)
    (proj / "a.py").write_text(VULNERABLE["py cryptography RSA"][1], encoding="utf-8")
    rep = scan_path(proj)
    assert rep.files_scanned == 1 and rep.findings


def test_no_silent_file_limit(tmp_path: Path):
    for i in range(300):
        (tmp_path / f"f{i:03}.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "zz_vulnerable.py").write_text(VULNERABLE["py cryptography RSA"][1], encoding="utf-8")
    rep = scan_path(tmp_path)
    assert rep.files_scanned == 301
    assert [f.file for f in rep.findings] == ["zz_vulnerable.py"]


def test_skipped_files_are_reported(tmp_path: Path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.js").write_text("crypto.createECDH('x')", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    rep = scan_path(tmp_path)
    assert rep.files_scanned == 0
    assert rep.files_skipped == {"excluded folder": 1, "not a source or configuration file type": 1}
