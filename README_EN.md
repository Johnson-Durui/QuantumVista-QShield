# Pure-Software Dual-Flagship Quantum Computing, Bitcoin Quantum Cryptanalysis & Post-Quantum Security Engineering Suite

<p align="center">
  <a href="README_EN.md"><img src="https://img.shields.io/badge/Language-English-10b981?style=for-the-badge" alt="English"></a>
  <a href="README.md"><img src="https://img.shields.io/badge/文档语言-简体中文-0ea5e9?style=for-the-badge" alt="简体中文"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge" alt="MIT License"></a>
  <a href="docs/BENCHMARK_REPORT.md"><img src="https://img.shields.io/badge/C%2B%2B20%20AVX2%2FOpenMP-33%2F33%20Engines%20(%2FW4%20%2FWX%200%20Warnings)-22c55e?style=for-the-badge" alt="33 C++20 Engines"></a>
  <a href="https://github.com/Johnson-Durui/QuantumVista-QShield/actions/workflows/ci.yml"><img src="https://github.com/Johnson-Durui/QuantumVista-QShield/actions/workflows/ci.yml/badge.svg" alt="Flagship CI"></a>
  <a href="docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md"><img src="https://img.shields.io/badge/Whitepaper-Shor%20ECDLP%20%26%20BIP--360%20P2QRH-6366f1?style=for-the-badge" alt="Technical Whitepaper"></a>
</p>

> **[English](README_EN.md)** | **[简体中文旗舰文档](README.md)** · **[Technical Whitepaper (Bitcoin Shor ECDLP & BIP-360 PQC)](docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)** · **[33-Engine Benchmark Report](docs/BENCHMARK_REPORT.md)** · **[Architecture & 19 ADRs](docs/ARCHITECTURE_AND_ADR.md)** · **[API Reference](docs/API_REFERENCE.md)** · **[Security & Ethics Policy](SECURITY.md)**

---

**Two completely standalone, zero-hardware-dependency, production-grade open-source pure-software flagship platforms**: delivering **`33` zero-warning (`/W4 /WX`) native C++20 AVX2+FMA+OpenMP engines** (`26` quantum simulation / QEC / cryptanalysis engines + `7` zero-dependency post-quantum cryptographic engines), **`74,181` lines of effective code** (`197` Python files with **`0` AST security findings**), **`89` canonical FastAPI / WebSocket / Prometheus endpoints** (`56` + `33`; `90` total routes incl. `/api/health`), **`229` automated tests passing** (`154` + `6` + `69`, `0` failures), **`19/19` runnable end-to-end examples**, and two **code-split React 18 / TypeScript dual-theme (Dark & Light) scientific consoles**:

1. **[`01-quantum-cloud-platform/`](01-quantum-cloud-platform/README.md) — QuantumVista Studio `v9.0.0`** (`:8765`, `26` C++20 engines): 5-engine heterogeneous simulation fabric, 6 fault-tolerant QEC families, multi-level SABRE/ZX compiler, 3-way custom noise & gate-folding ZNE comparison, real CSV/JSON business optimization solvers, and the **v9.0 Quantum Cryptanalysis & Bitcoin FTQC Lab** (exact quantum statevector simulation of **Shor's Elliptic Curve Discrete Logarithm (`ECDLP`) with 2D Inverse QFT**, **Grover PoW pre-image amplitude amplification**, and **4-architecture FTQC physical resource estimates for 256-bit `secp256k1` vs Bitcoin's 600 s mempool window**).
2. **[`02-pqc-security-platform/`](02-pqc-security-platform/README.md) — QShield PQC Enterprise `v2.0.0`** (`:8788`, `7` zero-dependency C++20 engines): zero-OpenSSL NIST FIPS 202/203/204/205 + SP 800-38D AES-256-GCM + RFC 7748 X25519, CycloneDX 1.6 CBOM scanner, tamper-evident hash-chained KMS, IETF hybrid envelope gateway, 3-tier PQC PKI, and the **v2.0 Bitcoin Post-Quantum Lab** (from-scratch 256-bit `secp256k1` / RFC 6979 ECDSA / BIP-340 Schnorr / SHA-256d / RIPEMD-160, all-format address public-key exposure matrix, UTXO portfolio audit & 600 s Poisson mempool RBF sniping simulator, and **BIP-360 / `P2QRH` dual-bound hybrid migration witnesses with 1-bit tamper interception**).

> [!IMPORTANT]
> **Defensive Research & Ethical Boundary**: The Shor ECDLP statevector simulator operates strictly on toy-scale prime-field curves ($3 \le m \le 5$ control register bits per scalar) via classical statevector simulation; it is mathematically incapable of attacking any real 256-bit `secp256k1` private key. The UTXO auditor evaluates synthetic presets by script type only and never connects to the Bitcoin network or broadcasts transactions. See [`SECURITY.md`](SECURITY.md).

```mermaid
flowchart LR
    subgraph Studio["01 · QuantumVista Studio v9.0.0 (:8765)"]
        UI1["React 18 + TS Quantum Studio\n(7 Workspaces · Dark/Light Themes · Code-Split)"]
        GW1["FastAPI + RBAC + Workspace CRUD + Runtime V2\n(SQLite WAL / MySQL 8.0 / Redis 7)"]
        V9["v9.0 Quantum Cryptanalysis & Bitcoin FTQC Lab\nShor ECDLP 2D IQFT · Grover PoW · 4-Arch secp256k1 Resources\n+ 3-Way Noise/ZNE · QASM3/Qiskit/Cirq/PennyLane · CSV Solvers"]
        HPC["26 Zero-Warning (/W4 /WX) C++20 AVX2/FMA/OpenMP Engines\n24Q SV · 2048Q Stabilizer · 96Q MPS · 32Q TEBD · 24Q MPO · 10Q Kraus DM\nSurface / Color / MSD / qLDPC / XZZX / Soft-IQ · LiH · CD Anneal · Shor/Grover"]
        UI1 <--> GW1 --> V9 --> HPC
    end

    subgraph Shield["02 · QShield PQC Enterprise v2.0.0 (:8788)"]
        UI2["React 18 + TS Security Console\n(7 Security Workspaces · Dark Vault / Light Audit · /ws/events)"]
        GW2["FastAPI + SQLAlchemy 2.0 + Prometheus\n(Path-Traversal Guard · NIST/RFC/BIP KAT Self-Tests)"]
        SEC["v2.0 Bitcoin Post-Quantum Lab (P2PK/P2TR/P2QRH · 600s Mempool Snipe · BIP-360 Hybrid)\n+ CBOM CycloneDX 1.6 · KMS Rotation & SHA-256 Audit Chain\n+ IETF Hybrid Envelope · 3-Tier PQC PKI + CRL · Mosca HNDL"]
        PQC["7 Zero-Dependency (/W4 /WX) C++20 AVX2+OpenMP Crypto Engines\nFIPS 202 SHA3 · AES-256-GCM · X25519 · FIPS 203 ML-KEM\nFIPS 204 ML-DSA · FIPS 205 SLH-DSA · secp256k1/BIP-340/BIP-360"]
        UI2 <--> GW2 --> SEC --> PQC
    end
```

---

## Live Dual-Flagship Product Showcase (Real Backends + 33 C++20 Native DLLs)

> Captured from live headless browser sessions (`1440×900`, Dark & Light themes) backed by the running FastAPI services and native C++20 DLLs, with zero console errors, zero unexpected HTTP errors, and zero horizontal overflow.

### 01 · QuantumVista Studio `v9.0.0` (`01-quantum-cloud-platform/`)
![QuantumVista Studio v9.0 Quantum Cryptanalysis & Bitcoin FTQC Lab](01-quantum-cloud-platform/docs/screenshots/qv_v9_dark_cryptanalysis.png)
![QuantumVista Studio Compute Overview & Noise Topologies](01-quantum-cloud-platform/docs/screenshots/qv_v8_dark_overview.png)
![QuantumVista Studio 3-Way Custom Noise & ZNE Fidelity Comparison](01-quantum-cloud-platform/docs/screenshots/qv_v8_dark_noise_zne.png)
![QuantumVista Studio Real CSV Portfolio Markowitz QAOA & Efficient Frontier](01-quantum-cloud-platform/docs/screenshots/qv_v8_dark_business_portfolio.png)

### 02 · QShield PQC Enterprise `v2.0.0` (`02-pqc-security-platform/`)
![QShield v2.0 Bitcoin Post-Quantum Lab & BIP-360 P2QRH Hybrid Migration](02-pqc-security-platform/docs/screenshots/qshield_v2_dark_bitcoin_lab.png)
![QShield Security Posture & Mosca HNDL Timeline](02-pqc-security-platform/docs/screenshots/qshield_v1_dark_overview.png)
![QShield CBOM Cryptographic Discovery & Migration Diff](02-pqc-security-platform/docs/screenshots/qshield_v1_dark_cbom_diff.png)
![QShield 3-Tier Post-Quantum PKI Trust Chain](02-pqc-security-platform/docs/screenshots/qshield_v1_dark_pki_chain.png)

---

## Repository Portfolio Overview

| Directory | Flagship Product | Core Domains & Scope | Verified Architecture & Test Telemetry | Default URL |
| :--- | :--- | :--- | :--- | :---: |
| **[01-quantum-cloud-platform/](01-quantum-cloud-platform/README.md)** | **QuantumVista Studio `v9.0.0`** | **Pure-software quantum simulation, multi-level compiler, 6-family FTQC QEC, real CSV quantum optimization, Shor ECDLP & Grover Bitcoin cryptanalysis** | **`52,833` SLOC** · **26 C++20 AVX2/FMA/OpenMP engines (`9,370` C++ SLOC)** · **`56` canonical REST/WS routes** (`57` total) · **47 compute solvers + 3 CSV business solvers + 3 cryptanalysis engines** · **`154` Pytest + `6` Node** · **`14/14` examples** | `http://127.0.0.1:8765` |
| **[02-pqc-security-platform/](02-pqc-security-platform/README.md)** | **QShield PQC Enterprise `v2.0.0`** | **Enterprise PQC security & migration (CBOM scanner, hash-chained KMS, hybrid envelope gateway, 3-tier PQC PKI, Bitcoin `secp256k1` exposure audit & BIP-360 `P2QRH` hybrid witnesses)** | **`21,348` SLOC** · **7 zero-dependency C++20 AVX2+OpenMP crypto engines (`6,040` C++ SLOC)** · **`100/100` NIST/RFC/BIP KATs** · **`33` production REST/WS routes** · **`69` Pytest** · **`5/5` examples** | `http://127.0.0.1:8788` |

---

## 20-Core Native Hardware Benchmarks & Strict Static Audit Summary

Every number below is **100% directly measured** on a 20-logical-core Intel x86-64 AVX2/FMA workstation (`MSVC 2022 /O2 /arch:AVX2 /openmp /std:c++20 /utf-8`, **`33/33` engines compiled cleanly under `/W4 /WX` with zero warnings** in `74.88 s`, `197` Python files with **`0` AST security warnings**, combined **`74,181` SLOC**). Machine-readable reports:
- [`docs/AUDIT_REPORT_33_ENGINES.json`](docs/AUDIT_REPORT_33_ENGINES.json)
- [`01-quantum-cloud-platform/benchmarks/results_20core.json`](01-quantum-cloud-platform/benchmarks/results_20core.json)

### Flagship 1 — QuantumVista Studio `v9.0.0` (`26` C++20 Engines · Simulation, QEC & Cryptanalysis)

| Domain | Measured Capabilities & 20-Core Highlights | Key Engines / Modules |
| :--- | :--- | :--- |
| **v9.0 Quantum Cryptanalysis & Bitcoin FTQC** | **Shor ECDLP on $y^2 \equiv x^3+7 \pmod{11}$ ($r=12$, $m=4$)**: exact statevector + 2D Inverse QFT recovers $d=5$ and verifies $dG=Q$ (`1.49 ms`, success prob **`0.6640`**); **12Q Grover PoW pre-image**: peak **`0.9987`** ($k^*=$`15`, `0.73 ms`); **4-arch FTQC `secp256k1` resource estimates vs 600 s mempool window** | `shor_ecdlp_grover_engine.cpp`, `shor_ecdlp_bitcoin.py`, `examples/14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py` |
| **5-Engine Simulation Fabric** | **20Q SoA Statevector** **`10.34 ms`** (12Q `73.0×` vs Python, 22Q `152.79 ms`); **128Q Stabilizer** **`1.13M shots/s`** (2,048Q×512 `78.66 ms`); **96Q MPS** **`0.246 ms`**; **10Q Kraus DM** **`13.28 ms`**; **24Q Noisy MPO** **`0.666 ms`** (6Q error `4.26e-13`) | `statevector_avx2.cpp`, `stabilizer_bitpacked.cpp`, `mps_engine.cpp`, `density_matrix_engine.cpp`, `mpo_noisy_engine.cpp` |
| **3-Way Noise/ZNE, Framework Transpiler & CSV Solvers** | **Ideal vs Custom Kraus vs 1x/3x/5x ZNE**: `~1.5 ms`, **`10.88×`** TVD suppression; **OpenQASM 3.0 / Qiskit / Cirq / PennyLane transpiler**: exact statevector fidelity **`1.0000`**; **Real CSV/JSON solvers**: Portfolio hits exact optimum, VRP saves **`15.02%`** vs greedy, Weighted MaxCut approx ratio **`1.0`** | `pure_software_v8.py`, `examples/13_pure_software_v8_noise_compare_and_csv_solvers.py` |
| **6-Family FTQC QEC & Multi-Level Compiler** | **1.10M 2D surface-code decodes in `6.041 s`** (`d=3` `28.76M/s`, `d=9` UF `2.98 μs`); **Soft-IQ LLR MAP** **`1.38M/s`** (`2.83×` peak cut); **XZZX Biased** (`7.08×` @ `p=10%`); **15-to-1 MSD & Color Code** **`245.96M/s`**; **IBM Gross qLDPC** (`12×` qubit density); **ZX-Calculus `-71.03%` gates** (`F=1.0`) + **SABRE O3 `+26.78%` fidelity** | `surface_qec_engine.cpp`, `qec_neural_mwpm_fusion.cpp`, `qldpc_bposd_engine.cpp`, `magic_state_distill_engine.cpp`, `compiler_inspector.py`, `zx_calculus.py` |
| **Quantum Chemistry, Many-Body & CD Annealing** | **8Q `LiH` Givens-UCCSD** (`0.94 ms`, **`0.0 mHa`** across full PES); **12Q Counterdiabatic Annealing** (`58.39 ms`, **`783.25×` gain** @ `T=1.0`); **16Q 2D Ising Lanczos** (**`14.5 MB` vs `32 GB`**); **32Q TEBD light-cone** (`1.75 ms`, $v_{LR}=1.414$); **18×18 Boson Permanent** (`2.24 ms`, `8.43 GOPS`); **12-Majorana Braiding** (Yang-Baxter `0.0`) | `quantum_chemistry_uccsd_engine.cpp`, `quantum_annealing_spin_glass.cpp`, `tensor_network_peps_2d.cpp`, `dmrg_and_tebd_engine.cpp`, `bose_hubbard_boson_sampling.cpp`, `topological_majorana_braiding.cpp` |

### Flagship 2 — QShield PQC Enterprise `v2.0.0` (`7` Zero-Dependency C++20 Engines · PQC & Bitcoin Migration)

| Domain | Measured Capabilities & 20-Core Highlights | Key Engines / Modules |
| :--- | :--- | :--- |
| **v2.0 Bitcoin `secp256k1` & BIP-360 `P2QRH` Hybrid Witnesses** | **From-scratch 4×64-bit `secp256k1` + SHA-256d + RIPEMD-160 + RFC 6979 ECDSA + BIP-340 Schnorr** (`52/52` official KAT vectors passed; ECDSA verify `375.3 μs`, Schnorr verify `335.9 μs`); **`P2PK/P2PKH/P2WPKH/P2TR/P2QRH` exposure audit & 600 s mempool RBF race curve**; **Schnorr + `ML-DSA-65/44` / `SLH-DSA-128s` hybrid witness** (`1,479 vB`, 100% native 1-bit tamper rejection across classical sig / PQC sig / sighash) | `bitcoin_secp256k1_pqc_engine.cpp`, `qshield/bitcoin/`, `examples/05_bitcoin_quantum_audit_and_pqc_migration.py` |
| **FIPS 202/203/204/205 + X25519 + AES-GCM Core** | **`100/100` independent official KATs & 1-bit tamper checks passed**; **ML-KEM-768 (20T)**: **`14.9M poly/s`**, `KG 96.2k/s`, `Enc 109.4k/s`, `Dec 92.8k/s`; **ML-DSA-65 (20T)**: `KG 26.9k/s`, `Sign 12.3k/s`, `Verify 50.8k/s`; **SLH-DSA-128f**: stateless hash-based Root CA (`Verify 6.59 ms`) | `keccak_and_aes_gcm.cpp`, `ml_kem_fips203.cpp`, `ml_dsa_fips204.cpp`, `slh_dsa_fips205.cpp` |
| **CBOM Discovery & CycloneDX 1.6 Export** | **AVX2/OpenMP multi-pattern scanner `579–663 MB/s`**; workspace directory scan (`7/7` path-traversal payloads blocked with `HTTP 400`), source/Nginx/TLS snippet audit & pure-Python ASN.1 DER X.509 parser, generating `before -> after` migration patches & **CycloneDX 1.6 CBOM JSON / CSV / Markdown** | `threat_and_cbom_accel.cpp`, `qshield/scanner/`, `examples/01_cbom_scanner_and_cyclonedx.py` |
| **Tamper-Evident KMS, Hybrid Gateway & 3-Tier PKI** | **IETF `X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM`** hybrid envelope (1-bit tamper on all 6 fields blocked `HTTP 400` + plaintext zeroization); **KMS versioned rotation + SHA-256 hash chain** (SQLite tamper at `seq=2` pinpointed `broken_at_seq=2`); **3-tier PKI (`SLH-DSA Root -> ML-DSA-65 Intermediate -> Leaf`) + cascading CRL**; **Mosca `X+Y>Z` HNDL compliance** | `hybrid_envelope_engine.cpp`, `qshield/kms/`, `qshield/gateway/`, `qshield/pki/`, `qshield/compliance/` |

---

## Publication-Grade Vector SVG Dashboards (`docs/figures/`)

*Deterministically generated by [`scripts/generate_benchmark_charts.py`](scripts/generate_benchmark_charts.py) directly from the 33 C++20 native DLLs and 20-core benchmark JSON:*

![Bitcoin Quantum Cryptanalysis & Post-Quantum Migration Dashboard (Shor ECDLP · Grover PoW · FTQC vs 600s · BIP-360 vBytes)](docs/figures/bitcoin_quantum_pqc_dashboard.svg)
![2D Rotated Surface Code Threshold Study (1,100,000 Native C++20 Decodes)](docs/figures/qv_surface_code_threshold.svg)
![QuantumVista Studio v9.0 26-Engine Scientific Computing Dashboard](docs/figures/qv_v9_frontier_dashboard.svg)
![QShield PQC Enterprise v2.0 7-Engine Zero-Dependency C++20 Throughput & Wire Footprint](docs/figures/qshield_v2_pqc_dashboard.svg)

---

## Documentation & Open-Source Governance Suite

- **[docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md](docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)** — **Bitcoin Quantum Cryptanalysis & Post-Quantum Migration Technical Whitepaper** (Shor ECDLP 2D Inverse-QFT ridge derivation, FTQC resource survey, 4 exposure tiers, 600 s Poisson mempool race, Grover PoW analysis, BIP-360 `P2QRH` SegWit witness weights & 4 MWU block throughput)
- **[docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md)** — Full **33-engine** 20-core benchmark, KAT & strict `/W4 /WX` audit report
- **[docs/ARCHITECTURE_AND_ADR.md](docs/ARCHITECTURE_AND_ADR.md)** — **19 Architecture Decision Records (ADRs)** across both flagships
- **[docs/API_REFERENCE.md](docs/API_REFERENCE.md)** — Complete **`89` canonical endpoints** (`90` total routes) REST & WebSocket specification (`:8765` and `:8788`)
- **[01-quantum-cloud-platform/docs/ARCHITECTURE.md](01-quantum-cloud-platform/docs/ARCHITECTURE.md)** — QuantumVista Studio `v9.0.0` system architecture whitepaper
- **[02-pqc-security-platform/docs/ARCHITECTURE.md](02-pqc-security-platform/docs/ARCHITECTURE.md)** — QShield PQC Enterprise `v2.0.0` cryptographic engineering whitepaper
- **[SECURITY.md](SECURITY.md)** · **[CONTRIBUTING.md](CONTRIBUTING.md)** · **[CHANGELOG.md](CHANGELOG.md)** · **[CITATION.cff](CITATION.cff)** · **[LICENSE](LICENSE)** — Responsible disclosure, defensive ethics policy, contribution standards, CFF 1.2.0 citation metadata & MIT License

---

## Quick Start & One-Click 17-Stage Verification

```powershell
git clone https://github.com/Johnson-Durui/QuantumVista-QShield.git
cd QuantumVista-QShield

# 0. Full 17-stage end-to-end verification (links, 33-engine CMake parity, versions, UI hygiene,
#    both back ends, Examples 14 & 05, both TypeScript/Vite front ends, and GitHub pre-flight audit)
powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1 -StopOnFailure

# Pre-flight check or launch both flagship consoles (:8765 + :8788) with a single command
python launch_flagship.py --check --doctor
python launch_flagship.py --both --open
```

```bash
# 1. QuantumVista Studio v9.0.0 (Port 8765 · 26 C++20 engines · Shor ECDLP & Grover Lab · 14 examples)
cd 01-quantum-cloud-platform
python cpp_core/build_native.py
python -m quantumvista doctor          # verifies 26/26 C++20 symbols, 5-engine fabric & web_dist
python examples/14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py
python -m quantumvista serve --port 8765

# 2. QShield PQC Enterprise v2.0.0 (Port 8788 · 7 zero-dep C++20 crypto engines · Bitcoin PQC Lab · 5 examples)
cd 02-pqc-security-platform
python cpp_core/build_native.py
python -m qshield doctor               # verifies 7/7 C++20 engines, NIST/RFC/BIP KATs & KMS hash chain
python examples/05_bitcoin_quantum_audit_and_pqc_migration.py
python -m qshield serve --port 8788

# 3. Unified Dual-Flagship Docker Compose Stack (Redis 7 + QuantumVista v9.0.0 :8765 + QShield v2.0.0 :8788)
docker compose up --build
```
