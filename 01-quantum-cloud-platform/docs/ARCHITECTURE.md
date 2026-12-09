# QuantumVista Studio v9.0 (`v9.0.0`) — 纯软件系统架构与量子物理计算白皮书

本文档详述 **QuantumVista Studio `v9.0.0`** 的纯软件分层架构、26 个零告警（`/W4 /WX`）C++20 AVX2/FMA/OpenMP 异构仿真核心（含 v9.0 新增 Shor ECDLP / Grover PoW / FTQC 比特币资源估算引擎）、交互式多层级量子编译器、三路噪声与 ZNE 对比引擎、真实业务 CSV/JSON 数据求解器以及 `56` 规范端点 FastAPI 企业网关。

---

## 1. 纯软件分层架构总览

```mermaid
flowchart TB
    UI["React 18 + TypeScript 专业中文工作台\n(7 大垂直工作区 · 深浅双主题 · 代码分包 · 零硬件演示包袱)"]
    API["FastAPI + Pydantic v2 + RBAC + TokenBucket + SQLAlchemy 2.0\n(56 规范 REST/WS/Metrics 路由 · SQLite WAL / MySQL 8.0 / Redis 7)"]
    V8["v8.0 纯软件核心能力层\n三路噪声/ZNE 对比 · 多框架互转 (QASM3/Qiskit/Cirq/PennyLane)\n真实业务数据 CSV/JSON 求解器 (Portfolio / VRP / MaxCut)"]
    WS["WorkspaceCircuitORM CRUD + 7-Pass SABRE/ZX 管线观测器\n+ Batch Primitives Runtime V2 (SHA-256 缓存 & 异构自动路由)"]
    QEC["6 架构 FTQC 容错纠错 + 4 领域 47 纯计算量子求解器"]
    V9["v9.0 量子密码分析层 (/api/v1/cryptanalysis/*)\nShor ECDLP 2D 逆 QFT · Grover PoW · FTQC secp256k1 资源估算"]
    CPP["26 引擎零告警 (/W4 /WX) C++20 AVX2/FMA/OpenMP 高性能核心\n(cpp_core/quantumvista_core.dll / .so · 9,370 C++ SLOC)"]

    UI <--> API
    API --> V8 --> CPP
    API --> WS --> CPP
    API --> QEC --> CPP
    API --> V9 --> CPP
```

---

## 2. 26 引擎原生 C++20 AVX2+FMA+OpenMP 异构算力织物（`cpp_core/`）

单一仿真方法无法同时覆盖 24 比特全振幅通用线路、2,048 比特 Clifford 纠错、96 比特浅层动力学与 16 比特二维多体量子相变。`quantumvista_core.dll/.so` 提供五大互补计算范式：

1. **SoA AVX2+FMA+OpenMP 态矢引擎（`statevector_avx2.cpp`）**：分离存储连续 `re[2^n]` 与 `im[2^n]` 数组（Structure-of-Arrays），目标比特 $t \ge 2$ 时满载 256-bit YMM 寄存器执行 `_mm256_fmadd_pd` 蝴蝶更新（`20Q` 仅 `10.34 ms`，`22Q` `152.79 ms`，误差 `3.33e-16`）。
2. **64-Bit 位压缩辛表 + 硬件 `POPCNT` 稳定子（`stabilizer_bitpacked.cpp`）**：按 `uint64_t` 字打包 $2n \times 2n$ 二元辛矩阵，利用 `std::popcount` 计算 CHP 行乘相位（`128Q` `1.13M shots/s`，`2,048Q × 512` 仅 `78.66 ms`，GHZ 关联 `1.0000`）。
3. **复数 Jacobi-SVD MPS / 32Q TEBD / 24Q 含噪 MPO（`mps_engine.cpp`, `dmrg_and_tebd_engine.cpp`, `mpo_noisy_engine.cpp`）**：`96Q` 非 Clifford MPS `0.246 ms`；`32Q` 二阶 Trotter TEBD 精确复现 Lieb-Robinson 光锥速度 $v_{LR} = 1.414$；`24Q` 含噪 MPO 突破 4 PB 密度矩阵内存墙（`0.666 ms`，6Q 精确误差 `4.26e-13`）。
4. **无矩阵 OpenMP Lanczos 精确对角化（`fermion_fci_davidson.cpp`, `tensor_network_peps_2d.cpp`）**：现场按位翻转 $s \oplus 2^q$ 并行求 $H|v\rangle$，以 **`14.5 MB` 替代 `32 GB` 稠密矩阵** 求解 16Q（`65,536` 维）2D `4×4` 环面伊辛量子相变（残差 `5.80e-8`，格点纠缠熵峰 `1.037 bits`）。
5. **多物理范式专用内核**：`18×18` 光量子玻色采样 Gray-Code Glynn 积和式（`2.24 ms`，`8.43 GOPS`）、`12`-Majorana 非阿贝尔拓扑编织（`0.36 ms`，Yang-Baxter `0.0`）、48-Fock 玻色 GKP/Kerr-Cat 2D Wigner（`1.54 ms`）、中性原子里德堡 UD-MIS（`88.91%` 精确 MIS）、8Q `LiH` Givens-UCCSD 化学势能面（`0.94 ms`，`0.0 mHa` 误差）与 12Q 1+2 体反绝热退火（`783.25×` 提升）。

---

## 3. v8.0 纯软件三大新增引擎层（`quantumvista/cloud_api/pure_software_v8.py`）

1. **三路自定义噪声与 ZNE 对比引擎（`POST /api/v1/simulator/compare-noise`）**：支持用户自定义 $T_1 / T_2$、单/双门错误率与读出误差，基于同一线路同步执行 C++20 理想态矢、精确 Kraus 含噪密度矩阵与 `1x/3x/5x` 酉门折叠零噪声外推（ZNE），实测典型线路 TVD 由 `0.0851` 压降至 `0.0078`（`10.88×` 误差压制）。
2. **多框架纯软件代码转译器（`POST /api/v1/compiler/convert`）**：将 OpenQASM 2.0 无损转译为可直接运行的 `OpenQASM 3.0`、`Qiskit`、`Cirq` 与 `PennyLane` 源码及 IR JSON，并执行精确态矢保真度等价验证（`equivalence_fidelity = 1.0`）。
3. **真实业务数据（CSV / JSON）量子优化求解器**：支持直接粘贴或上传用户业务数据，求解 **投资组合优化（Markowitz QUBO/QAOA + 有效前沿 + CSV 导出）**、**二维物流路径 VRP（CVaR-QAOA + 相对贪心基准里程节省率 + 路径几何）** 与 **加权图 MaxCut（多深度 QAOA + 精确解近似比 + 二分图坐标）**。

---

## 4. v9.0 第 26 引擎：量子密码分析与比特币 FTQC（`cpp_core/shor_ecdlp_grover_engine.cpp`）

| 导出 C ABI | 物理 / 数学模型 | 工程实现要点 |
| :--- | :--- | :--- |
| `qv_shor_ecdlp_statevector` | Shor ECDLP：$\sum_{x_1,x_2}\lvert x_1,x_2\rangle\lvert x_2 G - x_1 Q\rangle$ → $\text{QFT}^\dagger_{2^m}\otimes\text{QFT}^\dagger_{2^m}$ → 峰值脊线 $j_1 + d \cdot j_2 \equiv 0 \pmod r$ | C ABI 仅接收公钥 $Q=(q_x,q_y)$（绝不传入 `secret_d`）；精确仿射群律（无穷远点、倍点、逆元），按输出点分支并行做 2D 逆 QFT（OpenMP），可选退极化 / 相位噪声；$r \nmid 2^m$ 时以 $\lfloor r j / 2^m \rceil$ 取整并通过扩展欧几里得模逆求解，最终确定性验证 $d_{\text{rec}}G = Q$ |
| `qv_grover_pow_preimage` | $n$ 比特（`4..16`）Grover：$(2\lvert s\rangle\langle s\rvert - I)O_f$，ARX 雪崩微哈希预言机 $H(x \oplus \text{seed})$ 前导零 $\ge d_{\text{zeros}}$ | 精确 $2^n$ 态矢 AVX2 反射；输出 $P(k)$ 轨迹、经典累计概率与获胜 nonce，对应比特币 `SHA256d(header‖nonce) < Target` 与 `HASH160` 前像搜索 |
| `qv_ftqc_bitcoin_resource_estimate` | Roetteler 2017 逻辑资源 · Webber 2022 比特币时间窗 · Litinski 2023 active-volume · IBM `[[144,12,12]]` Gross qLDPC | 4 种 QEC 架构下码距、物理比特、T 工厂与破解时间；与比特币 `600 s` 出块内存池窗口 / `3600 s` 拥堵窗口比较，并给出 RSA、Grover 与 NIST PQC 目标对照 |

Python 层：`quantumvista/simulators/cpp_engines.py` 封装 ctypes 调用，`quantumvista/verticals/shor_ecdlp_bitcoin.py` 组装 API 响应并在 `quantumvista/cloud_api/solvers_catalog.py` 注册；前端工作区「量子破译与比特币 FTQC」渲染有限域曲线点阵、$2^m \times 2^m$ 逆 QFT 干涉热力图、Grover 振荡曲线与 FTQC 资源对比。完整数学推导与比特币迁移分析见 [`docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](../../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)。
