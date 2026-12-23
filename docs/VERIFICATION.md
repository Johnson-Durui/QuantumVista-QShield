# Verification

这一页由 `python scripts/verification.py` 跑完全部官方测试向量后生成，不要手改。CI 会重跑一遍，数字对不上就不通过。

Written by `python scripts/verification.py` after running every official test vector; do not edit it by hand. CI runs it again and fails when a number differs.

## Where the vectors come from

- [usnistgov/ACVP-Server](https://github.com/usnistgov/ACVP-Server/tree/3adf0837732eab0f801b387692b2db2166687208) at `3adf0837732e`. NIST's Automated Cryptographic Validation Protocol: the official test vectors for the hash, encryption and signature standards of NIST.
- [bitcoin/bips](https://github.com/bitcoin/bips/tree/0920e60638546bbb982dd5f2b7ad21a9f4617ea6) at `0920e6063854`. Test vectors of BIP-340 (Schnorr), BIP-341 (Taproot) and the draft BIP-360 (P2MR).
- [C2SP/wycheproof](https://github.com/C2SP/wycheproof/tree/cb2308fa39a7451e03405ef4796d62dc9924d82d) at `cb2308fa39a7`. C2SP Wycheproof: malformed and borderline inputs, collected from mistakes found in other libraries.

`scripts/vectors.lock.json` holds the SHA-256 of every file. `scripts/fetch_vectors.py` refuses a file that does not match it.

## QShield: 19,862 cases, 18,885 passed, 0 failed, 977 skipped

| Source | Algorithm | Cases | Passed | Failed | Skipped |
|---|---|---:|---:|---:|---:|
| NIST ACVP | ML-KEM | 501 | 501 | 0 | 0 |
| NIST ACVP | ML-DSA | 1,335 | 1,335 | 0 | 0 |
| NIST ACVP | SLH-DSA | 3,090 | 2,496 | 0 | 594 |
| NIST ACVP | SHA-2 | 5,150 | 5,126 | 0 | 24 |
| NIST ACVP | SHA-3 | 4,598 | 4,582 | 0 | 16 |
| NIST ACVP | HMAC | 300 | 300 | 0 | 0 |
| NIST ACVP | AES-GCM | 60 | 0 | 0 | 60 |
| Wycheproof | AES-GCM | 316 | 105 | 0 | 211 |
| Wycheproof | X25519 | 518 | 518 | 0 | 0 |
| Wycheproof | HMAC | 348 | 348 | 0 | 0 |
| Wycheproof | secp256k1 ECDSA | 716 | 644 | 0 | 72 |
| Wycheproof | ML-KEM | 1,725 | 1,725 | 0 | 0 |
| Wycheproof | ML-DSA | 1,138 | 1,138 | 0 | 0 |
| bitcoin/bips | BIP-340 Schnorr | 27 | 27 | 0 | 0 |
| bitcoin/bips | BIP-341 Taproot | 7 | 7 | 0 | 0 |
| bitcoin/bips | BIP-360 P2MR | 33 | 33 | 0 | 0 |
| | **all** | **19,862** | **18,885** | **0** | **977** |

A case passes when the C++ library, called through its public Python interface, returns the official answer byte for byte, or refuses an input that the official file marks as invalid. Nothing falls back to another library: without the native library every call raises an error.

These are test vectors, run by the authors of the code. They are not a CAVP certificate, an audit or a side-channel evaluation.

### Why cases are skipped

| Cases | Reason |
|---:|---|
| 594 | parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| 108 | 128-bit key / 128-bit tag not offered |
| 103 | 192-bit key / 128-bit tag not offered |
| 72 | valid in general, but high-S signatures are refused on purpose (Bitcoin rule BIP-146) |
| 60 | 128-bit keys are not implemented (AES-256 only) |
| 40 | large-data test (gigabytes of input) not run |

### Every parameter set and function

| Source | Family | Parameter set | Function | Cases | Passed | Failed | Skipped (why) |
|---|---|---|---|---:|---:|---:|---|
| NIST ACVP | ML-KEM | ML-KEM-512 | keyGen | 25 | 25 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-768 | keyGen | 25 | 25 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-1024 | keyGen | 25 | 25 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-512 | encapsulation | 50 | 50 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-768 | encapsulation | 50 | 50 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-1024 | encapsulation | 50 | 50 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-512 | decapsulation | 52 | 52 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-768 | decapsulation | 52 | 52 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-1024 | decapsulation | 52 | 52 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-512 | decapsulation key check | 20 | 20 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-512 | encapsulation key check | 20 | 20 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-768 | decapsulation key check | 20 | 20 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-768 | encapsulation key check | 20 | 20 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-1024 | decapsulation key check | 20 | 20 | 0 |  |
| NIST ACVP | ML-KEM | ML-KEM-1024 | encapsulation key check | 20 | 20 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | keyGen | 25 | 25 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | keyGen | 25 | 25 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | keyGen | 25 | 25 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigGen pure | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigGen prehash | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigGen pure | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigGen prehash | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigGen pure | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigGen prehash | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigGen external_mu | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigGen internal | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigGen external_mu | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigGen internal | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigGen external_mu | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigGen internal | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigGen pure hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigGen prehash hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigGen pure hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigGen prehash hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigGen pure hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigGen prehash hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigGen external_mu hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigGen internal hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigGen external_mu hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigGen internal hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigGen external_mu hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigGen internal hedged | 45 | 45 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigVer pure | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigVer prehash | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigVer pure | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigVer prehash | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigVer pure | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigVer prehash | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigVer external_mu | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-44 | sigVer internal | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigVer external_mu | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-65 | sigVer internal | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigVer external_mu | 15 | 15 | 0 |  |
| NIST ACVP | ML-DSA | ML-DSA-87 | sigVer internal | 15 | 15 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | keyGen | 20 | 20 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | keyGen | 5 | 0 | 0 | 5 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | keyGen | 5 | 0 | 0 | 5 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | keyGen | 5 | 0 | 0 | 5 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | keyGen | 5 | 0 | 0 | 5 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | keyGen | 5 | 0 | 0 | 5 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | keyGen | 5 | 0 | 0 | 5 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigGen pure | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigGen prehash | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigGen internal | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigGen pure hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigGen prehash hedged | 24 | 24 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigGen internal hedged | 14 | 14 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigGen internal | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigGen internal | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigGen internal | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigGen internal | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigGen internal | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigGen internal | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigGen pure | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigGen prehash | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigGen pure | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigGen prehash | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigGen pure | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigGen prehash | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigGen pure | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigGen prehash | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigGen pure | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigGen prehash | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigGen pure | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigGen prehash | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigGen internal hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigGen internal hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigGen internal hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigGen internal hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigGen internal hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigGen internal hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigGen pure hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigGen prehash hedged | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigGen pure hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigGen prehash hedged | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigGen pure hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigGen prehash hedged | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigGen pure hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigGen prehash hedged | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigGen pure hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigGen prehash hedged | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigGen pure hedged | 7 | 0 | 0 | 7 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigGen prehash hedged | 12 | 0 | 0 | 12 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128f | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192f | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256f | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128f | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192f | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256f | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigVer pure | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigVer prehash | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128s | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192s | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256s | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128s | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192s | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256s | sigVer internal | 28 | 28 | 0 |  |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigVer internal | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigVer internal | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigVer internal | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigVer internal | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigVer internal | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigVer internal | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigVer pure | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-128-24 | sigVer prehash | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigVer pure | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-192-24 | sigVer prehash | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigVer pure | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHAKE-256-24 | sigVer prehash | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigVer pure | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-128-24 | sigVer prehash | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigVer pure | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-192-24 | sigVer prehash | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigVer pure | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SLH-DSA | SLH-DSA-SHA2-256-24 | sigVer prehash | 14 | 0 | 0 | 14 parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets |
| NIST ACVP | SHA-2 | SHA2-224 | hash, partial last byte | 433 | 433 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-224 | hash | 79 | 79 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-224 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-224 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-2 | SHA2-256 | hash | 512 | 512 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-256 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-256 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-2 | SHA2-384 | hash, partial last byte | 892 | 892 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-384 | hash | 132 | 132 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-384 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-384 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-2 | SHA2-512 | hash | 1024 | 1024 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-512 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-512 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-2 | SHA2-512/224 | hash, partial last byte | 878 | 878 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-512/224 | hash | 146 | 146 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-512/224 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-512/224 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-2 | SHA2-512/256 | hash | 1024 | 1024 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-512/256 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-2 | SHA2-512/256 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-3 | SHA3-224 | hash, partial last byte | 1095 | 1095 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-224 | hash | 163 | 163 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-224 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-224 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-3 | SHA3-256 | hash, partial last byte | 1043 | 1043 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-256 | hash | 151 | 151 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-256 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-256 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-3 | SHA3-384 | hash, partial last byte | 820 | 820 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-384 | hash | 118 | 118 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-384 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-384 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-3 | SHA3-512 | hash, partial last byte | 596 | 596 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-512 | hash | 86 | 86 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-512 | Monte Carlo | 1 | 1 | 0 |  |
| NIST ACVP | SHA-3 | SHA3-512 | LDT | 4 | 0 | 0 | 4 large-data test (gigabytes of input) not run |
| NIST ACVP | SHA-3 | SHAKE-128 | XOF | 269 | 269 | 0 |  |
| NIST ACVP | SHA-3 | SHAKE-256 | XOF, partial last byte | 196 | 196 | 0 |  |
| NIST ACVP | SHA-3 | SHAKE-256 | XOF | 41 | 41 | 0 |  |
| NIST ACVP | HMAC | HMAC-SHA2-256 | MAC | 150 | 150 | 0 |  |
| NIST ACVP | HMAC | HMAC-SHA3-256 | MAC | 150 | 150 | 0 |  |
| NIST ACVP | AES-GCM | AES-128 | encrypt | 30 | 0 | 0 | 30 128-bit keys are not implemented (AES-256 only) |
| NIST ACVP | AES-GCM | AES-128 | decrypt | 30 | 0 | 0 | 30 128-bit keys are not implemented (AES-256 only) |
| Wycheproof | AES-GCM | AES-128 | AEAD | 108 | 0 | 0 | 108 128-bit key / 128-bit tag not offered |
| Wycheproof | AES-GCM | AES-256 | AEAD | 105 | 105 | 0 |  |
| Wycheproof | AES-GCM | AES-192 | AEAD | 103 | 0 | 0 | 103 192-bit key / 128-bit tag not offered |
| Wycheproof | X25519 | X25519 | key agreement | 518 | 518 | 0 |  |
| Wycheproof | HMAC | HMAC-SHA3-256 | MAC | 174 | 174 | 0 |  |
| Wycheproof | HMAC | HMAC-SHA2-256 | MAC | 174 | 174 | 0 |  |
| Wycheproof | secp256k1 ECDSA | Bitcoin rules (DER, low-S) | verify | 464 | 464 | 0 |  |
| Wycheproof | secp256k1 ECDSA | raw r||s | verify | 252 | 180 | 0 | 72 valid in general, but high-S signatures are refused on purpose (Bitcoin rule BIP-146) |
| Wycheproof | ML-KEM | ML-KEM-512 | decapsulation (seed key) | 200 | 200 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-512 | encapsulation | 261 | 261 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-512 | keyGen | 100 | 100 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-512 | decapsulation (expanded key) | 9 | 9 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-768 | decapsulation (seed key) | 201 | 201 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-768 | encapsulation | 265 | 265 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-768 | keyGen | 100 | 100 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-768 | decapsulation (expanded key) | 9 | 9 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-1024 | decapsulation (seed key) | 202 | 202 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-1024 | encapsulation | 269 | 269 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-1024 | keyGen | 100 | 100 | 0 |  |
| Wycheproof | ML-KEM | ML-KEM-1024 | decapsulation (expanded key) | 9 | 9 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-44 | verify | 180 | 180 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-44 | sign (seed key) | 86 | 86 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-44 | sign (expanded key) | 73 | 73 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-65 | verify | 210 | 210 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-65 | sign (seed key) | 105 | 105 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-65 | sign (expanded key) | 78 | 78 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-87 | verify | 241 | 241 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-87 | sign (seed key) | 96 | 96 | 0 |  |
| Wycheproof | ML-DSA | ML-DSA-87 | sign (expanded key) | 69 | 69 | 0 |  |
| bitcoin/bips | BIP-340 Schnorr | secp256k1 | sign | 8 | 8 | 0 |  |
| bitcoin/bips | BIP-340 Schnorr | secp256k1 | verify | 19 | 19 | 0 |  |
| bitcoin/bips | BIP-341 Taproot | output | scriptPubKey | 7 | 7 | 0 |  |
| bitcoin/bips | BIP-360 P2MR | output | construction | 10 | 10 | 0 |  |
| bitcoin/bips | BIP-360 P2MR | spend | script-path spend | 12 | 12 | 0 |  |
| bitcoin/bips | BIP-360 P2MR | spend | invalid spend | 11 | 11 | 0 |  |

Repeat it: `python scripts/fetch_vectors.py`, then `qshield conformance --pack vectors-cache/full.jsonl.gz`. The installed package carries a smaller selection of the same files; `qshield conformance` runs it in a minute or two.

<!-- simulator:start -->
## QuantumVista against independent tools

Written by `quantumvista/tests/reference/run_reference.py` on Windows, AMD64. CI runs the same
comparisons on Linux and fails outside the limits; the last digits differ from one compiler to the next.

| engine | compared with | what is compared | cases | largest difference |
|---|---|---|---:|---|
| state vector | Qiskit 2.6.3 | amplitudes of random circuits with every gate, exported as OpenQASM 2 and read by Qiskit | 40 | 1.4e-15 |
| density matrix | NumPy 2.5.5 | density matrix of random noisy circuits, against explicit Kraus sums (depolarizing, T1, dephasing) | 12 | 1.0e-15 |
| stabilizer | Stim 1.16.0 | set of possible outcomes (affine subspace spanned by 400 shots) of random Clifford circuits on 10 to 200 qubits; difference = circuits where the sets differ | 20 | 0 |
| MPS | NumPy 2.5.5 | Schmidt entropy of every bond and ⟨Z⟩ of every qubit, 10-qubit random circuits, against the full state | 8 | 5.6e-15 |
| noisy MPO | NumPy 2.5.5 | ⟨Z⟩ of every qubit and purity of noisy one-dimensional circuits without truncation, against Kraus sums | 6 | 1.3e-14 |
| TEBD spin chain | NumPy 2.5.5 | ⟨Z⟩ of 8 spins after t = 0.8 in 64 second-order Trotter steps, against exp(-iHt); the difference is the Trotter error | 3 | 5.3e-05 |
| Lanczos | NumPy 2.5.5 | lowest distinct eigenvalues of random Pauli sums and two spin models (4 to 10 qubits), against dense diagonalisation | 10 | 4.9e-09 |
| VQE energy and gradient | NumPy 2.5.5 | energy of the ansatz and its parameter-shift gradient, against a NumPy state and central finite differences (step 1e-5) | 4 | 5.9e-11 |
| matching decoder | PyMatching 2.4.0 | weight of the minimum-weight correction, surface codes d = 3 to 9, one round and four rounds in space and time, shot by shot | 2400 | 0 |
| phenomenological surface code | Stim 1.16.0 | logical error rate of the engine against the same decoder on Stim's samples, d = 3, 3 noisy rounds and a perfect one, p = 0.03 for data and measurement errors | 40000 | 0.0025 (0.0852 against 0.0826) |
| phenomenological decoder | PyMatching 2.4.0 | weight of the minimum-weight correction on the same 4000 Stim samples, same graph and weights, d = 3, 3 noisy rounds and a perfect one, p = 0.03 for data and measurement errors | 4000 | 0 |
| phenomenological decoder | PyMatching 2.4.0 | for information: samples among these 4000 where the two decoders choose different corrections of the same weight and the logical result differs, d = 3, 3 noisy rounds and a perfect one, p = 0.03 for data and measurement errors | 4000 | 181 |
| phenomenological decoder | Stim 1.16.0 + PyMatching 2.4.0 | for information: logical error rate when PyMatching takes its weights from Stim's error model (parallel edges merged), against the engine, d = 3, 3 noisy rounds and a perfect one, p = 0.03 for data and measurement errors | 40000 | 0.0142 (0.0852 against 0.0709) |
| phenomenological surface code | Stim 1.16.0 | logical error rate of the engine against the same decoder on Stim's samples, d = 5, 5 noisy rounds and a perfect one, p = 0.02 for data and measurement errors | 40000 | 0.0004 (0.0345 against 0.0340) |
| phenomenological decoder | PyMatching 2.4.0 | weight of the minimum-weight correction on the same 4000 Stim samples, same graph and weights, d = 5, 5 noisy rounds and a perfect one, p = 0.02 for data and measurement errors | 4000 | 0 |
| phenomenological decoder | PyMatching 2.4.0 | for information: samples among these 4000 where the two decoders choose different corrections of the same weight and the logical result differs, d = 5, 5 noisy rounds and a perfect one, p = 0.02 for data and measurement errors | 4000 | 94 |
| phenomenological decoder | Stim 1.16.0 + PyMatching 2.4.0 | for information: logical error rate when PyMatching takes its weights from Stim's error model (parallel edges merged), against the engine, d = 5, 5 noisy rounds and a perfect one, p = 0.02 for data and measurement errors | 40000 | 0.0043 (0.0345 against 0.0301) |
| BP+OSD decoder | ldpc 2.4.1 | logical block error rate of the [[72, 12, 6]] bivariate bicycle code, p = 0.03, independent samples; ldpc with min-sum scaling 0.8, 40 iterations, OSD-CS of order 12 | 8000 | 0.0000 (0.0393 against 0.0393) |
| BP+OSD decoder | ldpc 2.4.1 | logical block error rate of the [[72, 12, 6]] bivariate bicycle code, p = 0.06, independent samples; ldpc with min-sum scaling 0.8, 40 iterations, OSD-CS of order 12 | 8000 | 0.0030 (0.2505 against 0.2535) |
| Grover search | closed form | success probability after every iteration, against sin^2((2k + 1) theta), 6 to 14 qubits | 5 | 1.8e-13 |
| Shor, elliptic curves | NumPy 2.5.5 | outcome distribution and both success rates on y^2 = x^3 + 7 over F_13, F_43, F_79, F_97, against an oracle built from the secret and a 2D FFT | 15 | 7.8e-16 |

17 of 17 comparisons are within their limits.
For error rates the limit is four standard deviations of the difference of two independent estimates.
Where several corrections have the same minimum weight, two matching decoders may pick different ones; this changes
single shots, not the error rates. Rows marked "for information" have no limit and are not counted.
<!-- simulator:end -->
