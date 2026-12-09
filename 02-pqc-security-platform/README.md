# 量盾 QShield PQC Enterprise v2.0 (`v2.0.0`) — 企业级抗量子密码安全与比特币后量子迁移平台

[![版本](https://img.shields.io/badge/Release-v2.0.0-10b981)](#)
[![技术栈](https://img.shields.io/badge/Stack-C%2B%2B20%20%2B%20Python%203.11%20%2B%20React%2018-blue)](#)
[![C++20 密码内核](https://img.shields.io/badge/C%2B%2B20-7%20Zero--Dep%20AVX2%2FOpenMP%20Engines%20(0%20%2FW4%20Warnings)-059669)](#)
[![密码学认证](https://img.shields.io/badge/KAT%20%26%20Tamper-100%2F100%20NIST%2FRFC%2FBIP%20Verified-10b981)](#)
[![自动化测试](https://img.shields.io/badge/Tests-69%20Pytest%20Passing-22c55e)](#)
[![运行示例](https://img.shields.io/badge/Examples-5%2F5%20Verified-6366f1)](#)
[![开源协议: MIT](https://img.shields.io/badge/License-MIT-amber)](LICENSE)

**量盾 QShield PQC Enterprise `v2.0.0`** 是一款 **100% 纯软件、零外部密码库依赖（无需 OpenSSL / libsecp256k1）、开箱即用的企业级抗量子密码（Post-Quantum Cryptography, PQC）安全与迁移平台**，面向金融、政务、云计算、数字资产与关键基础设施对抗“先窃取、后解密（Harvest Now, Decrypt Later, HNDL）”以及 Shor 算法对椭圆曲线签名的量子威胁。

平台由 **`7` 个零告警（`/W4 /WX`）原生 C++20 AVX2+OpenMP 密码引擎**（`qshield_pqc_core.dll/.so`，`6,040` C++ SLOC，完整自研实现 **NIST FIPS 202 Keccak/SHA-3**、**SP 800-38D AES-256-GCM**、**RFC 7748 X25519**、**NIST FIPS 203 ML-KEM-512/768/1024**、**NIST FIPS 204 ML-DSA-44/65/87**、**NIST FIPS 205 SLH-DSA-SHAKE-128f/128s/256f**、**IETF 混合加密信封**、**AVX2/OpenMP 多模式 CBOM 扫描加速**，以及 v2.0 新增的 **FIPS 180-4 SHA-256 / RIPEMD-160 / 256-bit `secp256k1` / RFC 6979 ECDSA / BIP-340 Schnorr / BIP-360 `P2QRH` 混合见证**）、**FastAPI / SQLAlchemy 2.0 / WebSocket 安全控制面**（`33` 生产路由）以及 **7 大垂直安全工作台 React 18 / TypeScript 全中文安全控制台**（暗黑金库主题 + 审计浅色主题，Vite 代码分包构建）构成。

> [!IMPORTANT]
> 比特币实验室仅用于防御性迁移规划：UTXO 审计器使用合成样例并按脚本类型分类公钥暴露面，不连接比特币网络、不广播交易。请勿提交生产私钥。详见 [`../SECURITY.md`](../SECURITY.md)。

---

## 企业级抗量子安全控制台实景（`7` 大安全工作台 · 深浅双主题）

> 以下全部界面均由生产级 FastAPI 安全控制面、SQLite WAL 持久化数据库与 7 引擎零依赖 C++20 密码内核实时驱动，在真实无头浏览器实采（`1440×900`，零控制台报错、零水平溢出）。

### 1. 比特币抗量子实验室（v2.0 新增 · 深色 / 浅色）
**原生 C++20 `secp256k1` 全格式地址推导与公钥暴露面透视**（`P2PK` 中本聪早期裸公钥 / `P2PKH` Base58Check / `P2WPKH` SegWit v0 / `P2TR` Taproot 链上裸露 x-only 公钥 / `P2QRH` SHA3-256 + PQC 抗量子金库）、**UTXO 资产组合量子风险审计与 10 分钟内存池 RBF 抢跑泊松仿真**，以及 **BIP-360 / `P2QRH` 双重抗量子混合迁移签名**（BIP-340 Schnorr + `ML-DSA-65` / `ML-DSA-44` / `SLH-DSA-128s`）—— 一键 **无篡改验真 / 1-bit 经典签名篡改 / 1-bit PQC 见证篡改 / 1-bit Sighash 篡改** 红绿拦截遥测，与 SegWit `vBytes` / 4 MWU 区块容量权衡图。

![量盾 QShield v2.0 比特币抗量子实验室（深色主题）](docs/screenshots/qshield_v2_dark_bitcoin_lab.png)
![量盾 QShield v2.0 比特币抗量子实验室（浅色主题）](docs/screenshots/qshield_v2_light_bitcoin_lab.png)

### 2. 安全态势总览与 Mosca `X+Y>Z` HNDL 合规评估
实时量化组织 PQC 迁移就绪分、加密资产风险分布、**Mosca 不等式（数据保密期 $X$ + 迁移周期 $Y$ > 量子破译时间 $Z$）交互时间线**、NIST IR 8547 / CNSA 2.0 / 商密 PQC 达标进度与 WebSocket `/ws/events` 实时安全审计流。

![量盾 QShield 安全态势总览与 Mosca 时间线（深色主题）](docs/screenshots/qshield_v1_dark_overview.png)
![量盾 QShield 安全态势总览（浅色主题）](docs/screenshots/qshield_v1_light_overview.png)

### 3. CBOM 密码资产扫描、代码迁移补丁与真实工作区审计
支持 **本地授权代码库实扫**（内置路径穿越与符号链接逃逸防护 `HTTP 400`）、**源码 / Nginx / TLS 配置代码片段审计** 与 **PEM X.509 证书 DER 解析**，自动生成 `file:line` 精确定位、`before -> after` 迁移代码 Diff 补丁，一键导出 **CycloneDX 1.6 CBOM JSON**、**RFC-4180 CSV** 与 **Markdown 迁移审计报告**。

![量盾 QShield CBOM 密码资产审计与迁移补丁 Diff](docs/screenshots/qshield_v1_dark_cbom_diff.png)
![量盾 QShield 真实本地工作区多文件 CBOM 扫描](docs/screenshots/qshield_v1_dark_workspace_scan.png)

### 4. 抗量子 KMS 密钥托管中心与 SHA-256 防篡改审计链
托管由 C++20 原生内核生成的 `ML-KEM`、`ML-DSA`、`SLH-DSA` 与 `HYBRID-X25519-ML-KEM-768` 密钥，支持安全版本轮换、吊销阻断以及逐行串联的 **SHA-256 防篡改哈希审计链**（数据库篡改任意单行即可被全链验真精确定位 `broken_at_seq`）。

![量盾 QShield 抗量子 KMS 与 SHA-256 哈希链全链验真](docs/screenshots/qshield_v1_dark_kms_audit.png)

### 5. IETF 混合加密网关、1 字节篡改实测拦截与 TLS 1.3 握手分析
实时执行 C++20 **`X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM`** 混合信封加解密，内置一键 **1 字节密文/标签/AAD 篡改测试**（恒定时间校验立即触发 `HTTP 400 GCM_AUTH_TAG_MISMATCH` 并清零明文缓冲区），配合 `ML-DSA` / `SLH-DSA` 数字签名验真与 TLS 1.3 混合握手字节/微秒耗时分析。

![量盾 QShield 混合信封加密与字节开销分解](docs/screenshots/qshield_v1_dark_gateway_envelope.png)
![量盾 QShield 1 字节密文篡改实时拦截验证](docs/screenshots/qshield_v1_dark_gateway_tamper.png)
![量盾 QShield TLS 1.3 混合握手实测分析](docs/screenshots/qshield_v1_dark_gateway_tls13.png)

### 6. 3 级抗量子 PKI 信任链、CRL 级联吊销与 C++20 压测台
可视化 3 级信任链（`Root CA [FIPS 205 SLH-DSA]` -> `Intermediate CA [FIPS 204 ML-DSA-65]` -> `Leaf [ML-DSA-65]`），支持实时签发终端 PEM 证书与 CRL 吊销级联拦截；内核诊断台展示 C++20 引擎、NIST/RFC/BIP KAT 自检、实时 AVX2+OpenMP 吞吐基准与 Shor/Grover 破译成本矩阵。

![量盾 QShield 3 级抗量子 PKI 信任链（深色主题）](docs/screenshots/qshield_v1_dark_pki_chain.png)
![量盾 QShield 3 级抗量子 PKI 信任链（浅色主题）](docs/screenshots/qshield_v1_light_pki_chain.png)
![量盾 QShield PKI CRL 吊销级联拦截实测](docs/screenshots/qshield_v1_dark_pki_crl.png)
![量盾 QShield C++20 KAT 诊断与 AVX2 压测](docs/screenshots/qshield_v1_dark_cpp20_bench.png)

---

## 7 引擎零依赖 C++20 密码内核实测基准与 KAT 认证

全部 7 个 C++20 引擎严格通过 MSVC `/W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /utf-8` 零告警编译（`47` 个 Python 文件 **`0` 项 AST 安全告警**，总有效代码 **`21,348` SLOC**），并通过 **`100/100` 项独立 NIST / RFC / BIP 已知答案测试（KAT）与 1-bit 篡改拒绝认证**：

| # | 原生 C++20 引擎 | 密码标准与算法 | 20 核本地实测性能与认证结果 |
| :---: | :--- | :--- | :--- |
| 1 | `keccak_and_aes_gcm.cpp` | **FIPS 202** `SHA3-256/512`, `SHAKE128/256` · **RFC 5869** `HKDF-SHA3-256` · **SP 800-38D** `AES-256-GCM` · **RFC 7748** `X25519` | 官方 NIST/RFC 向量全字节吻合；常量时间 TAG 校验，1-bit 篡改返回 `-3` 并清零明文；X25519 拒绝全零低阶点（`-5`） |
| 2 | `ml_kem_fips203.cpp` | **NIST FIPS 203 ML-KEM-512 / 768 / 1024**（`q=3329`, AVX2+OpenMP NTT, FO 隐式拒绝） | **ML-KEM-768 20T**: **`14.9M poly/s`**、`KG 96.2k/s`、`Enc 109.4k/s`、`Dec 92.8k/s`（`1184/2400/1088 B`）；1-bit 篡改 FO 隐式拒绝 |
| 3 | `ml_dsa_fips204.cpp` | **NIST FIPS 204 ML-DSA-44 / 65 / 87**（`q=8380417`, AVX2+OpenMP NTT, `SHAKE256` 绑定） | **ML-DSA-65 20T**: `KG 26.9k/s`、`Sign 12.3k/s`、`Verify 50.8k/s`（`1952/4032/3309 B`）；1-bit 消息/签名篡改返回 `0` |
| 4 | `slh_dsa_fips205.cpp` | **NIST FIPS 205 SLH-DSA**（`SHAKE-128f / 128s / 256f`: WOTS+ + FORS + Hypertree） | 无格假设纯哈希根 CA 签名：`128f`（`32/64/17088 B`）`KG 0.48 ms`、`Verify 6.59 ms`；1-bit 篡改确定性返回 `0` |
| 5 | `hybrid_envelope_engine.cpp` | **IETF `X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM`** 混合信封 & TLS 1.3 握手 | `1216 B PK / 1120 B 头部`，对全部 6 个信封字段 1-bit 篡改 100% 拒绝（`-3` / `HTTP 400`）并清零缓冲区 |
| 6 | `threat_and_cbom_accel.cpp` | **Shor / Grover / Mosca 威胁引擎** + **AVX2/OpenMP 多模式 CBOM 扫描器** | 多模式缓冲扫描吞吐 **`579–663 MB/s`**，输出精确字节偏移与 1-based 行号 |
| **7** | **`bitcoin_secp256k1_pqc_engine.cpp`** | **FIPS 180-4** `SHA-256`/`SHA256d` · **RIPEMD-160** / `HASH160` · 4×64-bit **`secp256k1`** · **RFC 6979** ECDSA（low-S）· **BIP-340** Schnorr · **BIP-360 `P2QRH`** 混合见证（Schnorr + `ML-DSA-44/65` / `SLH-DSA-SHAKE-128s/128f` + `SHA3-256` 承诺锚） | **`52/52` 项官方向量 KAT 全通过**；ECDSA 签名 `133.5 μs` / 验签 `375.3 μs`，Schnorr 验签 `335.9 μs`；混合见证 `1,479 vB`；经典签名 / PQC 签名 / sighash 任一 1-bit 篡改原生拒绝 |

---

## 快速启动、CLI 与部署

```bash
# 1. 编译全部 7 个零依赖 C++20 AVX2+OpenMP 密码引擎
python cpp_core/build_native.py

# 2. 安装依赖并运行健康自检（核验 7/7 C++20 引擎、NIST/RFC/BIP KAT 与审计链）
pip install -e ".[enterprise,dev]"
python -m qshield doctor

# 3. 运行全量自动化测试（KAT、1-bit 篡改、secp256k1 / BIP-340 / Bech32m、CBOM 路径穿越、KMS 哈希链、PKI 吊销）
python -m pytest -q

# 4. 命令行 CBOM 扫描 / 吞吐压测 / 全链路演练 / 比特币抗量子迁移示例
python -m qshield scan . --out cbom_report.json
python -m qshield bench --iterations 20
python -m qshield demo
python examples/05_bitcoin_quantum_audit_and_pqc_migration.py

# 5. 启动量盾 QShield PQC Enterprise v2.0 (:8788)
python -m qshield serve --port 8788
# Windows 一键启动：双击 start_qshield.bat；或在仓库根目录运行 python launch_flagship.py --qshield
# Docker 独立部署：docker compose up --build
```

### 可运行企业安全示例脚本（`examples/` — `5/5` 端到端实测通过）
`01_cbom_scanner_and_cyclonedx.py` · `02_kms_hybrid_envelope_and_tamper.py` · `03_pqc_pki_cert_chain_and_mldsa.py` · `04_compliance_mosca_and_cpp20_bench.py` · **`05_bitcoin_quantum_audit_and_pqc_migration.py`**

### 工程文档索引
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 系统分层架构、7 引擎零依赖 C++20 密码内核、安全不变量与比特币量子暴露分层
- [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md) — 完整 `33` 路由 REST / WebSocket / OpenAPI v2.0 接口规范
- [`../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md) — 比特币量子密码分析与后量子迁移技术白皮书
