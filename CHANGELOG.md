# Changelog / 版本变更记录

All notable changes to this portfolio are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and both products adhere to [Semantic Versioning](https://semver.org/).

| Product | Current | Native C++20 engines |
| :--- | :---: | :---: |
| QuantumVista Studio (`01-quantum-cloud-platform/`) | **`9.0.0`** | **26** |
| QShield PQC Enterprise (`02-pqc-security-platform/`) | **`2.0.0`** | **7** (zero-dependency) |
| **Portfolio total** | — | **33** C++20 AVX2/OpenMP engines |

---

## [Portfolio 2026.12] — 2026-12-09

### QuantumVista Studio `v9.0.0` — Quantum Cryptanalysis & Bitcoin FTQC Lab (26 C++20 engines)

#### Added
- **26th C++20 engine `cpp_core/shor_ecdlp_grover_engine.cpp`** (`/W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /utf-8`, zero warnings):
  - `qv_shor_ecdlp_statevector` — exact statevector simulation of **Shor's elliptic-curve discrete logarithm** over prime-field curves $y^2 \equiv x^3 + ax + b \pmod p$ (incl. the `secp256k1` family $y^2 \equiv x^3 + 7$): affine group law over $\mathbb{F}_p$ with point at infinity, uniform superposition over $(x_1,x_2) \in [0,2^m)^2$, oracle $|x_1,x_2\rangle|x_2 G - x_1 Q\rangle$ (receiving only public key $Q$), **exact 2D inverse QFT**, optional depolarizing / phase noise, peak extraction, modular ridge solving $j_1 + d \cdot j_2 \equiv 0 \pmod r$ with rounding for $r \nmid 2^m$, and deterministic verification $d_{\text{rec}}G = Q$.
  - `qv_grover_pow_preimage` — exact $n$-qubit ($4 \le n \le 16$) Grover amplitude amplification with an ARX avalanche micro-hash oracle modelling Bitcoin `SHA256d` proof-of-work and `HASH160` pre-image search; full $P(k)$ trajectory and winning nonces.
  - `qv_ftqc_bitcoin_resource_estimate` — literature-anchored FTQC resource & runtime model across `surface_2d`, `xzzx_biased`, `litinski_active_volume`, `ibm_gross_qldpc` for 256-bit `secp256k1` vs Bitcoin's 600 s mempool and 3600 s congestion windows, plus RSA-2048/4096, Grover SHA-256d/HASH160, ML-KEM-768, ML-DSA-65, SLH-DSA-128s.
- `quantumvista/verticals/shor_ecdlp_bitcoin.py` and 4 public endpoints: `GET /api/v1/cryptanalysis/presets`, `POST /api/v1/cryptanalysis/ecdlp-shor`, `POST /api/v1/cryptanalysis/grover-pow`, `POST /api/v1/cryptanalysis/ftqc-bitcoin-resources`.
- New React workspace **「量子破译与比特币 FTQC」** (`cryptanalysis`): finite-field curve lattice, $2^m \times 2^m$ inverse-QFT interference heatmap, private-key recovery card, Grover oscillation curve, 4-architecture FTQC vs 600 s / 3600 s chart and cryptographic threat matrix.
- `examples/14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py` and `tests/test_v90_bitcoin_ecdlp_shor_grover.py`.

#### Changed
- Version `8.0.0` → `9.0.0`; `quantumvista doctor` verifies **`26/26`** C++20 engines.

### QShield PQC Enterprise `v2.0.0` — Bitcoin Post-Quantum Lab (7 zero-dependency C++20 engines)

#### Added
- **7th zero-dependency C++20 engine `cpp_core/bitcoin_secp256k1_pqc_engine.cpp`** (no OpenSSL / libsecp256k1):
  - FIPS 180-4 **SHA-256 / `SHA256d`** and ISO/IEC 10118-3 **RIPEMD-160 / `HASH160`**.
  - Full 256-bit **`secp256k1`** (4×64-bit limbs): field & scalar arithmetic, Jacobian point ops, compressed / uncompressed / x-only keys.
  - **RFC 6979 deterministic ECDSA** (low-S, compact 64-byte) and **BIP-340 Schnorr** (tagged hashes, official vectors).
  - **BIP-360 / `P2QRH` hybrid witness**: BIP-340 Schnorr + FIPS 204 `ML-DSA-44/65` or FIPS 205 `SLH-DSA-SHAKE-128s/128f`, bound to the UTXO sighash via a FIPS 202 `SHA3-256` commitment; any 1-bit tamper in classical sig, PQC sig or sighash is rejected natively.
  - Native KAT self-test `qs_bitcoin_secp256k1_kat_selftest` and OpenMP batch benchmark.
- Python package `qshield/bitcoin/`: Base58Check, BIP-173 Bech32, BIP-350 Bech32m, `P2QRH` witness-weight calculator, UTXO exposure auditor, Poisson 600 s mempool RBF sniping simulator.
- Endpoints: `GET /api/v1/bitcoin/status`, `POST /api/v1/bitcoin/keygen-addresses`, `POST /api/v1/bitcoin/audit-utxos`, `POST /api/v1/bitcoin/hybrid-migrate`.
- New React workspace **「比特币抗量子实验室」** (`bitcoin`): address-format exposure matrix, UTXO portfolio audit + mempool sniping curve, hybrid migration signing with 1-bit tamper interception and SegWit vByte / 4 MWU block-capacity chart.
- `examples/05_bitcoin_quantum_audit_and_pqc_migration.py` and `tests/test_bitcoin_secp256k1_pqc.py`.

#### Changed
- Version `1.0.0` → `2.0.0`; `qshield doctor` verifies **`7/7`** C++20 engines and the expanded KAT suite.

### Portfolio / Open-Source Governance

#### Added
- Root `LICENSE` (MIT), `SECURITY.md` (responsible disclosure + defensive quantum-cryptanalysis ethics statement), `CONTRIBUTING.md`, `CITATION.cff` (CFF 1.2.0), `CHANGELOG.md`, `.gitignore`.
- `.github/workflows/ci.yml` — Windows MSVC `/W4 /WX` 33-engine audit, Python 3.11 pytest for both products, Node 20 TypeScript + Vite builds, GitHub pre-flight audit; issue & PR templates.
- `launch_flagship.py` — `--check`, `--quantumvista`, `--qshield`, `--both` launcher for `:8765` / `:8788`.
- Technical whitepaper [`docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md).
- `scripts/github_preflight_audit.py` (secrets, tracked caches, OSS files, AST, Markdown links) and SVG figure `docs/figures/bitcoin_quantum_pqc_dashboard.svg`.
- Bilingual flagship READMEs: [`README.md`](README.md) (中文) and [`README_EN.md`](README_EN.md) (English).

#### Changed
- `scripts/verify_portfolio_links_and_versions.py` — `9.0.0` / `2.0.0` parity, `26 + 7 = 33` engine parity, `README_EN.md` link checks.
- `scripts/audit_portfolio_strict.py` — 33-engine audit → `docs/AUDIT_REPORT_33_ENGINES.json`.
- `scripts/verify_all.ps1` — adds QuantumVista Example 14, QShield Example 05 and the GitHub pre-flight stage.
- Root `docker-compose.yml` — `quantumvista-studio-v9` and `qshield-pqc-enterprise` v2.0 services.

---

## [QuantumVista Studio 8.0.0 / QShield PQC Enterprise 1.0.0] — 2026

### QuantumVista Studio `v8.0.0` (25 C++20 engines)
- Pure-software refactor: three-way ideal / custom Kraus / ZNE noise comparison, OpenQASM 3.0 / Qiskit / Cirq / PennyLane conversion with statevector equivalence, real CSV/JSON business solvers (Portfolio / VRP / MaxCut), 47 compute solvers, 52 canonical routes.

### QShield PQC Enterprise `v1.0.0` (6 zero-dependency C++20 engines)
- FIPS 202/203/204/205, AES-256-GCM, X25519, IETF hybrid envelope, CBOM scanner with CycloneDX 1.6 export, tamper-evident KMS, 3-tier SLH-DSA / ML-DSA PKI, Mosca HNDL compliance; 48/48 KATs, 29 routes.
