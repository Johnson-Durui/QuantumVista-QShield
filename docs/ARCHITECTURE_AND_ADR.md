# 纯软件双旗舰系统架构与架构决策记录（19 项 Staff 级 ADR）

本文档记录驱动 **QuantumVista Studio `v9.0.0`**（`26` C++20 量子仿真、编译与量子密码分析引擎）与 **量盾 QShield PQC Enterprise `v2.0.0`**（`7` 零依赖 C++20 抗量子密码引擎）—— 合计 **`33` 个 C++20 AVX2/OpenMP 引擎** —— 的 **19 项核心系统架构决策（ADR）**。两套平台完全面向纯软件工程部署，零硬件依赖包袱，所有设计均锚定于实测计算与密码学硬约束。

---

## 第一部分 — QuantumVista Studio `v9.0.0` 核心架构决策（ADR-001 ~ ADR-010）

### ADR-001：SoA AVX2+FMA 态矢内存布局 vs AoS `std::complex`
- **背景**：标准 `std::vector<std::complex<double>>` 交错存放实虚部（AoS），迫使 AVX2 256-bit SIMD 循环引入大量 shuffle/permute 重排指令。
- **决策**：在 `statevector_avx2.cpp` 采用分离连续的 `re[2^n]` 与 `im[2^n]` 数组（Structure-of-Arrays，经 `ctypes` 零拷贝对接 NumPy）。
- **结果**：目标比特 $t \ge 2$ 时 4 个连续振幅直接满载 YMM 寄存器 FMA 流水线，**20Q 仅 `10.34 ms`**、**22Q（64 MB）`152.79 ms`**，最大误差 `3.33e-16`。

### ADR-002：64-Bit 位压缩辛表 + 硬件 `POPCNT` 稳定子引擎
- **背景**：字节矩阵 Clifford 辛表（`uint8_t[2n][2n]`）浪费 7/8 缓存行且内存带宽开销大。
- **决策**：在 `stabilizer_bitpacked.cpp` 将 X/Z 行按 `uint64_t` 打包，以位逻辑与硬件 `std::popcount` 计算 Aaronson-Gottesman CHP 相位更新。
- **结果**：内存压缩 `8×`，实现 **`128Q` `1.13M shots/s`** 与 **`2,048Q × 512 shots` `78.66 ms`**（GHZ 关联 `1.0000`）。

### ADR-003：2D/3D 旋转表面码确定性每样本 OpenMP 播种、2-Opt MWPM 与半边 Union-Find
- **背景**：百万次 QEC 阈值仿真需在多线程动态调度下保持比特级可复现，同时兼顾高噪声突发缺陷匹配精度。
- **决策**：以 `SplitMix64(seed ^ (0x9e3779b97f4a7c15ULL * (tr + 1)))` 每样本独立播种；对 $k \le 16$ 用精确 Bitmask-DP MWPM、$k > 16$ 用贪心 + 6 轮 2-Opt 局部精修，并配精确半边 Union-Find 与 Stim `.dem` 导出。
- **结果**：**110 万次 2D 解码仅 `6.041 s`**（`d=3` `28.76M shots/s`，`d=9` UF `2.98 μs`），$\Lambda_{p=0.04} \in [1.71, 1.89]$ 单调递增。

### ADR-004：高码率 FTQC 多家族体系（IBM Gross qLDPC、15-to-1 MSD、Color Code、XZZX 与 Soft-IQ LLR）
- **背景**：平面表面码物理比特开销大（$2d^2-1$），且硬判决读出浪费色散模拟置信信息。
- **决策**：原生 C++20 实现 IBM Nature 2024 `[[144,12,12]]` Gross qLDPC（BP+OSD-1，`12×` 密度）、Bravyi-Kitaev `[[15,1,3]]` 15-to-1 MSD（`245.96M trials/s`，`277.1×` 立方抑制）、`[[19,1,5]]` 彩色码、XZZX 偏置码（$\eta=100\times$ 超越 CSS 阈值）及 32 态精确 Viterbi MAP 模拟 Soft-IQ LLR 解码（`1.38M shots/s`，峰值 `2.83×`）。
- **结果**：`4.06 ms` 完成四码族同场延迟、精度与比特开销对比。

### ADR-005：无矩阵 OpenMP Lanczos（14Q/16Q）、24Q 含噪 MPO 与 32Q TEBD 破除指数内存墙
- **背景**：16Q 稠密哈密顿量需 `32 GB`、24Q 稠密密度矩阵需 `4 PB`，超出单机内存极限。
- **决策**：采用现场按位翻转 $s \oplus 2^q$ 的无矩阵 Lanczos（`tensor_network_peps_2d.cpp`，**`14.5 MB` 替代 `32 GB`**）、泡利基 1D MPO（`mpo_noisy_engine.cpp`，`0.666 ms`）与 32Q 二阶 TEBD（`1.75 ms`，$v_{LR}=1.414$）。
- **结果**：普通工作站毫秒级求解 16Q 2D 量子相变与 24Q/96Q 含噪/张量动力学。

### ADR-006：多层级编译栈（ZX-Calculus + Litinski + 7-Pass SABRE O3）与多框架源码互转
- **背景**：单一拓扑路由难以削减逻辑级冗余与非 Clifford T 门；科研与工程团队常需在 OpenQASM 3.0 / Qiskit / Cirq / PennyLane 间无缝迁移。
- **决策**：分层集成 ZX-Calculus 图形化重写（`-71.03%` 总门，全酉校验 `F=1.0`）、Litinski 晶格手术（`2.0×`）、交互式 7-Pass SABRE 管线观测器，并在 v8.0 提供 `POST /api/v1/compiler/convert` 输出可执行多框架代码并做态矢精确等价校验（`equivalence_fidelity=1.0`）。
- **结果**：实现逻辑、容错、拓扑与多生态代码转换全链路闭环。

### ADR-007：#P-Hard Gray-Code Glynn 积和式、非阿贝尔 Majorana 编织与 8Q LiH / 12Q 反绝热退火
- **背景**：前沿量子算法涵盖光量子、拓扑量子、对称性守恒化学与反绝热优化等多元范式。
- **决策**：实现 $O(n 2^{n-1})$ 格雷码增量 Glynn 积和式（`18×18` `2.24 ms`，`8.43 GOPS`）、64 维 Fock Majorana 编织（Yang-Baxter `0.0`）、粒子守恒 8Q `LiH` Givens-UCCSD（全曲线 `0.0 mHa`）及 12Q 1+2 体变分反绝热规范势（`783.25×` 提升）。
- **结果**：全面覆盖主流非门级与对称性保护算法研究场景。

### ADR-008：纯软件解耦与实时三路噪声/ZNE 对比（`pure_software_v8.py`）
- **背景**：缺乏真实硬件时强行捆绑硬件控制界面会稀释核心软件价值。
- **决策**：v8.0 彻底剥离外部硬件控制依赖，将硬件误差收敛为可交互调参的纯软件仿真模型（`POST /api/v1/simulator/compare-noise`），在同一线路上实时对比理想态矢、自定义 Kraus 含噪密度矩阵（$T_1/T_2$/门误差/读出）与 `1x/3x/5x` 酉折叠 ZNE。
- **结果**：单次对比 `<2 ms`，直观量化 TVD 与 `10.88×` 噪声压制效果。

### ADR-009：真实业务 CSV/JSON 数据求解器（Portfolio / VRP / MaxCut）
- **背景**：仅支持硬编码演示案例难以体现工程可用性。
- **决策**：构建 `POST /api/v1/solvers/business/{portfolio,routing,maxcut}`，支持用户上传/粘贴真实业务 CSV 或 JSON（带严格表头、有限值与规模边界防护），求解 QUBO/QAOA/CVaR-QAOA 并同场对比精确解/贪心基线，支持一键导出结果。
- **结果**：实现端到端可交互、可导出的真实业务数据量子优化闭环。

### ADR-010：Windows 无套接字进程内 ASGI 验证 + SQLAlchemy 2.0 双引擎持久化
- **背景**：受限容器与 Windows 沙箱可能受 loopback `socketpair()` 限制，同时生产环境需无缝切换 SQLite WAL 与 MySQL 8.0。
- **决策**：全套 Pytest 采用零套接字进程内 ASGI 客户端，持久层统一抽象于 SQLAlchemy 2.0 ORM。
- **结果**：全部 `90` 路由与 `229` 项自动化测试在任意离线/CI 环境下确定性通过。

---

## 第二部分 — 量盾 QShield PQC Enterprise `v2.0.0` 核心架构决策（ADR-011 ~ ADR-016）

### ADR-011：零外部依赖 C++20 密码内核（FIPS 202/203/204/205 + X25519 + AES-256-GCM）
- **背景**：依赖系统 OpenSSL 版本会导致不同操作系统/容器下 ML-KEM/ML-DSA/SLH-DSA 符号缺失与部署碎片化。
- **决策**：在 `02-pqc-security-platform/cpp_core/` 从零编写 7 个严格零告警（`/W4 /WX`）C++20 引擎，完整覆盖 Keccak/SHA3/SHAKE/HKDF、SP 800-38D AES-256-GCM、RFC 7748 X25519、FIPS 203 ML-KEM、FIPS 204 ML-DSA、FIPS 205 SLH-DSA，以及 v2.0 新增的 SHA-256 / RIPEMD-160 / `secp256k1` / RFC 6979 / BIP-340 / BIP-360，并构建 `100/100` 项独立官方 KAT 与 1-bit 篡改验证。
- **结果**：单文件 `qshield_pqc_core.dll/.so` 零依赖开箱运行，ML-KEM-768 达 `14.9M poly/s`（`109.4k enc/s`）。

### ADR-012：IETF 混合加密信封（`X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM`）与恒定时间防篡改
- **背景**：向 PQC 过渡期间需同时满足既有密码合规性（ECDH）与抗量子机密性（ML-KEM），且严防密文选择攻击与时序侧信道。
- **决策**：组合 X25519 与 ML-KEM-768 共享密钥经 `HKDF-SHA3-256` 派生 256-bit 会话密钥，使用 AES-256-GCM 认证加密；解封失败采用常量时间标签比对与 FO 隐式拒绝，并显式清零明文输出缓冲区。
- **结果**：对 `eph_pk`/`kem_ct`/`nonce`/`tag`/`aad`/`ct` 任一字节 1-bit 篡改均 100% 拦截（`-3` / `HTTP 400`），古典与后量子任一安全即整体安全。

### ADR-013：AVX2+OpenMP 多模式 CBOM 扫描、路径穿越防护与 CycloneDX 1.6 标准导出
- **背景**：企业抗量子迁移的第一步是摸清存量代码库、TLS 配置与 X.509 证书中的脆弱算法资产。
- **决策**：以 C++20 多模式扫描引擎（`579–663 MB/s`）结合纯 Python ASN.1 DER 证书解析器，严格限制本地目录扫描在授权工作区边界内（拦截 `7/7` 路径穿越与符号链接逃逸），输出精确 `file:line`、`before -> after` 补丁与国际标准 **CycloneDX 1.6 CBOM JSON** / CSV / Markdown。
- **结果**：无需人工翻查代码即可一键生成审计级 CBOM 资产清单与迁移补丁。

### ADR-014：KMS 版本保留轮换与 SHA-256 防篡改哈希审计链
- **背景**：密钥轮换不可破坏历史密文可读性，而纯普通数据库日志一旦被内部篡改难以察觉。
- **决策**：`qshield/kms/` 在轮换密钥时保留历史版本私钥供旧信封解密、吊销后阻断新操作，并将每次管理与密码事件串联为 SHA-256 哈希链（`entry_hash = SHA256(prev_hash || ...)`），提供独立全链验真接口。
- **结果**：数据库任意单条审计记录被直接篡改时，`GET /api/v1/kms/audit/verify` 可精确定位 `broken_at_seq`。

### ADR-015：抗格攻击分层 3 级 PQC PKI（`SLH-DSA Root -> ML-DSA-65 Intermediate -> Leaf`）与 CRL 级联吊销
- **背景**：根 CA 证书生命周期长达 15–20 年，需防范格密码潜在数学突破；终端与中间证书则要求高性能小尺寸签名。
- **决策**：Root CA 采用仅依赖哈希安全假设的 **FIPS 205 SLH-DSA-SHAKE-128f**，Intermediate CA 与终端 Leaf 采用高性能 **FIPS 204 ML-DSA-65**；链验真同步检查全路径 CRL 状态。
- **结果**：兼顾根信任长期抗性与线上握手吞吐，吊销中间 CA 自动级联阻断全部下级终端证书。

### ADR-016：双纯软件独立仓库边界与共享 CI 质量门禁
- **背景**：量子计算研发平台与企业信息安全 PQC 平台分属不同产品线与受众群体。
- **决策**：将 `01-quantum-cloud-platform/`（QuantumVista Studio `v9.0.0`）与 `02-pqc-security-platform/`（量盾 QShield PQC `v2.0.0`）解耦为两个完全独立、各自拥有 Git 历史、`.venv`、Dockerfile 与 GitHub Actions CI 的纯软件仓库，同时由根目录 17 阶段 `scripts/verify_all.ps1` 与 33 引擎 `scripts/audit_portfolio_strict.py` 统一把关。
- **结果**：两套产品既可完全独立开源分发，也可通过根 `docker-compose.yml` 一键联合启动。

---

## 第三部分 — v9.0 / v2.0 比特币量子密码分析与开源治理架构决策（ADR-017 ~ ADR-019）

### ADR-017：玩具曲线精确态矢 Shor ECDLP + 文献锚定 FTQC 模型（`shor_ecdlp_grover_engine.cpp`）
- **背景**：比特币迁移讨论常混淆“玩具演示”“资源估算”与“真实攻击能力”，需要一个既在数学上严格、又在能力上受限的可视化引擎。
- **决策**：第 26 个 C++20 引擎仅接收公钥 $Q=(q_x,q_y)$（不接收私钥参数），以精确仿射群律（无穷远点、倍点、逆元）在 $3 \le m \le 5$ 的玩具素域曲线（如 $y^2 \equiv x^3 + 7 \pmod{11}$，$r=12$）上制备 $\sum_{x_1,x_2}|x_1,x_2\rangle|x_2 G - x_1 Q\rangle$，执行 OpenMP 并行 2D 逆 QFT，峰值经 $k_i = \lfloor r j_i / 2^m \rceil$ 取整后求解脊线 $j_1 + d \cdot j_2 \equiv 0 \pmod r$（$k_1 + d\,k_2 \equiv 0 \pmod r$），并确定性校验 $d_{\text{rec}}G = Q$；Grover PoW 以精确 $2^n$ 态矢（$n \le 16$）复现 $\sin^2((2k+1)\theta)$；256-bit `secp256k1` 规模只做 Roetteler 2017 / Webber 2022 / Litinski 2023 / IBM Gross qLDPC 文献锚定的 4 架构参数化模型。
- **结果**：数学可验证（私钥由干涉峰恢复而非回显输入）、能力受限（经典仿真成本随比特数指数增长，不可能攻击真实密钥），三类数字在白皮书中以 [Lit] / [Calc] / [Model] 明确标注。

### ADR-018：零依赖 `secp256k1` + BIP-360 / `P2QRH` 混合见证双重绑定（`bitcoin_secp256k1_pqc_engine.cpp`）
- **背景**：引入 libsecp256k1 / OpenSSL 会破坏 QShield “零外部密码库”不变量；而混合签名若只做“两个签名并列”，攻击者可替换其中之一（剥离攻击）。
- **决策**：以 4×64-bit limb 从零实现 `secp256k1` 域 / 标量运算与 Jacobian 点运算、FIPS 180-4 SHA-256、RIPEMD-160、RFC 6979 low-S ECDSA 与 BIP-340 Schnorr（官方向量 KAT）；BIP-360 混合见证中经典 Schnorr 与 FIPS 204 / 205 PQC 签名同时覆盖同一 `SHA256d` sighash，并以 `SHA3-256` 承诺锚绑定 PQC 公钥（commit-reveal）。
- **结果**：经典签名、PQC 签名或 sighash 任一 1-bit 篡改均在原生层被拒绝；API 以 HTTP 200 + `tamper_intercepted: true` + `error_code` 返回，前端稳定呈现拦截告警而非 500 错误。

### ADR-019：GitHub 开源治理与 Windows MSVC 一致性 CI（`.github/workflows/ci.yml` + `scripts/github_preflight_audit.py`）
- **背景**：33 个引擎的 `/W4 /WX` 零告警承诺必须在与本地相同的编译器上持续验证，且开源发布不能泄露密钥或提交缓存。
- **决策**：根 CI 全部运行于 `windows-latest` + MSVC 2022（`ilammy/msvc-dev-cmd`），分 4 个作业：组合审计（链接 / 版本 / 33 引擎 `/W4 /WX` / AST / 预检）、QuantumVista（26 引擎构建 + pytest + 示例 14）、QShield（7 引擎构建 + KAT + pytest + 示例 05）、双前端矩阵（`tsc --noEmit` + Vite）；发布前由 `github_preflight_audit.py` 检查硬编码密钥、被跟踪缓存、必备治理文件（`LICENSE` / `SECURITY.md` / `CONTRIBUTING.md` / `CITATION.cff` / 双语 README）、AST 告警、断链与超大文件。
- **结果**：本地 `scripts/verify_all.ps1`（17 阶段）与远端 CI 使用同一套脚本与阈值，GitHub “Cite this repository” 与私密漏洞报告开箱可用。
