# 纯软件双旗舰工程能力指南与技术演示路径（v9.0 / v2.0 实测版）

> **两套完全独立的纯软件商业级开源工程**：
> - **旗舰 ① — QuantumVista Studio `v9.0.0`（量子仿真、编译、优化与量子密码分析工作台）**：详见 [`RESUME_TRACK1_CLOUD_FULLSTACK.md`](RESUME_TRACK1_CLOUD_FULLSTACK.md)（**26 引擎 C++20** · **Shor ECDLP / Grover PoW / FTQC 比特币资源估算** · **47 纯计算求解器 + 3 真实业务 CSV 求解器** · **154 Pytest + 6 Node 测试** · **14/14 示例**）。
> - **旗舰 ② — 量盾 QShield PQC Enterprise `v2.0.0`（企业级抗量子密码安全与迁移平台）**：详见 [`../../02-pqc-security-platform/docs/ARCHITECTURE.md`](../../02-pqc-security-platform/docs/ARCHITECTURE.md)（**7 引擎零依赖 C++20 密码内核** · **FIPS 202/203/204/205 + X25519 + AES-256-GCM + secp256k1 / BIP-340 / BIP-360** · **CBOM CycloneDX 1.6 扫描 + KMS 哈希链审计 + 3 级 PQC PKI + 比特币抗量子实验室** · **69 Pytest** · **5/5 示例**）。
> - **2026 国内量子行业岗位调研**：参见 [`../../docs/BOSS_ZHIPIN_QUANTUM_JOBS_2026.md`](../../docs/BOSS_ZHIPIN_QUANTUM_JOBS_2026.md)。

---

## 技术演示 3 分钟动线

1. **命令行一键自检（30 秒）**：
   - 运行 `python -m quantumvista doctor` 与 `python -m qshield doctor`，现场验证 **`33/33` 零告警（`/W4 /WX`）C++20 AVX2+FMA+OpenMP 引擎全绿**、QShield `7/7` 引擎与 NIST/RFC/BIP KAT 自检通过、KMS 哈希链完整与双 React 18/TS 中文前端就绪。
2. **核心纯软件生产能力演示（90 秒）**：
   - **QuantumVista Studio (`:8765`)**：现场调节 $T_1/T_2$/门误差演示 **理想 vs 自定义 Kraus 噪声 vs 酉折叠 ZNE 三路保真度对比（`~10.9×` TVD 压制）**，演示 OpenQASM 一键转译 **Qiskit / Cirq / PennyLane**（等价保真度 `1.0`），并上传真实业务 CSV 求解 **投资组合有效前沿 / 物流 VRP / 加权图 MaxCut**，以及 **2D 表面码 MWPM 匹配链与 4 码族解码锦标赛**。
   - **量盾 QShield PQC (`:8788`)**：现场执行 **本地代码库真实 CBOM 扫描并导出 CycloneDX 1.6 JSON**，展示 **Mosca `X+Y>Z` HNDL 风险时间线**，演示 **KMS 密钥轮换与 SHA-256 哈希链防篡改验真**、**X25519+ML-KEM-768+AES-256-GCM 混合信封加解密 + 1 字节密文篡改实时拦截（HTTP 400）**，以及 **3 级 PQC PKI 证书签发与 CRL 吊销级联拦截**、**比特币 UTXO 量子暴露审计与 BIP-360 / `P2QRH` 混合迁移 1-bit 篡改拦截**。
   - **v9.0 量子密码分析**：在 QuantumVista「量子破译与比特币 FTQC」工作区演示玩具曲线 $y^2 \equiv x^3+7 \pmod{11}$ 上的 **Shor ECDLP 2D 逆 QFT 干涉热力图与私钥恢复校验**、Grover PoW 振荡曲线，以及 4 架构 FTQC 资源 vs 比特币 `600 s` 内存池窗口。
3. **压测与工程审计背书（60 秒）**：
   - 展示 [`../../docs/BENCHMARK_REPORT.md`](../../docs/BENCHMARK_REPORT.md) 与 [`../../docs/AUDIT_REPORT_33_ENGINES.json`](../../docs/AUDIT_REPORT_33_ENGINES.json)：**`33/33` C++20 `/W4 /WX` 零告警**、**`0` Python AST 安全漏洞**（`197` `.py` 文件）、**`229` 项自动化测试全绿**（`0` 失败）、**`19/19` 可运行示例全通** 与 **17 阶段一键验证 `scripts/verify_all.ps1` 全绿**。
