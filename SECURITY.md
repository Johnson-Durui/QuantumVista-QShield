# Security Policy & Defensive Research Ethics / 安全策略与防御性研究伦理声明

> **English** | [中文说明见下方](#中文版安全策略)

This repository hosts two pure-software flagships — **QuantumVista Studio `v9.0.0`** (26 C++20 quantum simulation / QEC / cryptanalysis engines) and **QShield PQC Enterprise `v2.0.0`** (7 zero-dependency C++20 post-quantum cryptography engines) — **33 C++20 AVX2/OpenMP engines in total**. Because both products touch cryptography, we hold ourselves to a strict responsible-disclosure and research-ethics standard.

---

## 1. Supported Versions

| Product | Version | Security fixes |
| :--- | :---: | :---: |
| QuantumVista Studio (`01-quantum-cloud-platform/`) | `9.0.x` | Yes |
| QuantumVista Studio | `< 9.0` | No (please upgrade) |
| QShield PQC Enterprise (`02-pqc-security-platform/`) | `2.0.x` | Yes |
| QShield PQC Enterprise | `< 2.0` | No (please upgrade) |

## 2. Reporting a Vulnerability (Responsible Disclosure)

**Please do NOT open a public GitHub issue for security vulnerabilities.**

1. Use GitHub's **private vulnerability reporting** ([`Security` tab → `Report a vulnerability`](https://github.com/Johnson-Durui/QuantumVista-QShield/security/advisories/new)) on `https://github.com/Johnson-Durui/QuantumVista-QShield`.
2. Include: affected product & version, component (e.g. `cpp_core/ml_dsa_fips204.cpp`, `qshield/bitcoin/`, `/api/v1/bitcoin/hybrid-migrate`), a minimal reproduction, impact assessment, and any suggested fix.
3. Timeline we commit to:

| Stage | Target |
| :--- | :--- |
| Acknowledgement | within **3 business days** |
| Triage & severity (CVSS v3.1) | within **7 days** |
| Fix for Critical / High | within **30 days** |
| Coordinated public disclosure | after fix release, or **90 days** max, whichever comes first |

We credit reporters in [`CHANGELOG.md`](CHANGELOG.md) unless anonymity is requested. We will not pursue legal action against good-faith research that follows this policy.

### In scope

- Memory-safety bugs in any of the 33 C++20 engines (`01-quantum-cloud-platform/cpp_core/*.cpp`, `02-pqc-security-platform/cpp_core/*.cpp`): out-of-bounds read/write, use-after-free, integer overflow on attacker-controlled sizes.
- Cryptographic correctness flaws: KAT mismatches, ML-KEM FO implicit-rejection bypass, ML-DSA / SLH-DSA / BIP-340 / ECDSA forgery or 1-bit-tamper acceptance, non-constant-time secret comparisons, missing secret zeroization, RFC 6979 nonce bias.
- Hybrid BIP-360 / `P2QRH` witness binding failures (classical signature, PQC signature, or sighash accepted after tampering).
- API flaws: path traversal in CBOM workspace scanning, authentication/RBAC bypass, KMS audit-chain forgery, injection, SSRF, unbounded resource consumption (DoS) on public endpoints.

### Out of scope

- The intentionally *toy-sized* Shor ECDLP simulator succeeding against toy curves (that is its documented purpose — see §3).
- Findings that require a pre-compromised host, or third-party dependency CVEs without a demonstrated exploit path in this code.

## 3. Defensive Cryptographic & Quantum Research Ethics Statement

The **Shor ECDLP statevector simulator**, **Grover PoW pre-image simulator**, **FTQC Bitcoin resource estimator** (QuantumVista `v9.0`) and the **Bitcoin UTXO quantum-exposure auditor / mempool-sniping model** (QShield `v2.0`) are published **exclusively as defensive, educational and migration-planning tools**:

1. **No offensive capability.** The Shor ECDLP engine performs *exact classical simulation* of a quantum circuit with `2m` control qubits (`3 ≤ m ≤ 5`) over **toy prime-field curves** (e.g. $y^2 \equiv x^3 + 7 \pmod{11}$). Classical simulation cost is exponential in qubit count; it **cannot** recover any real 256-bit `secp256k1` private key, and no code path accepts or attacks real-world Bitcoin keys, addresses, or transactions.
2. **Resource estimates are literature-anchored models**, not attack tooling. They quantify *when* fault-tolerant quantum computers could threaten ECDLP so that wallet operators, exchanges and protocol designers can plan migration (BIP-360 / `P2QRH`, hybrid `secp256k1 + ML-DSA-65 / SLH-DSA-128s`).
3. **The UTXO auditor only classifies script types** (`P2PK`, `P2PKH`, `P2WPKH`, `P2TR`, `P2QRH`) by public-key exposure; it ships with *synthetic* preset UTXOs and never queries live blockchain data or signs real transactions.
4. **Key material in demos is ephemeral or deterministic test data.** Never paste production private keys into any endpoint, example or test.
5. Users must comply with all applicable laws. Any use of this software to access assets you do not own is **expressly prohibited** and outside the license's intended purpose.

See the full treatise: [`docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md).

## 4. Cryptographic Implementation Notice

The QShield C++20 engines (FIPS 202/203/204/205, SP 800-38D AES-256-GCM, RFC 7748 X25519, secp256k1 / RFC 6979 / BIP-340) are **from-scratch, zero-dependency research implementations** validated by official KATs and 1-bit tamper tests. They have **not** undergone FIPS 140-3 CMVP validation or an independent third-party side-channel audit. For production custody of real funds or regulated data, use a validated module and treat this code as a reference / migration-planning platform.

---

## 中文版安全策略

### 漏洞报告（负责任披露）

- **请勿在公开 Issue 中披露安全漏洞**，请使用仓库 `Security → Report a vulnerability` 私密报告通道。
- 我们承诺：**3 个工作日内确认**、**7 天内完成定级（CVSS v3.1）**、**严重/高危 30 天内修复**、最长 **90 天** 协调公开披露。
- 范围包括：33 个 C++20 引擎内存安全问题、KAT 不一致、签名伪造或 1-bit 篡改被接受、非恒定时间比较、BIP-360 / `P2QRH` 混合见证绑定失效、CBOM 路径穿越、RBAC 绕过、KMS 审计链伪造及公开端点 DoS。

### 防御性密码学与量子研究伦理声明

- **Shor ECDLP 量子态矢仿真、Grover PoW 前像振幅放大、FTQC 比特币资源估算**（QuantumVista `v9.0`）与 **比特币 UTXO 量子暴露审计 / 内存池抢跑模型**（QShield `v2.0`）**仅用于防御性迁移规划与教学研究**。
- Shor 引擎仅在 **玩具级素域椭圆曲线**（如 $y^2 \equiv x^3+7 \pmod{11}$，`2m ≤ 10` 控制比特）上做精确经典仿真，**不可能**恢复任何真实 256-bit `secp256k1` 私钥，也不存在任何攻击真实比特币密钥、地址或交易的代码路径。
- 资源估算基于公开同行评审文献，用于量化“何时需要迁移”，帮助钱包、交易所与协议设计者推进 BIP-360 / `P2QRH` 与 `secp256k1 + ML-DSA-65 / SLH-DSA-128s` 混合签名迁移。
- UTXO 审计器只按脚本类型分类公钥暴露面，内置数据为 **合成样例**，不访问链上实时数据、不签署真实交易。
- 严禁将本软件用于访问不属于您的资产；请勿向任何端点、示例或测试提交生产私钥。

### 密码实现声明

QShield 的 C++20 密码引擎为 **零依赖自研参考实现**，已通过官方 KAT 与 1-bit 篡改测试，但 **尚未** 通过 FIPS 140-3 CMVP 认证或第三方侧信道审计。真实资金托管或受监管数据请使用经认证的密码模块。
