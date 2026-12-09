# 纯软件双旗舰开源量子计算、比特币量子密码分析与抗量子安全工程体系

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/文档语言-简体中文-0ea5e9?style=for-the-badge" alt="简体中文"></a>
  <a href="README_EN.md"><img src="https://img.shields.io/badge/Language-English-10b981?style=for-the-badge" alt="English"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge" alt="MIT License"></a>
  <a href="docs/BENCHMARK_REPORT.md"><img src="https://img.shields.io/badge/C%2B%2B20%20AVX2%2FOpenMP-33%2F33%20Engines%20(%2FW4%20%2FWX%200%20Warnings)-22c55e?style=for-the-badge" alt="33 C++20 Engines"></a>
  <a href="https://github.com/Johnson-Durui/QuantumVista-QShield/actions/workflows/ci.yml"><img src="https://github.com/Johnson-Durui/QuantumVista-QShield/actions/workflows/ci.yml/badge.svg" alt="Flagship CI"></a>
  <a href="docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md"><img src="https://img.shields.io/badge/Whitepaper-Shor%20ECDLP%20%26%20BIP--360%20P2QRH-6366f1?style=for-the-badge" alt="Technical Whitepaper"></a>
</p>

> **[简体中文](README.md)** | **[English Flagship Documentation](README_EN.md)** · **[技术白皮书 (Bitcoin Shor ECDLP & BIP-360 PQC)](docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)** · **[33 引擎基准报告](docs/BENCHMARK_REPORT.md)** · **[系统架构与 19 项 ADR](docs/ARCHITECTURE_AND_ADR.md)** · **[API 接口规范](docs/API_REFERENCE.md)** · **[安全与研究伦理声明](SECURITY.md)**

---

**两套完全独立、零硬件依赖、开箱即用的商业级开源纯软件旗舰平台**：合计交付 **`33` 个零告警（`/W4 /WX`）原生 C++20 AVX2+FMA+OpenMP 高性能引擎**（`26` 量子仿真/QEC/密码分析引擎 + `7` 零外部依赖抗量子密码引擎）、**`74,181` 行有效代码**（`197` 个 Python 文件 **`0` 项 AST 安全告警**）、**`89` 个规范 FastAPI / WebSocket / Prometheus 端点**（`56` + `33`；含 `/api/health` 共 `90` 路由）、**`229` 项全绿自动化测试**（`154` + `6` + `69`，`0` 失败）、**`19/19` 端到端可运行示例**，以及两套 **Vite 代码分包 React 18 / TypeScript 深浅双主题专业控制台**：

1. **[`01-quantum-cloud-platform/`](01-quantum-cloud-platform/README.md) — QuantumVista Studio `v9.0.0`**（`:8765`，`26` C++20 引擎）：5 引擎异构仿真织物、6 架构容错量子纠错（FTQC & QEC）、多层级 SABRE/ZX 编译器、三路噪声与 ZNE 对比、真实业务 CSV/JSON 优化求解器，以及 **v9.0 量子破译与比特币 FTQC 实验室**（有限域椭圆曲线 **Shor ECDLP 精确量子态矢 + 二维逆 QFT 私钥恢复**、**Grover PoW 哈希前像振幅放大**、**4 架构 256-bit `secp256k1` 容错资源 vs 比特币 600s 内存池窗口估算**）。
2. **[`02-pqc-security-platform/`](02-pqc-security-platform/README.md) — 量盾 QShield PQC Enterprise `v2.0.0`**（`:8788`，`7` 零依赖 C++20 密码引擎）：零 OpenSSL 自研 FIPS 202/203/204/205 + AES-256-GCM + X25519、CycloneDX 1.6 CBOM 密码资产扫描、防篡改哈希链 KMS、IETF 混合加密信封、3 级 PQC PKI，以及 **v2.0 比特币抗量子实验室**（从零实现 256-bit `secp256k1` / RFC 6979 ECDSA / BIP-340 Schnorr / SHA-256d / RIPEMD-160、全格式地址公钥暴露透视、UTXO 组合风险与 10 分钟内存池抢跑泊松仿真、**BIP-360 / `P2QRH` 双重抗量子混合迁移签名与 1-bit 篡改拦截**）。

> [!IMPORTANT]
> **防御性研究与伦理边界**：Shor ECDLP 态矢引擎仅在玩具级素域椭圆曲线（$3 \le m \le 5$ 控制寄存器比特）上执行精确经典仿真，在数学上不可能攻击任何真实 256-bit `secp256k1` 密钥；UTXO 审计器仅使用合成样例分类脚本暴露面，不连接比特币网络或广播交易。详见 [`SECURITY.md`](SECURITY.md)。

```mermaid
flowchart LR
    subgraph Studio["01 · QuantumVista Studio v9.0.0 (:8765)"]
        UI1["React 18 + TS 量子工作台\n(7 大垂直工作区 · 深浅双主题 · 代码分包)"]
        GW1["FastAPI + RBAC + 工作区 CRUD + Runtime V2\n(SQLite WAL / MySQL 8.0 / Redis 7)"]
        V9["v9.0 量子破译与比特币 FTQC 实验室\nShor ECDLP 2D 逆 QFT · Grover PoW · 4 架构 secp256k1 资源\n+ 三路噪声/ZNE · 多框架互转 · CSV 业务求解器 + 47 求解器"]
        HPC["26 引擎零告警 (/W4 /WX) C++20 AVX2/FMA/OpenMP 核心\n24Q 态矢 · 2048Q 稳定子 · 96Q MPS · 32Q TEBD · 24Q MPO · 10Q Kraus DM\nSurface / Color / MSD / qLDPC / XZZX / Soft-IQ · LiH · CD 退火 · Shor/Grover"]
        UI1 <--> GW1 --> V9 --> HPC
    end

    subgraph Shield["02 · 量盾 QShield PQC Enterprise v2.0.0 (:8788)"]
        UI2["React 18 + TS 安全控制台\n(7 大安全工作台 · 暗黑金库/审计浅色 · /ws/events)"]
        GW2["FastAPI + SQLAlchemy 2.0 + Prometheus\n(路径穿越防护 · NIST/RFC/BIP KAT 自检)"]
        SEC["v2.0 比特币抗量子实验室 (P2PK/P2TR/P2QRH · 600s 内存池抢跑 · BIP-360 混合见证)\n+ CBOM CycloneDX 1.6 · KMS 版本轮换 & SHA-256 审计链\n+ IETF 混合信封网关 · 3 级 PQC PKI + CRL · Mosca 合规"]
        PQC["7 引擎零依赖 (/W4 /WX) C++20 AVX2+OpenMP 密码内核\nFIPS 202 SHA3 · AES-256-GCM · X25519 · FIPS 203 ML-KEM\nFIPS 204 ML-DSA · FIPS 205 SLH-DSA · secp256k1/BIP-340/BIP-360"]
        UI2 <--> GW2 --> SEC --> PQC
    end
```

---

## 双纯软件旗舰产品实景展示（真实后端 + 33 引擎 C++20 DLL 实采）

> 全部截图均在无头浏览器（`1440×900`，深浅双主题）对真实运行的 FastAPI + C++20 DLL 服务实测截取，零控制台报错、零意外 HTTP 异常、零水平溢出。

### 01 · QuantumVista Studio `v9.0.0`（`01-quantum-cloud-platform/`）
![QuantumVista Studio v9.0 量子破译与比特币 FTQC 实验室](01-quantum-cloud-platform/docs/screenshots/qv_v9_dark_cryptanalysis.png)
![QuantumVista Studio 算力总览与噪声模型](01-quantum-cloud-platform/docs/screenshots/qv_v8_dark_overview.png)
![QuantumVista Studio 三路自定义噪声与 ZNE 对比](01-quantum-cloud-platform/docs/screenshots/qv_v8_dark_noise_zne.png)
![QuantumVista Studio 真实业务 CSV 投资组合 QAOA 与有效前沿](01-quantum-cloud-platform/docs/screenshots/qv_v8_dark_business_portfolio.png)

### 02 · 量盾 QShield PQC Enterprise `v2.0.0`（`02-pqc-security-platform/`）
![量盾 QShield v2.0 比特币抗量子实验室与 BIP-360 P2QRH 混合迁移](02-pqc-security-platform/docs/screenshots/qshield_v2_dark_bitcoin_lab.png)
![量盾 QShield 安全态势总览与 Mosca HNDL 时间线](02-pqc-security-platform/docs/screenshots/qshield_v1_dark_overview.png)
![量盾 QShield CBOM 密码资产审计与迁移补丁 Diff](02-pqc-security-platform/docs/screenshots/qshield_v1_dark_cbom_diff.png)
![量盾 QShield 3 级抗量子 PKI 信任链](02-pqc-security-platform/docs/screenshots/qshield_v1_dark_pki_chain.png)

---

## 双独立纯软件旗舰仓库总览

| 仓库目录 | 旗舰产品 | 核心场景与产品定位 | 架构规模与实测认证指标 | 默认端口 |
| :--- | :--- | :--- | :--- | :---: |
| **[01-quantum-cloud-platform/](01-quantum-cloud-platform/README.md)** | **QuantumVista Studio `v9.0.0`** | **纯软件量子仿真 / 多层级编译器 / 6 架构 FTQC 纠错 / 真实业务 CSV 量子优化 / Shor ECDLP & Grover 比特币密码分析** | **`52,833` SLOC** · **26 个 C++20 AVX2/FMA/OpenMP 引擎（`9,370` C++ SLOC）** · **`56` 规范 REST/WS 路由**（总 `57`）· **47 纯计算求解器 + 3 CSV 业务求解器 + 3 量子密码分析引擎** · **`154` Pytest + `6` Node** · **`14/14` 示例** | `http://127.0.0.1:8765` |
| **[02-pqc-security-platform/](02-pqc-security-platform/README.md)** | **量盾 QShield PQC Enterprise `v2.0.0`** | **企业级抗量子密码安全迁移（CBOM 扫描 / 防篡改 KMS / 混合加密网关 / 3 级 PQC PKI / 比特币 `secp256k1` 风险审计与 BIP-360 `P2QRH` 混合迁移）** | **`21,348` SLOC** · **7 个零依赖 C++20 AVX2+OpenMP 密码引擎（`6,040` C++ SLOC）** · **`100/100` NIST/RFC/BIP KAT 认证** · **`33` 生产 REST/WS 路由** · **`69` 项 Pytest** · **`5/5` 示例** | `http://127.0.0.1:8788` |

---

## 20 核本地硬件实测与严格静态审计摘要

以下数据全部在 20 逻辑核 Intel x86-64 AVX2/FMA 工作站 **100% 直接实测**（`MSVC 2022 /O2 /arch:AVX2 /openmp /std:c++20 /utf-8`，**`33/33` 引擎严格通过 `/W4 /WX` 零告警编译**耗时 `74.88 s`，`197` 个 Python 文件 **`0` 项 AST 安全告警**，双仓总代码 **`74,181` SLOC**）。原始机器可读审计报告归档于：
- [`docs/AUDIT_REPORT_33_ENGINES.json`](docs/AUDIT_REPORT_33_ENGINES.json)
- [`01-quantum-cloud-platform/benchmarks/results_20core.json`](01-quantum-cloud-platform/benchmarks/results_20core.json)

### 旗舰 ① — QuantumVista Studio `v9.0.0`（`26` C++20 引擎 · 纯软件量子计算与密码分析）

| 领域模块 | 实测核心能力与 20 核关键指标 | 核心引擎 / 模块 |
| :--- | :--- | :--- |
| **v9.0 量子密码分析与比特币 FTQC** | **$y^2 \equiv x^3+7 \pmod{11}$（$r=12$，$m=4$）Shor ECDLP**：精确态矢 + 2D 逆 QFT 恢复 $d=5$ 并确定性校验 $dG=Q$（`1.49 ms`，成功概率 **`0.6640`**）；**12Q Grover PoW 前像**：峰值 **`0.9987`**（$k^*=$`15`，`0.73 ms`）；**4 架构 FTQC `secp256k1` 资源 vs `600 s` 内存池窗口** | `shor_ecdlp_grover_engine.cpp`, `shor_ecdlp_bitcoin.py`, `examples/14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py` |
| **5 引擎异构仿真织物** | **20Q 态矢** **`10.34 ms`**（12Q `73.0×` vs Python，22Q `152.79 ms`）；**128Q 稳定子** **`1.13M shots/s`**（2,048Q×512 `78.66 ms`）；**96Q MPS** **`0.246 ms`**；**10Q Kraus DM** **`13.28 ms`**；**24Q 含噪 MPO** **`0.666 ms`**（6Q 误差 `4.26e-13`） | `statevector_avx2.cpp`, `stabilizer_bitpacked.cpp`, `mps_engine.cpp`, `density_matrix_engine.cpp`, `mpo_noisy_engine.cpp` |
| **三路噪声/ZNE、多框架转译与 CSV 业务求解器** | **理想 vs 自定义 Kraus vs 1x/3x/5x ZNE**：`~1.5 ms` 完成，TVD 压制 **`10.88×`**；**OpenQASM 3.0 / Qiskit / Cirq / PennyLane 源码转译**：态矢等价保真度 **`1.0000`**；**真实业务 CSV/JSON 求解器**：投资组合命中精确最优、物流 VRP 较贪心节省 **`15.02%`**、加权图 MaxCut 近似比 **`1.0`** | `pure_software_v8.py`, `examples/13_pure_software_v8_noise_compare_and_csv_solvers.py` |
| **6 架构 FTQC 容错纠错与多层级编译器** | **110 万次 2D 表面码解码 `6.041 s`**（`d=3` `28.76M/s`，`d=9` UF `2.98 μs`）；**Soft-IQ LLR MAP** **`1.38M/s`**（峰值 `2.83×`）；**XZZX 偏置码**（`p=10%` `7.08×`）；**15-to-1 MSD & 彩色码** **`245.96M/s`**；**IBM Gross qLDPC**（`12×` 密度）；**ZX-Calculus `-71.03%` 总门**（`F=1.0`）+ **SABRE O3 `+26.78%` 峰值保真度** | `surface_qec_engine.cpp`, `qec_neural_mwpm_fusion.cpp`, `qldpc_bposd_engine.cpp`, `magic_state_distill_engine.cpp`, `compiler_inspector.py`, `zx_calculus.py` |
| **量子化学、多体物理与反绝热优化** | **8Q `LiH` Givens-UCCSD**（`0.94 ms`，全曲线 **`0.0 mHa`**）；**12Q 反绝热退火**（`58.39 ms`，`T=1.0` **`783.25×` 提升**）；**16Q 2D 伊辛 Lanczos**（**`14.5 MB` 替代 `32 GB`**）；**32Q TEBD 光锥**（`1.75 ms`，$v_{LR}=1.414$）；**18×18 玻色积和式**（`2.24 ms`，`8.43 GOPS`）；**12-Majorana 编织**（Yang-Baxter `0.0`） | `quantum_chemistry_uccsd_engine.cpp`, `quantum_annealing_spin_glass.cpp`, `tensor_network_peps_2d.cpp`, `dmrg_and_tebd_engine.cpp`, `bose_hubbard_boson_sampling.cpp`, `topological_majorana_braiding.cpp` |

### 旗舰 ② — 量盾 QShield PQC Enterprise `v2.0.0`（`7` 零依赖 C++20 密码引擎 · 抗量子安全与比特币迁移）

| 领域模块 | 实测核心能力与 20 核关键指标 | 核心引擎 / 模块 |
| :--- | :--- | :--- |
| **v2.0 比特币 `secp256k1` 与 BIP-360 `P2QRH` 混合迁移** | **零依赖 4×64-bit `secp256k1` + SHA-256d + RIPEMD-160 + RFC 6979 ECDSA + BIP-340 Schnorr**（`52/52` 项官方向量 KAT 全通过；ECDSA 验签 `375.3 μs`、Schnorr 验签 `335.9 μs`）；**`P2PK/P2PKH/P2WPKH/P2TR/P2QRH` 暴露审计与 600s 内存池抢跑曲线**；**Schnorr + `ML-DSA-65/44` / `SLH-DSA-128s` 双重见证**（`1,479 vB`，3 类 1-bit 篡改全部原生拦截） | `bitcoin_secp256k1_pqc_engine.cpp`, `qshield/bitcoin/`, `examples/05_bitcoin_quantum_audit_and_pqc_migration.py` |
| **FIPS 202/203/204/205 + X25519 + AES-GCM 原生内核** | **`100/100` 独立官方 KAT 与 1-bit 篡改验证通过**；**ML-KEM-768（20T）**：**`14.9M poly/s`**、`KG 96.2k/s`、`Enc 109.4k/s`、`Dec 92.8k/s`；**ML-DSA-65（20T）**：`KG 26.9k/s`、`Sign 12.3k/s`、`Verify 50.8k/s`；**SLH-DSA-128f**：无状态哈希根 CA（`Verify 6.59 ms`） | `keccak_and_aes_gcm.cpp`, `ml_kem_fips203.cpp`, `ml_dsa_fips204.cpp`, `slh_dsa_fips205.cpp` |
| **CBOM 密码资产扫描与 CycloneDX 1.6 导出** | **AVX2/OpenMP 多模式扫描 `579–663 MB/s`**；实扫本地工作区（`7/7` 路径穿越拦截 `HTTP 400`）、源码/Nginx/TLS 片段与 ASN.1 DER 证书解析，生成 `before -> after` 迁移补丁并导出 **CycloneDX 1.6 CBOM JSON / CSV / Markdown** | `threat_and_cbom_accel.cpp`, `qshield/scanner/`, `examples/01_cbom_scanner_and_cyclonedx.py` |
| **防篡改 KMS、混合加密网关与 3 级 PQC PKI** | **IETF `X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM`** 混合信封（6 字段任意 1-bit 篡改全部拦截 `HTTP 400` 并清零明文）；**KMS 版本保留轮换 + SHA-256 哈希链审计**（篡改 `seq=2` 精确检出 `broken_at_seq=2`）；**3 级 PKI（`SLH-DSA Root -> ML-DSA-65 Intermediate -> Leaf`）+ CRL 级联拦截**；**Mosca `X+Y>Z` HNDL 评估** | `hybrid_envelope_engine.cpp`, `qshield/kms/`, `qshield/gateway/`, `qshield/pki/`, `qshield/compliance/` |

---

## 20 核实测矢量科学图表（`docs/figures/`）

*由 [`scripts/generate_benchmark_charts.py`](scripts/generate_benchmark_charts.py) 基于本地 33 引擎 C++20 DLL 与 20 核实测 JSON 确定性生成：*

![比特币量子密码分析与后量子迁移看板（Shor ECDLP · Grover PoW · FTQC vs 600s · BIP-360 vBytes）](docs/figures/bitcoin_quantum_pqc_dashboard.svg)
![2D 旋转表面码阈值研究（110 万次 C++20 解码）](docs/figures/qv_surface_code_threshold.svg)
![QuantumVista Studio v9.0 26 引擎科学计算综合看板](docs/figures/qv_v9_frontier_dashboard.svg)
![量盾 QShield PQC v2.0 7 引擎零依赖 C++20 吞吐与字节尺寸看板](docs/figures/qshield_v2_pqc_dashboard.svg)

---

## 工程文档与开源治理总览

- **[docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md](docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)** — **比特币量子密码分析与后量子迁移技术白皮书**（Shor ECDLP 2D 逆 QFT 推导、FTQC 资源对比、4 级暴露分类、600s 内存池抢跑泊松模型、Grover PoW 分析、BIP-360 `P2QRH` SegWit 权重与区块吞吐）
- **[docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md)** — 完整 **33 引擎** 20 核基准、密码学 KAT 与严格 `/W4 /WX` 审计报告
- **[docs/ARCHITECTURE_AND_ADR.md](docs/ARCHITECTURE_AND_ADR.md)** — **19 项纯软件双旗舰架构决策记录（ADR）**
- **[docs/API_REFERENCE.md](docs/API_REFERENCE.md)** — 完整 **`89` 规范端点**（总 `90` 路由）REST & WebSocket 接口规范（`:8765` 与 `:8788`）
- **[01-quantum-cloud-platform/docs/ARCHITECTURE.md](01-quantum-cloud-platform/docs/ARCHITECTURE.md)** — QuantumVista Studio `v9.0.0` 纯软件系统架构白皮书
- **[02-pqc-security-platform/docs/ARCHITECTURE.md](02-pqc-security-platform/docs/ARCHITECTURE.md)** — 量盾 QShield PQC Enterprise `v2.0.0` 密码安全架构白皮书
- **[SECURITY.md](SECURITY.md)** · **[CONTRIBUTING.md](CONTRIBUTING.md)** · **[CHANGELOG.md](CHANGELOG.md)** · **[CITATION.cff](CITATION.cff)** · **[LICENSE](LICENSE)** — 开源安全披露策略、伦理声明、贡献规范、学术引用元数据与 MIT 许可证
- **[docs/BOSS_ZHIPIN_QUANTUM_JOBS_2026.md](docs/BOSS_ZHIPIN_QUANTUM_JOBS_2026.md)** — 2026 国内量子计算行业技术方向与岗位调研分析

---

## 快速启动与一键 17 阶段全栈验收

```powershell
git clone https://github.com/Johnson-Durui/QuantumVista-QShield.git
cd QuantumVista-QShield

# 0. 一键全栈端到端验收（17 阶段：链接/33 引擎 CMake/版本/UI 洁净度 + 双仓后端/示例 14 & 05 + 双仓前端编译 + GitHub 开源预检）
powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1 -StopOnFailure

# 一键预检或同时启动两套旗舰控制台（:8765 + :8788）
python launch_flagship.py --check --doctor
python launch_flagship.py --both --open
```

```bash
# 1. QuantumVista Studio v9.0.0（端口 8765 · 26 C++20 引擎 · Shor ECDLP & Grover 实验室 · 14 示例）
cd 01-quantum-cloud-platform
python cpp_core/build_native.py
python -m quantumvista doctor          # 核验 26/26 C++20 符号、5 引擎仿真织物与 web_dist
python examples/14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py
python -m quantumvista serve --port 8765

# 2. 量盾 QShield PQC Enterprise v2.0.0（端口 8788 · 7 零依赖 C++20 密码引擎 · 比特币抗量子实验室 · 5 示例）
cd 02-pqc-security-platform
python cpp_core/build_native.py
python -m qshield doctor               # 核验 7/7 C++20 引擎、NIST/RFC/BIP KAT 与审计链
python examples/05_bitcoin_quantum_audit_and_pqc_migration.py
python -m qshield serve --port 8788

# 3. 双纯软件旗舰联合 Docker Compose 编排（Redis 7 + QuantumVista v9.0.0 :8765 + QShield v2.0.0 :8788）
docker compose up --build
```
