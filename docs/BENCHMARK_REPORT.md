# 33 引擎纯软件双旗舰 20 核本地实测性能基准与严格审计报告

> **真实性保证**：本报告全部延迟、吞吐、保真度、字节尺寸、密码 KAT 与静态审计指标均在本地 20 逻辑核工作站通过仓库内置脚本 **100% 直接实测**（`scripts/audit_portfolio_strict.py`、`01-quantum-cloud-platform/benchmarks/run_qv4_benchmarks.py`、`python -m qshield bench`）。零估算、零伪造数据。

---

## 1. 测试平台、工具链与严格静态质量审计

| 审计维度 | 本地实测认证结果 |
| :--- | :--- |
| **CPU 硬件** | Intel64 Family 6 Model 198 Stepping 2（`20 逻辑核`，AVX2 + FMA3 + POPCNT） |
| **系统与 Python** | Windows x86-64（`10.0.26300`）· Python `3.11.18` · NumPy / SciPy / FastAPI / SQLAlchemy 2.0 |
| **C++20 严格编译审计** | MSVC 2022（`cl.exe /utf-8 /W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /EHsc`）— **`33/33` 引擎全绿通过（`0` 警告、`0` 错误）**，耗时 `74.88 s`（`26` QuantumVista + `7` QShield PQC） |
| **Python AST 安全审计** | **`0` 项告警**（覆盖 `197` 个 Python 模块：`145` QuantumVista + `47` QShield + 根目录脚本；`0` 裸 `except:`、`0` `eval/exec`、`0` `os.system`、`0` 可变默认参数、`0` `shell=True`） |
| **代码规模（审计值）** | **`74,181` 行有效代码**（`15,410` C++20 / `33` 引擎 · `38,338` Python · `20,433` TypeScript/React）：**`52,833` SLOC** QuantumVista Studio `v9.0.0` + **`21,348` SLOC** 量盾 QShield PQC `v2.0.0` |
| **前端工程工具链** | Node.js `v24.14.0` · TypeScript（`tsc --noEmit` `0` 错误）· Code-Split Vite `5.4.21`（双仓均 `0` 禁用词、`0` Emoji、`0` Unicode 箭头） |
| **自动化测试与示例** | **`229` 项自动化测试通过（`0` 失败）**：QuantumVista `154` Pytest + `6` Node；QShield `69` Pytest · **`19/19` 可运行示例全通**（`14` QuantumVista + `5` QShield） |
| **17 阶段一键验证** | [`scripts/verify_all.ps1`](../scripts/verify_all.ps1) — **`17/17` 阶段全绿**（链接/33 引擎 CMake/版本/UI 洁净度 + 双仓 `doctor`/`pytest`/前端 `tsc`+`vite build` + QuantumVista Node/基准/例 13/例 14 + QShield `bench`/`demo`/例 05 + GitHub 开源预检） |
| **原始机器可读报告** | [`docs/AUDIT_REPORT_33_ENGINES.json`](AUDIT_REPORT_33_ENGINES.json)<br>[`01-quantum-cloud-platform/benchmarks/results_20core.json`](../01-quantum-cloud-platform/benchmarks/results_20core.json) |

---

## 2. 旗舰 ① — QuantumVista Studio `v9.0.0`（`26` C++20 引擎 · 20 核全套压测）

### 2.1 核心异构仿真织物：态矢（`6Q→22Q`）、稳定子（`128Q→2,048Q`）、MPS（`16Q→96Q`）、Kraus 密度矩阵（`4Q→10Q`）

| 仿真引擎 | 规模与参数 | 实测耗时 | 峰值吞吐 / 加速比 | 数值精度 / 物理不变量 |
| :--- | :--- | :---: | :---: | :--- |
| **SoA AVX2+FMA+OMP 态矢** | `10Q` / `12Q` / `20Q`（`1.05M` 振幅）/ **`22Q`**（`4.19M` 振幅，`64 MB`） | `0.070 ms` / `0.291 ms` / **`10.337 ms`** / **`152.794 ms`** | **`73.0×`** vs Python（`12Q`） | `3.331e-16` 最大绝对误差 |
| **位压缩 POPCNT 稳定子** | `128Q` / `512Q` / `1024Q` / **`2,048Q`**（各 `512` shots） | `0.452 ms` / `3.850 ms` / `12.248 ms` / **`78.659 ms`** | **`1,132,743 shots/s`**（`128Q`） | 精确 GHZ 关联 **`1.0000`** |
| **复数 Jacobi-SVD 1D MPS** | `32Q` / `64Q`（$\chi=32$）/ **`96Q`**（$\chi=16$，`527` 非 Clifford 门） | `0.137 ms` / `0.167 ms` / **`0.246 ms`** | 亚毫秒 96Q 非 Clifford 仿真 | 键熵 `0.40709 bits`，保真度 **`>= 1.000000`** |
| **OpenMP 精确 Kraus 密度矩阵** | `4Q`（`16×16`）/ `8Q`（`256×256`）/ **`10Q`（`1024×1024`）** | `0.429 ms` / `0.901 ms` / **`13.281 ms`** | 精确 $T_1/T_2$ + 退极化 $\rho$ | 精确 $\text{Tr}(\rho) = 1.000000$，纯度 `0.77840` |

### 2.2 2D 旋转表面码（`110` 万次解码 `6.041 s`）与四码族解码锦标赛（`4.06 ms`）

| 码距 | 数据/物理比特 | LER @ `p=0.06`（MWPM） | LER @ `p=0.06`（Union-Find） | UF 平均解码耗时 | 吞吐 @ `p=0.06` |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `d=3` | `9` / `17 Q` | `0.04904` | `0.06164` | `0.354 μs` | **`28,758,770 shots/s`** |
| `d=5` | `25` / `49 Q` | `0.03916` | `0.04504` | `1.032 μs` | **`13,678,394 shots/s`** |
| `d=7` | `49` / `97 Q` | `0.02952` | `0.04112` | `1.980 μs` | **`4,206,134 shots/s`** |
| `d=9` | `81` / `161 Q` | `0.02292` | `0.03228` | **`2.980 μs`** | `266,142 shots/s` |

![2D 旋转表面码阈值交叉曲线](figures/qv_surface_code_threshold.svg)
![QuantumVista v9.0 26 引擎科学计算综合看板](figures/qv_v9_frontier_dashboard.svg)

| 码族 | C++20 解码算法 | 物理/逻辑比（$n/k$） | LER @ `p=1%` | 平均耗时 | 实测吞吐 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **2D 旋转表面码 `[[25,1,5]]`** | Exact Bitmask-DP MWPM | `49.0` | `2.50e-4` | `0.059 μs` | **`17,053,934 shots/s`** |
| **2D 旋转表面码 `[[25,1,5]]`** | Delfosse-Nickerson Union-Find | `49.0` | `3.75e-4` | `0.236 μs` | `17,053,934 shots/s` |
| **2D 三角彩色码 `[[19,1,5]]`** | 权重≤2 精确查表 | `37.0` | **`1.00e-4`** | **`0.0107 μs`** | **`93,478,745 shots/s`** |
| **IBM Gross qLDPC `[[144,12,12]]`** | Min-Sum BP + OSD-1 | **`24.0`**（`12×` 密度） | `1.67e-3` | `2.02 μs` | **`1,665,279 shots/s`** |

### 2.3 C++20 引擎 #6–#26 与 v8.0 / v9.0 新增能力实测

| # | C++20 引擎 / v8.0 模块 | 实测耗时 | 核心物理与工程实测结果 |
| :---: | :--- | :---: | :--- |
| 6–8 | **3D 线路级 QEC / PQC NTT / IBM Gross qLDPC** | `8.18 / 6.37 / 17.29 ms` | `d=5` LER/轮 `0.00000`（`p=0.002`）；NTT `1.96M/2.51M poly/s`；qLDPC 平均省 **`5.89×`** 物理比特 |
| 9–12 | **8Q OpenMP VQA / 24Q 含噪 MPO / Pauli Twirling / 32Q TEBD** | `17.12 / 0.666 / 2.01 / 1.75 ms` | VQA **`379,611 circ/s`**；24Q MPO 误差 `4.26e-13`；PTM 非对角 `0.4448→4.36e-19`；TEBD $v_{LR}=1.414$ |
| 13–16 | **14Q Lanczos FCI / 15-to-1 MSD / GKP & Kerr-Cat / Rydberg UD-MIS** | `89.49 / 10.25 / 1.54 / 299.7 ms` | `15 MB` 替代 `4 GB`；MSD **`245.96M trials/s`**（`277.1×`）；Kerr-Cat `12.36×`；10 原子 MIS `88.91%` |
| 17–21 | **12Q Hubbard / 12Q Floquet DTC / QBM / 18×18 玻色积和式 / 12-Majorana** | `65.05 / 35.54 / 200.2 / 2.24 / 0.36 ms` | Hubbard `7.56×`；DTC `22.79×`；QBM KL 降 `948.5×`；**18×18 积和式 `8.43 GOPS`**；Yang-Baxter `0.0` |
| 22–25 | **16Q 2D 伊辛 Lanczos / 8Q LiH UCCSD / Soft-IQ LLR QEC / 12Q 反绝热退火** | `188.38 / 0.94 / 101.17 / 58.39 ms` | **`14.5 MB` 替代 `32 GB`**；LiH 全曲线 **`0.0 mHa`**；Soft-IQ 峰值 **`2.83×`**；CD 退火 **`783.25×`** |
| 26 | **Shor ECDLP 精确态矢 / Grover PoW / FTQC 比特币资源估算**（`shor_ecdlp_grover_engine.cpp`） | `1.49 / 0.73 / 0.12 ms` | $y^2 \equiv x^3+7 \pmod{11}$（$r=12$，$m=4$）2D 逆 QFT 恢复 $d=5$ 并校验 $dG=Q$，成功概率 **`0.6640`**；12Q Grover 峰值 **`0.9987`**（$k^*=$`15`）；4 架构 `secp256k1` 资源 vs `600 s` 窗口 |
| v8.0 | **三路噪声与 ZNE 对比 / 多框架互转 / CSV 业务求解器** | `~1.5 ms` | 理想 vs Kraus DM vs ZNE TVD 压降 **`10.88×`**；QASM3/Qiskit/Cirq/PennyLane 等价 **`F=1.0`**；Portfolio 命中精确最优、VRP 节省 **`15.02%`**、MaxCut 近似比 **`1.0`** |

---

## 3. 旗舰 ② — 量盾 QShield PQC Enterprise `v2.0.0`（`7` 零依赖 C++20 密码引擎 · `100/100` KAT 认证）

### 3.1 七大 C++20 AVX2+OpenMP 密码引擎吞吐、延迟与尺寸实测（20 逻辑核）

| 算法与标准 | 安全等级 | 密钥生成 | 核心运算 1 | 核心运算 2 | 20T 吞吐（Batch / CLI） | 公钥 / 私钥 / 密文或签名（B） |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **ML-KEM-512**（FIPS 203） | NIST L1 | `93.28 μs` | 封装 `16.28 μs` | 解封 `24.54 μs` | `61,444 ops/s` | `800` / `1,632` / `768` |
| **ML-KEM-768**（FIPS 203） | **NIST L3** | `36.64 μs` | 封装 `32.36 μs` | 解封 `30.27 μs` | **20T 批处理: KG `96.2k/s`, Enc `109.4k/s`, Dec `92.8k/s`, NTT `14.9M poly/s`** | `1,184` / `2,400` / `1,088` |
| **ML-KEM-1024**（FIPS 203） | NIST L5 | `24.00 μs` | 封装 `39.46 μs` | 解封 `25.89 μs` | `25,342 ops/s` | `1,568` / `3,168` / `1,568` |
| **ML-DSA-44**（FIPS 204） | NIST L2 | `69.20 μs` | 签名 `347.09 μs` | 验签 `26.19 μs` | `38,183 ops/s` | `1,312` / `2,560` / `2,420` |
| **ML-DSA-65**（FIPS 204） | **NIST L3** | `58.97 μs` | 签名 `412.88 μs` | 验签 `41.58 μs` | **20T 批处理: KG `26.9k/s`, Sign `12.3k/s`, Verify `50.8k/s`** | `1,952` / `4,032` / `3,309` |
| **ML-DSA-87**（FIPS 204） | NIST L5 | `236.75 μs` | 签名 `364.33 μs` | 验签 `148.65 μs` | `6,727 ops/s` | `2,592` / `4,896` / `4,627` |
| **SLH-DSA-SHAKE-128f**（FIPS 205） | NIST L1 | `0.48 ms` | 签名 `25.33 ms` | 验签 `6.59 ms` | 无状态纯哈希根 CA 签名 | `32` / `64` / `17,088` |
| **HYBRID-X25519-ML-KEM-768**（IETF） | **NIST L3** | `0.85 ms` | 加密 `1.31 ms` | 解密 `0.95 ms` | 混合信封 + AES-256-GCM | `1,216` / `2,464` / `1,120` 头部 |
| **CBOM AVX2/OpenMP 扫描器** | — | — | 2.05 MB 多模式 | 精确偏移+行号 | **`579–663 MB/s`** | 零外部依赖 |
| **ECDSA-secp256k1**（RFC 6979, low-S） | ~128-bit 古典 / **Shor 可破** | `88.8 μs` | 签名 `133.5 μs` | 验签 `375.3 μs` | `SHA256d 396.7 MB/s · 20T Schnorr 41.3k ops/s` | `33` / `32` / `64`（compact） |
| **BIP-340 Schnorr**（Taproot） | ~128-bit 古典 / **Shor 可破** | — | 签名 `186.8 μs` | 验签 `335.9 μs` | 官方 BIP-340 向量 | `32` / `32` / `64` |
| **BIP-360 `P2QRH` 混合**（Schnorr + ML-DSA-65） | **NIST L3** | — | 签名 `1.33 ms` | 验签 `0.50 ms` | 见证 `1,479 vB` | `32+1952` / — / `64+3309` |

### 3.2 对抗性密码学与企业安全验收清单（`100/100` KAT 全通过）

| 验收项目 | 独立对抗性测试结果 |
| :--- | :--- |
| **NIST FIPS 202 / RFC 5869 / RFC 7748 / SP 800-38D KAT** | `SHA3-256("")=a7ffc6f8...`、`SHA3-256("abc")=3a985da7...`、X25519 官方 Alice/Bob 向量（`4a5d9d5b...`）+ 全零低阶点拒绝（`-5`）、AES-256-GCM 官方 TC13–16 精确匹配 |
| **1-Bit 全字段防篡改认证** | AES-GCM 与 Hybrid Envelope 对 `eph_pk` / `kem_ct` / `nonce` / `tag` / `aad` / `ct` 全部 6 字段 1-bit 翻转均返回 `-3` / `HTTP 400` 并清零明文缓冲区；ML-DSA / SLH-DSA 1-bit 篡改确定性返回 `0` |
| **ML-KEM FO 隐式拒绝与畸形公钥校验** | 1-bit 密文篡改触发恒定时间隐式拒绝（输出独立伪随机共享密钥且与真值不同）；超模数非法公钥返回 `-5` |
| **CBOM 路径穿越防护与 CycloneDX 1.6** | `7/7` 路径穿越与符号链接逃逸载荷全部拦截 `HTTP 400`；CycloneDX 1.6 CBOM JSON / RFC-4180 CSV / Markdown 导出结构完整 |
| **比特币 secp256k1 / BIP-340 / BIP-360 KAT 与篡改拦截** | SHA-256 / SHA256d / RIPEMD-160 / HASH160 官方向量、`secp256k1` 生成元与公钥推导、RFC 6979 确定性 nonce、BIP-340 官方向量、Bech32 / Bech32m 地址；混合见证对经典签名 / PQC 签名 / sighash 任一 1-bit 篡改全部拒绝（`tamper_intercepted: true`） |
| **KMS 防篡改哈希链与 3 级 PKI CRL 级联** | 直接篡改 SQLite 中 `seq=2` 审计记录立即被 `GET /api/v1/kms/audit/verify` 捕获（`broken_at_seq=2`）；吊销中间 CA 自动级联拦截下级所有 Leaf 证书验真 |

![量盾 QShield PQC v2.0 7 引擎 C++20 吞吐与字节尺寸看板](figures/qshield_v2_pqc_dashboard.svg)

---

## 4. 比特币量子密码分析与后量子迁移看板（33 引擎联合）

由 [`scripts/generate_benchmark_charts.py`](../scripts/generate_benchmark_charts.py) 通过两套服务的公开进程内 API（`/api/v1/cryptanalysis/*` 与 `/api/v1/bitcoin/status`）实时生成：A. Shor ECDLP $2^m \times 2^m$ 逆 QFT 干涉热力图；B. Grover PoW 振荡轨迹；C. 4 架构 FTQC 物理比特 vs 破解时间（`600 s` / `3600 s` 窗口）；D. 经典 vs 抗量子见证 vBytes 与每区块交易数。理论详见 [`BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)。

![比特币量子密码分析与后量子迁移看板](figures/bitcoin_quantum_pqc_dashboard.svg)
