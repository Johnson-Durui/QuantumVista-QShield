"""Without the native library, nothing pretends to work: every cryptographic call raises,
the doctor fails, and the server refuses to start. (CI also runs this file in a job
where the library was never built.)"""

import os
import subprocess
import sys
import textwrap


def _run(code: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, QSHIELD_LIB=os.path.join(os.path.dirname(__file__), "no-such-library.bin"))
    # started in the folder that holds the package: in the root of the repository, `qshield` is the project folder
    project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], env=env, cwd=project, capture_output=True,
                          text=True, timeout=120)


def test_every_crypto_function_raises_without_the_library():
    res = _run("""
        import inspect
        from qshield import crypto
        from qshield.native import NativeCoreUnavailable
        calls = {
            "random_bytes": (8,), "hash": ("SHA3-256", b"x"), "sha256": (b"x",), "sha256d": (b"x",),
            "ripemd160": (b"x",), "hash160": (b"x",), "hmac_sha3_256": (b"k", b"m"), "hmac_sha256": (b"k", b"m"),
            "hkdf_sha3_256": (b"s", b"i", b"n", 32), "aes256_gcm_encrypt": (bytes(32), bytes(12), b"", b"x"),
            "aes256_gcm_decrypt": (bytes(32), bytes(12), b"", b"x", bytes(16)), "x25519_keygen": (),
            "x25519": (bytes(32), bytes(32)), "mlkem_keygen": (768,), "mlkem_sizes": (768,),
            "mldsa_keygen": (65,), "mldsa_sizes": (65,), "slhdsa_keygen": ("SLH-DSA-SHAKE-128f",),
            "envelope_keygen": (), "secp256k1_pubkey": (bytes(31) + b"\\x01",), "tagged_hash": ("t", b""),
            "tapleaf_hash": (0xC0, b""), "dualsig_sizes": (65,),
        }
        missing = [n for n in calls if not hasattr(crypto, n)]
        assert not missing, missing
        for name, args in calls.items():
            try:
                getattr(crypto, name)(*args)
            except NativeCoreUnavailable:
                continue
            raise SystemExit(f"{name} did not raise")
        print("all raised", len(calls))
    """)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "all raised" in res.stdout


def test_doctor_and_serve_refuse_without_the_library():
    for cmd in ("doctor", "serve"):
        res = _run(f"from qshield.cli import main; raise SystemExit(main(['{cmd}']))")
        assert res.returncode == 2, (cmd, res.stdout, res.stderr)
        assert "native library is missing" in res.stderr
