# QuantumVista Studio v9.0 (`v9.0.0`) — 纯软件全栈量子仿真、编译、优化与量子密码分析工作台

[![版本](https://img.shields.io/badge/Release-v9.0.0-0ea5e9)](#)
[![技术栈](https://img.shields.io/badge/Stack-C%2B%2B20%20%2B%20Python%203.11%20%2B%20React%2018-blue)](#)
[![C++20 核心](https://img.shields.io/badge/C%2B%2B20-26%20AVX2%2FFMA%2FOpenMP%20Engines%20(0%20%2FW4%20Warnings)-10b981)](#)
[![自动化测试](https://img.shields.io/badge/Tests-154%20Pytest%20%2B%206%20Node%20Passing-22c55e)](#)
[![运行示例](https://img.shields.io/badge/Examples-14%2F14%20Verified-6366f1)](#)
[![开源协议: MIT](https://img.shields.io/badge/License-MIT-amber)](LICENSE)

**QuantumVista Studio `v9.0.0`** 是一款 **100% 纯软件、独立部署、商业级全栈开源量子仿真、编译、优化与量子密码分析工作台**，核心架构由 **`26` 个零告警（`/W4 /WX`）原生 C++20 AVX2/FMA/OpenMP 异构计算引擎**（`9,370` C++ SLOC）、**FastAPI / SQLAlchemy 2.0 / Redis / WebSocket 企业网关**（`56` 个规范 REST/WS/Prometheus 端点，`57` 总路由含 `/api/health`）以及 **7 大垂直专业工作区 React 18 / TypeScript 全中文工作台**（深色工程主题 + 高对比浅色主题，Vite 代码分包构建）组成。

平台覆盖 **5 引擎异构仿真织物**（24Q SoA 态矢 / 2,048Q 位压缩稳定子 / 96Q 复数 MPS / 10Q 精确 Kraus 密度矩阵 / 24Q 含噪 MPO）、**实时三路自定义噪声与 ZNE 保真度对比**、**OpenQASM 3.0 / Qiskit / Cirq / PennyLane 多框架无损互转**（态矢等价认证 `F=1.0`）、**交互式 7-Pass SABRE + ZX-Calculus 编译管线观测器**、**Batch Primitives Runtime V2**、**6 大架构容错量子纠错（FTQC & QEC）套件**、**真实业务 CSV / JSON 量子优化工作台** + **`47` 个专业量子求解器**，以及 v9.0 新增的 **量子破译与比特币 FTQC 实验室**：玩具素域曲线上的 **Shor 椭圆曲线离散对数（ECDLP）精确态矢仿真 + 2D 逆 QFT 私钥恢复**、**Grover 比特币 PoW 哈希前像振幅放大** 与 **256-bit `secp256k1` 四架构 FTQC 资源估算 vs 比特币 `600 s` 内存池窗口**。

> [!IMPORTANT]
> 量子密码分析模块仅用于防御性迁移规划与教学研究：Shor 引擎只在 $3 \le m \le 5$ 的玩具曲线上做精确经典仿真，不可能攻击真实 256-bit 密钥。详见 [`../SECURITY.md`](../SECURITY.md) 与白皮书 [`../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)。

---

## 纯软件量子仿真、编译与密码分析工作台实景（`7` 大工作区 · 深浅双主题）

> 以下全部界面均由生产级 FastAPI 后端与 26 引擎原生 C++20 DLL 驱动，在真实无头浏览器实采（`1440×900`，零控制台报错、零 HTTP >= 400、零水平溢出）。

### 1. 量子破译与比特币 FTQC 实验室（v9.0 新增 · 深色 / 浅色）
选择 $y^2 \equiv x^3 + 7 \pmod p$ 比特币 `secp256k1` 同族玩具曲线、私钥 $d$、寄存器比特 $m$ 与噪声 $p$，实时渲染 **有限域曲线点阵（生成元 $G$ 与公钥 $Q = dG$）**、**$2^m \times 2^m$ 二维逆 QFT 干涉热力图与相位脊线 $j_1 + d \cdot j_2 \equiv 0 \pmod r$**、**私钥恢复校验卡（`d_recovered == secret_d`、量子成功概率、C++20 延迟）**；并联动 **Grover PoW 振荡曲线（最优 $\lfloor \frac{\pi}{4}\sqrt{N/M} \rfloor$ 与过旋转回落）** 及 **4 架构 FTQC 物理比特 / 破解时间 vs `600 s` 内存池 / `3600 s` 拥堵窗口** 与密码目标威胁矩阵。

![QuantumVista Studio v9.0 量子破译与比特币 FTQC 实验室（深色主题）](docs/screenshots/qv_v9_dark_cryptanalysis.png)
![QuantumVista Studio v9.0 量子破译与比特币 FTQC 实验室（浅色主题）](docs/screenshots/qv_v9_light_cryptanalysis.png)

### 2. 算力总览、目标仿真噪声架构与三路噪声/ZNE 对比
实时切换 3 套纯软件目标芯片拓扑与噪声模型（`超导二维网格 12Q`、`重六角拓扑 12Q`、`全连接离子阱 10Q`），动态调节 $T_1 / T_2$、单/双门错误率与读出误差，毫秒级对比理想态矢、含噪密度矩阵与 ZNE 误差压制曲线。

![QuantumVista Studio 算力总览与自定义噪声对比（深色主题）](docs/screenshots/qv_v8_dark_overview.png)
![QuantumVista Studio 算力总览（浅色主题）](docs/screenshots/qv_v8_light_overview.png)

### 3. 量子线路 IDE、实时噪声与 ZNE 对比 & 多框架源码互转
持久化 OpenQASM 2.0/3.0 线路工作区 CRUD、逐 Pass 编译管线观测器（`ZX-Opt`、`Peephole`、`Layout`、`SABRE`、`Post-Opt`、`SU(2)`、`XY4-DD`），支持对当前线路运行 **理想 vs Kraus vs ZNE 三路对比** 以及一键转译为 **OpenQASM 3.0 / Qiskit / Cirq / PennyLane** 可执行源码（等价保真度 `1.0000`）。

![QuantumVista Studio 量子线路 IDE 与 SABRE/ZX 编译器](docs/screenshots/qv_v8_dark_circuit_ide.png)
![QuantumVista Studio 实时三路噪声与 ZNE 对比](docs/screenshots/qv_v8_dark_noise_zne.png)
![QuantumVista Studio 多框架源码无损互转弹窗](docs/screenshots/qv_v8_dark_framework_convert.png)

### 4. Batch Primitives Runtime V2 与 6 架构 FTQC 容错纠错工作台
Sampler & Estimator PUB 批处理瀑布图、SHA-256 编译缓存去重与双次作业并排对比；交互式 `d=3..9` 旋转表面码晶格实时渲染 MWPM 恢复匹配链、线路级阈值曲线、四码族解码锦标赛与 48-Fock 玻色 Wigner 相空间热力图。

![QuantumVista Studio Batch Primitives Runtime V2](docs/screenshots/qv_v8_dark_runtime_v2.png)
![QuantumVista Studio FTQC 表面码晶格与 MWPM 匹配链](docs/screenshots/qv_v8_dark_ftqc_qec.png)

### 5. 真实业务 CSV / JSON 量子优化求解器与内核诊断
支持上传或粘贴企业真实 CSV/JSON 数据并导出计算结果：Markowitz 投资组合权重与有效前沿、2D 物流 VRP 最优车辆路径（较贪心基线节省 `15.02%`）、加权图 MaxCut 二分着色图（近似比 `1.0`），以及 C++20 内核矩阵与多语言 SDK 代码生成。

![QuantumVista Studio 真实业务 CSV 投资组合 QAOA 与有效前沿](docs/screenshots/qv_v8_dark_business_portfolio.png)
![QuantumVista Studio 真实业务 CSV 物流路径 VRP 二维路径图](docs/screenshots/qv_v8_dark_business_vrp.png)
![QuantumVista Studio 真实业务 CSV 加权图 MaxCut 二分图](docs/screenshots/qv_v8_dark_business_maxcut.png)
![QuantumVista Studio C++20 内核自检与 SDK 生成](docs/screenshots/qv_v8_dark_system_sdk.png)

---

## 20 核本地实测 C++20 引擎性能基准

以下指标均在 20 逻辑核 Intel x86-64 AVX2/FMA 工作站 **100% 本地直接实测**（`MSVC 2022 /O2 /arch:AVX2 /openmp /std:c++20`，**`26/26` 引擎通过 `/W4 /WX` 零告警编译**，`145` 个 Python 文件 **`0` 项 AST 安全告警**，总有效代码 **`52,833` SLOC**）。随时可通过 `python benchmarks/run_qv4_benchmarks.py` 完整复现（原始 JSON 归档于 [`benchmarks/results_20core.json`](benchmarks/results_20core.json)）。

### 26 个原生 C++20 AVX2+FMA+OpenMP 核心引擎（`cpp_core/quantumvista_core.dll` / `.so`）

| # | 原生 C++20 内核 | 核心物理模型与计算能力 | 20 核本地实测指标 |
| :---: | :--- | :--- | :--- |
| 1 | `statevector_avx2.cpp` | Structure-of-Arrays (SoA) AVX2+FMA 态矢（最高 `24Q`） | **20Q（`1.05M` 振幅）`10.34 ms`** · **12Q 较 Python 加速 `73.0×`** · **22Q `152.79 ms`** · 误差 `3.33e-16` |
| 2 | `stabilizer_bitpacked.cpp` | 64-Bit 位压缩辛表 + 硬件 `POPCNT` 稳定子 | **128Q `1.13M shots/s`**（`0.45 ms`）· **2,048Q × 512 shots `78.66 ms`**（GHZ 关联 `1.0000`） |
| 3 | `mps_engine.cpp` | 复数 Jacobi-SVD 1D 矩阵乘积态 MPS（`16Q–96Q`） | **96Q 非 Clifford 砖墙线路（`χ=16`）`0.246 ms`**（保真度 `>= 1.000000`） |
| 4 | `pqc_ntt_engine.cpp` | AVX2+OpenMP 模多项式 NTT 核心加速基准（`q=3329 / 8380417`） | **`1.96M poly/s`**（`867.5×`）· **`2.51M poly/s`**（**`1,521.3×`**）· `0` 整数误差 |
| 5 | `surface_qec_engine.cpp` | 2D 旋转表面码（`d=3..9`，确定性 2-Opt MWPM + Union-Find） | **110 万次解码 `6.041 s`** · **`28.76M shots/s`**（`d=3`）· **`2.98 μs`** UF（`d=9`） |
| 6 | `spacetime_qec_engine.cpp` | 3D 时空与 15-Pauli CNOT 线路级 MWPM + Stim `.dem` 导出 | `d=5` LER/轮 `0.00000`（`p=0.002`）、`0.00382`（`p=0.010`）vs `d=3` `0.02041` |
| 7 | `qldpc_bposd_engine.cpp` | IBM Nature 2024 `[[144,12,12]]` Gross 双变量循环码 BP+OSD-1 | **`24.0` 物理/逻辑比特**（较 `d=12` 表面码密集 **`12×`**），**`1.67M shots/s`** |
| 8 | `density_matrix_engine.cpp` | 精确 `2^n × 2^n` Kraus 含噪密度矩阵（$T_1/T_2$ + 退极化） | **10Q（`1024×1024`）`13.28 ms`** · `Tr(ρ) = 1.000000` · 酉门折叠 ZNE |
| 9 | `vqa_gradient_engine.cpp` | OpenMP 并行参数移位 VQE + Adam（`8Q` TFIM） | **`379,611 circuits/s`**（`17.12 ms` 收敛，`E* = -9.161468`） |
| 10 | `mpo_noisy_engine.cpp` | 24Q 含噪矩阵乘积算符（MPO）张量网络 | **`0.666 ms`**（突破 4 PB 密度矩阵内存墙），6Q 精确对标误差 **`4.26e-13`** |
| 11 | `pauli_twirling_engine.cpp` | 随机编译（Randomized Compiling）/ Pauli Twirling PTM 分析 | PTM 非对角 Frobenius 范数 **`0.4448 → 4.36e-19`**，最深线路 TVD 压降 **`6.18×`** |
| 12 | `dmrg_and_tebd_engine.cpp` | 32Q 二阶 Trotter TEBD 自旋链光锥演化 | **`1.75 ms`**，精确复现 Lieb-Robinson 速度 $v_{LR} = \mathbf{1.414}$，磁化误差 **`4.44e-16`** |
| 13 | `fermion_fci_davidson.cpp` | 14Q 无矩阵稀疏泡利 Lanczos FCI 本征求解器 | **`89.49 ms`**，**`15 MB`** 替代 `4.0 GB` 稠密矩阵，8Q 对比 `eigh` 误差 **`2.06e-10`** |
| 14 | `magic_state_distill_engine.cpp` | Bravyi-Kitaev `[[15,1,3]]` 15-to-1 魔态蒸馏 & `[[19,1,5]]` 彩色码 | **`245.96M trials/s`**（252 万次 `10.25 ms`），`p=1%` 下 **`277.1×`** 立方抑制 |
| 15 | `bosonic_gkp_cat_engine.cpp` | 有限能量玻色 GKP 与 4 分量 Kerr-Cat（`48` Fock Wigner） | **`1.54 ms`** GKP（`9.9 dB`，`W_min=-0.1819`）；Kerr-Cat 宇称追踪增益 **`12.36×`** |
| 16 | `rydberg_neutral_atom_engine.cpp` | 中性原子 $^{87}\text{Rb}$ 里德堡阻塞光镊模拟器 | 10 原子 UD-MIS **`99.92%`** 合法独立集 / **`88.91%`** 精确 MIS；9 原子 $Z_2$ 序参量 `0.8943` |
| 17 | `fermion_hubbard_trotter.cpp` | 12Q（6 格点自旋）Fermi-Hubbard 莫特绝缘淬火 | **`7.56×`** 莫特双占压制（`U/t=10`），模长误差 `9.94e-14`，$N_\uparrow$ 误差 `3.01e-13` |
| 18 | `floquet_time_crystal_engine.cpp` | 12Q MBL Floquet 离散时间晶体（`Nature 2022`） | 次谐波 $2T$ 晚期序参量 `0.7072` vs 无序缺失 `0.0228`（**`22.79×`** 频谱锁相） |
| 19 | `quantum_boltzmann_qbm.cpp` | 精确热吉布斯态 / 热场双态（TFD）与量子玻尔兹曼机训练 | KL 散度 **`1.2654 → 0.00133`（压降 `948.5×`）**，`TVD = 0.01516` |
| 20 | `bose_hubbard_boson_sampling.cpp` | 光量子玻色采样与精确 Gray-Code Glynn #P-Hard 积和式 | **`18×18` 复积和式 `2.24 ms`（`8.43 GOPS`）**，HOM `P(1,1)=0.0`，聚束增强 `1.256×` |
| 21 | `topological_majorana_braiding.cpp` | 12-Majorana（64 维 Fock）非阿贝尔伊辛任意子拓扑编织 | **`0.36 ms`**，Clifford `0.0`，Yang-Baxter `0.0`，`||[B0,B1]||=1.0`，`2.5 μm` **`4.25e+8×`** 保护 |
| 22 | `tensor_network_peps_2d.cpp` | 16Q（`65,536` 维）2D `4×4` 环面伊辛量子相变无矩阵 Lanczos | **`188.38 ms`**，**`14.5 MB`** 替代 `32 GB` 稠密矩阵，残差 `5.80e-8`，$M_Z^2$ 跌落 **`8.4×`** |
| 23 | `quantum_chemistry_uccsd_engine.cpp` | 8Q `LiH` 活性空间粒子守恒 Givens-UCCSD vs 精确 FCI | **`0.94 ms`**，$R_{\text{eq}}=1.60\ \text{Å}$，全曲线 **`0.0 mHa`** 误差 vs RHF `+121.31 mHa` 崩塌 |
| 24 | `qec_neural_mwpm_fusion.cpp` | 模拟 Soft-IQ 对数似然比精确 32 态 Viterbi MAP 时空 QEC | **`101.17 ms`**（`1.38M shots/s`），相对硬判决 SNR 1.8 压降 **`1.83×`** / 峰值 **`2.83×`** |
| 25 | `quantum_annealing_spin_glass.cpp` | 12Q（`4,096` 维）1+2 体反绝热捷径（CD/STA）受挫自旋玻璃退火 | **`58.39 ms`**，`T=1.0` 基态概率 `0.00065 → 0.50898`（**`783.25×` 提升**），模长误差 `2.18e-14` |
| **26** | **`shor_ecdlp_grover_engine.cpp`** | **Shor ECDLP 精确态矢 + 2D 逆 QFT（$E(\mathbb{F}_p)$ 仿射群律）· Grover PoW 前像振幅放大 · 4 架构 FTQC `secp256k1` 资源估算** | **$y^2 \equiv x^3+7 \pmod{11}$（$r=12$，$m=4$）恢复 $d=5$ 并校验 $dG=Q$，`1.49 ms`，成功概率 `0.6640`** · 12Q Grover 峰值 `0.9987`（$k^*=$`15`，`0.73 ms`） |

---

## 快速启动与部署

```bash
# 1. 编译全部 26 个 C++20 AVX2/FMA/OpenMP 原生核心引擎
python cpp_core/build_native.py

# 2. 安装依赖并执行纯软件系统自检（核验 26/26 DLL 符号、5 引擎仿真织物与 web_dist）
pip install -e ".[cloud,dev]"
python -m quantumvista doctor

# 3. 运行全量自动化测试（Pytest + Node JS 引擎测试）
python -m pytest -q
node tests/test_js_engine.mjs

# 4. 运行 v9.0 量子密码分析示例（Shor ECDLP / Grover PoW / FTQC 比特币资源）与 20 核基准成绩单
python examples/14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py
python -m quantumvista bench-summary

# 5. 启动 QuantumVista Studio v9.0 (:8765)
python -m quantumvista serve --port 8765
# Windows 一键启动：双击 start_quantum_vista.bat；或在仓库根目录运行 python launch_flagship.py --quantumvista
# Docker 容器编排：docker compose up --build
```

### 可运行旗舰示例脚本（`examples/` — `14/14` 端到端实测通过）
`01_entanglement_and_qasm.py` · `02_pulse_control_rabi.py` · `03_bb84_quantum_security.py` · `04_vqe_and_qaoa_industry.py` · `05_ftqc_magic_state_and_lattice_surgery.py` · `06_ab_initio_vqd_hubbard_and_lanczos.py` · `07_boson_sampling_and_qft_spectral_pde.py` · `08_quantum_repeater_and_fips_pqc.py` · `09_zx_cvar_vrp_and_live_fpga_bridge.py` · `10_ising2d_majorana_lih_xzzx_tournament.py` · `11_batch_primitives_runtime_v2.py` · `12_cloud_v7_workspace_transpiler_and_catalog.py` · `13_pure_software_v8_noise_compare_and_csv_solvers.py` · **`14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py`**

### 工程文档索引
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 纯软件系统架构、26 引擎 C++20 仿真织物与 v9.0 量子密码分析引擎白皮书
- [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md) — 完整 `56` 规范端点（`57` 总路由）REST / WebSocket / OpenAPI v9.0 接口规范
- [`docs/ADR_DESIGN_DECISIONS.md`](docs/ADR_DESIGN_DECISIONS.md) — 架构决策记录（ADR）
- [`docs/RESUME_TRACK1_CLOUD_FULLSTACK.md`](docs/RESUME_TRACK1_CLOUD_FULLSTACK.md) — 工程能力总结与核心技术深度问答
- [`../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md) — 比特币量子密码分析与后量子迁移技术白皮书
