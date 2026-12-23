[中文](README.md) · [Back to Spear and Shield](../README.en.md)

# QShield

A post-quantum cryptography library written from scratch: ML-KEM (FIPS 203), ML-DSA (FIPS 204) and SLH-DSA (FIPS 205) in C++20, with no cryptographic dependency, callable from Python.

This is research code. It has not been audited and is not hardened against side channels. Do not protect anything real with it.

## Install

```bash
pip install ./qshield
qshield doctor
```

Run this in the root folder of the repository. You need Python 3.10 or later and a C++20 compiler. `qshield doctor` checks the installed library with about a hundred official test cases and takes a few seconds.

## Command line

Sign a file, change one word, and the signature is void:

```console
$ qshield keygen --label me
Passphrase:
Repeat it:
ML-DSA-65 key "me", id 55213efee08110b5
public key 1952 bytes, fingerprint 050f6467a7e2f7455be070946a217884
$ qshield sign note.txt --key me
Passphrase:
wrote note.txt.sig (3309 bytes)
$ qshield verify note.txt --key me --signature note.txt.sig
valid
# now change one word in note.txt
$ qshield verify note.txt --key me --signature note.txt.sig
INVALID
```

Secret keys are stored in `~/.qshield`, encrypted with the passphrase you type. The passphrase itself is never stored.

| Command | What it does |
|---|---|
| `qshield conformance` | run the official test cases that come with the package and list the result for every algorithm |
| `qshield keygen` / `keys` | make and list keys |
| `qshield sign` / `verify` | sign a file, verify a signature |
| `qshield encrypt` / `decrypt` | encrypt and decrypt a file (X25519 together with ML-KEM-768, in a format of this project's own) |
| `qshield scan PATH` | look in source code for algorithms a quantum computer could break |
| `qshield address ADDRESS` | explain what a Bitcoin address reveals |
| `qshield p2mr FILE.json` | build a P2MR address following the BIP-360 draft |
| `qshield serve` | offer the same functions as an HTTP API on this computer; needs `pip install "./qshield[server]"` |

Exit codes: 0 means done; 1 means the answer is no, such as an invalid signature, a changed file or findings of a scan; 2 means it could not be done, and the reason follows `error:`.

## From Python

```python
from qshield import crypto

ek, dk = crypto.mlkem_keygen(768)            # public key, secret key
ciphertext, key = crypto.mlkem_encaps(768, ek)
assert crypto.mlkem_decaps(768, dk, ciphertext) == key

pk, sk = crypto.mldsa_keygen(65)
signature = crypto.mldsa_sign(65, sk, b"hello")
assert crypto.mldsa_verify(65, pk, b"hello", signature)
assert not crypto.mldsa_verify(65, pk, b"hellp", signature)
```

An input of the wrong length is an error. Without the C++ library every function raises an error; nothing switches to another implementation.

## What is inside

| Algorithm | Standard | Source |
|---|---|---|
| ML-KEM-512 / 768 / 1024 | FIPS 203 | [ml_kem_fips203.cpp](cpp_core/ml_kem_fips203.cpp) |
| ML-DSA-44 / 65 / 87 with contexts, pre-hashing and external μ | FIPS 204 | [ml_dsa_fips204.cpp](cpp_core/ml_dsa_fips204.cpp) |
| SLH-DSA, all twelve parameter sets | FIPS 205 | [slh_dsa_fips205.cpp](cpp_core/slh_dsa_fips205.cpp) |
| SHA-3, SHAKE, AES-256-GCM, X25519 | FIPS 202, SP 800-38D, RFC 7748 | [keccak_and_aes_gcm.cpp](cpp_core/keccak_and_aes_gcm.cpp) and others |
| SHA-2, HMAC | FIPS 180-4, FIPS 198-1 | [sha2_and_hash_api.cpp](cpp_core/sha2_and_hash_api.cpp) |
| ECDSA and Schnorr signatures on secp256k1, Taproot, P2MR | BIP-340, BIP-341, BIP-360 draft | [bitcoin_secp256k1.cpp](cpp_core/bitcoin_secp256k1.cpp) |

The [verification record](../docs/VERIFICATION.md) says how many official test cases each algorithm passes.

## Good to know

- The scanner finds all 30 samples in its tests and leaves the harmless lines alone. Its rules were written with those samples in view, so on your code it will miss some things and mistake others.
- QSENV1, the file format of `encrypt`, is this project's own. No other software opens it.
- `qshield.bitcoin.dualsig` binds a Schnorr signature and an ML-DSA signature together. It is an experiment, not a Bitcoin proposal. BIP-360 defines only the P2MR output and contains no quantum-resistant signature.
- The HTTP API listens on 127.0.0.1 only, makes a new token at each start, and refuses requests sent by other websites.
