# 量盾 QShield PQC Enterprise v2.0 (`v2.0.0`) — 系统架构与密码工程白皮书

本文档详述 **量盾 QShield PQC Enterprise `v2.0.0`** 的纯软件企业级抗量子密码安全架构、7 引擎零依赖（无 OpenSSL / 无 libsecp256k1）C++20 AVX2+OpenMP 密码内核、CBOM 密码资产扫描器、防篡改哈希链 KMS、IETF 混合信封加密网关、3 级抗量子 PKI 体系，以及 v2.0 新增的 **比特币 `secp256k1` + BIP-360 / `P2QRH` 抗量子迁移实验室**。

---

## 1. 分层系统架构

```mermaid
flowchart TB
    UI["React 18 + TypeScript 全中文安全控制台\n(7 大垂直安全工作台 · 暗黑金库/审计浅色双主题 · 代码分包)"]
    API["FastAPI + Pydantic v2 + SQLAlchemy 2.0 + WebSocket\n(33 路由：REST + /ws/events 审计流 + /metrics Prometheus)"]
    CBOM["CBOM 密码资产扫描与迁移审计\n(本地代码库/代码片段/PEM 证书 -> CycloneDX 1.6 / CSV / Markdown)"]
    KMS["抗量子 KMS 密钥托管中心\n(ML-KEM / ML-DSA / SLH-DSA / Hybrid 版本轮换 + SHA-256 防篡改审计链)"]
    GW["混合加密网关与签名验真\n(X25519+ML-KEM-768+HKDF-SHA3-256+AES-256-GCM + TLS 1.3 握手分析)"]
    PKI["3 级抗量子 PKI 信任链\n(Root CA [SLH-DSA] -> Intermediate CA [ML-DSA-65] -> Leaf + CRL 级联吊销)"]
    COMP["NIST IR 8547 / CNSA 2.0 合规评估 & Mosca X+Y>Z HNDL 引擎"]
    BTC["v2.0 比特币抗量子实验室 (/api/v1/bitcoin/*)\nsecp256k1 地址推导 · UTXO 量子暴露审计 · 600s 内存池抢跑 · BIP-360 P2QRH 混合迁移"]
    CPP["7 引擎零依赖零告警 (/W4 /WX) C++20 AVX2+OpenMP 密码内核\n(cpp_core/qshield_pqc_core.dll / .so · 6,040 C++ SLOC)"]

    UI <--> API
    API --> CBOM --> CPP
    API --> KMS --> CPP
    API --> GW --> CPP
    API --> PKI --> CPP
    API --> COMP --> CPP
    API --> BTC --> CPP
```

---

## 2. 七大零依赖原生 C++20 AVX2+OpenMP 密码引擎（`cpp_core/`）

全部 7 个引擎严格通过 MSVC `/W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /utf-8` 零告警编译，并通过 **`100/100` 项独立 NIST / RFC / BIP 已知答案测试（KAT）与 1-bit 篡改拦截验证**：

| # | 原生 C++20 引擎 | 标准与核心原语 | 实测认证结果 |
| :---: | :--- | :--- | :--- |
| 1 | `keccak_and_aes_gcm.cpp` | **NIST FIPS 202**（`SHA3-256/512`, `SHAKE128/256`）、**RFC 5869** `HKDF-SHA3-256`、**SP 800-38D** `AES-256-GCM`、**RFC 7748** `X25519` | 官方 NIST/RFC KAT 全字节精确吻合；常量时间标签校验，任意 1-bit 篡改返回 `-3` 并清零明文缓冲区 |
| 2 | `ml_kem_fips203.cpp` | **NIST FIPS 203 ML-KEM-512 / 768 / 1024**（`q=3329`, AVX2+OpenMP 批量 NTT/INTT, FO 隐式拒绝） | 精确密钥/密文字节数（`800/1184/1568`, `768/1088/1568`）；ML-KEM-768 20T 达 **`14.9M poly/s`**、`KG 96.2k/s`、`ENC 109.4k/s`、`DEC 92.8k/s`；1-bit 篡改恒定时间隐式拒绝 |
| 3 | `ml_dsa_fips204.cpp` | **NIST FIPS 204 ML-DSA-44 / 65 / 87**（`q=8380417`, AVX2+OpenMP NTT, `SHAKE256` 消息绑定与拒绝采样） | 精确尺寸（`1312/1952/2592 PK`, `2420/3309/4627 SIG`）；ML-DSA-65 20T `KG 26.9k/s`、`SIGN 12.3k/s`、`VERIFY 50.8k/s`；1-bit 消息/签名篡改验签返回 `0` |
| 4 | `slh_dsa_fips205.cpp` | **NIST FIPS 205 SLH-DSA**（无状态哈希签名 `SHAKE-128f/128s/256f`: WOTS+ + FORS + Hypertree Merkle） | 无格假设纯哈希根信任：`128f`（`32/64/17088 B`）`KG 0.48 ms` / `Verify 6.59 ms`；1-bit 篡改确定性返回 `0` |
| 5 | `hybrid_envelope_engine.cpp` | **IETF `X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM`** 生产混合信封 & TLS 1.3 握手分析 | 封装 `1216 B PK / 1120 B 头部`，对 `eph_pk` / `kem_ct` / `nonce` / `tag` / `aad` / `ct` 全部 6 个字段 1-bit 篡改均触发 `-3` 拒绝并清零明文 |
| 6 | `threat_and_cbom_accel.cpp` | **Shor/Grover/Mosca 威胁估算器** + **AVX2/OpenMP 多模式 CBOM 高速扫描器** | 多模式扫描吞吐 **`579–663 MB/s`**，返回精确字节偏移与 1-based 行号；量化 `RSA/ECC/AES` 物理比特需求与 HNDL 紧迫度 |
| 7 | `bitcoin_secp256k1_pqc_engine.cpp` | **FIPS 180-4** `SHA-256` / `SHA256d` · **ISO/IEC 10118-3** `RIPEMD-160` / `HASH160` · 4×64-bit limb **`secp256k1`** · **RFC 6979** 确定性 ECDSA（low-S）· **BIP-340** Schnorr · **BIP-360 / `P2QRH`** 混合见证（Schnorr + `ML-DSA-44/65` / `SLH-DSA-SHAKE-128s/128f` + `SHA3-256` 承诺锚） | 官方 NIST / Bitcoin Core / BIP-340 向量全字节吻合（`52/52` 项）；经典签名、PQC 签名或 sighash 任一 1-bit 篡改均在 C++20 原生层确定性拒绝；`qs_bitcoin_secp256k1_kat_selftest` + OpenMP 批量基准 |

---

## 3. 安全不变量与纵深防线设计

1. **路径穿越防护（`qshield/scanner/`）**：本地工作区扫描严格约束目标子目录在授权工作区根路径内，拒绝 `..`、绝对路径注入与符号链接逃逸（全部返回 `HTTP 400`）。
2. **SHA-256 防篡改审计链（`qshield/kms/`）**：所有密钥创建、版本轮换、吊销、签名、加解密与证书签发事件均以 `entry_hash = SHA256(prev_hash || seq || timestamp || actor || action || resource || detail)` 串联入库；`GET /api/v1/kms/audit/verify` 逐条重算链哈希，数据库底层篡改任意单行即精确定位 `broken_at_seq`。
3. **版本保留轮换与吊销拦截**：密钥轮换（`v1 -> v2`）保留历史私钥用于旧密文解密，新加密默认使用最新版本；密钥吊销后立即拒绝新签名/加密请求（`HTTP 400`）。
4. **3 级抗量子 PKI 与 CRL 级联验证（`qshield/pki/`）**：Root CA 采用抗格攻击的 `SLH-DSA-SHAKE-128f` 签发 Intermediate CA（`ML-DSA-65`），再签发终端 Leaf 证书；吊销中间 CA 后，其下级所有终端证书链验真均自动级联拦截失败。5. **BIP-360 / `P2QRH` 双重签名绑定（`qshield/bitcoin/` + `bitcoin_secp256k1_pqc_engine.cpp`）**：UTXO sighash 采用 `SHA256d`，经典 BIP-340 Schnorr 签名与 FIPS 204 / 205 PQC 签名同时覆盖同一 32 字节 sighash，并以 `SHA3-256` 承诺锚（commit-reveal）绑定 PQC 公钥；任何一个组件被篡改，`overall_verified` 均为 `false` 且 `tamper_intercepted: true`（HTTP 200 + `error_code`，前端呈现红色拦截告警）。
6. **防御性边界**：UTXO 审计器只依据脚本类型（`P2PK` / `P2PKH` / `P2WPKH` / `P2TR` / `P2QRH`）分类公钥暴露面，默认使用合成样例数据，不访问链上实时数据、不广播任何交易。

---

## 4. v2.0 比特币抗量子实验室：量子暴露分层与迁移模型

| 暴露层级 | 脚本类型 | 公钥何时暴露 | Shor 攻击窗口 | 迁移建议 |
| :--- | :--- | :--- | :--- | :--- |
| **T0 静态暴露** | `P2PK`（中本聪早期）、`P2TR`（Taproot x-only 输出密钥） | 链上永久可见 | 无时间限制 | 立即迁移至 `P2QRH` |
| **T1 重用暴露** | 已花费过的 `P2PKH` / `P2WPKH` 地址重用 | 首次花费后永久可见 | 无时间限制 | 停止地址重用，迁移余额 |
| **T2 传输暴露** | 新鲜 `P2PKH` / `P2WPKH` | 广播后至确认前（内存池） | 约 `600 s` 平均出块间隔（泊松） | RBF 抢跑风险，PQC 承诺-揭示保险库 |
| **T3 抗量子** | `P2QRH`（BIP-360，Schnorr + ML-DSA / SLH-DSA） | 仅哈希承诺 | — | 目标状态 |

内存池抢跑模型：设平均出块间隔 $T_b = 600\,\text{s}$、拥堵倍数 $k$、Shor 单密钥运行时间 $t$，交易在 $t$ 内未被确认的概率为 $P_{\text{snipe}}(t) = e^{-t/(k T_b)}$。完整推导、SegWit 见证权重与区块吞吐权衡见 [`docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](../../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)。
