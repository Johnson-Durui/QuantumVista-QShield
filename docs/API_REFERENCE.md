# 双纯软件旗舰完整 REST & WebSocket API 规范（`89` 规范端点 · `90` 总路由）

本规范完整记录两套纯软件开源旗舰平台暴露的全部 HTTP REST、Prometheus 监控与 WebSocket 实时接口（**QuantumVista Studio `v9.0.0`** `56` 规范路由 + `/api/health` 别名 = **`57` 路由**，**量盾 QShield PQC Enterprise `v2.0.0`** **`33` 路由** = **`89` 规范 / `90` 总路由**）。v9.0 / v2.0 新增的比特币量子密码分析与抗量子迁移端点见第一部分第 4 节与第二部分第 5 节，理论推导见 [`BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)。两套服务启动后均自动提供交互式 Swagger UI（`/docs`）与 OpenAPI JSON（`/openapi.json`）。

---

## 第一部分 — QuantumVista Studio `v9.0.0`（`http://127.0.0.1:8765` · `56` 规范 / `57` 总路由）

### 认证、多租户 RBAC 与限流
- **请求头**：`X-API-Key: <tenant_key>`（`auth_enforced=True` 时强制校验；默认演示租户 `quantum-lab-demo` 享有 `600 rpm` TokenBucket 限流配额）。
- **角色**：`admin`（全权与密钥签发）、`researcher`（编译/作业/求解器）、`viewer`（只读）。
- **状态码**：`200/201` 正常、`400` 畸形输入（含非法 OpenQASM / Unicode 箭头 / 畸形 CSV 拦截）、`401` 未认证、`403` 无权限、`404` 不存在、`422` Pydantic v2 参数校验失败、`429` 限流。

### 1. 平台网关、RBAC、仿真噪声架构与系统自检（`14` 规范路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/health` *（别名 `/api/health`）* | 服务健康状态、数据库引擎与 `26`-引擎 C++20 原生核心就绪度 |
| `GET` | `/api/v1/system/doctor` | **v9.0 纯软件自检**：`26/26` C++20 符号矩阵、`pure_software_mode: true`、`5/5` 异构仿真织物（24Q 态矢 / 2048Q 稳定子 / 96Q MPS / 10Q Kraus DM / 24Q MPO）与基准/缓存遥测 |
| `GET` | `/api/v1/cloud/metrics` | JSON 运行指标快照（作业数、编译缓存命中率、QEC 统计） |
| `GET` | `/metrics` | Prometheus 文本监控指标导出 |
| `GET` | `/api/v1/auth/keys` | 列出多租户 API 密钥（Admin RBAC） |
| `POST` | `/api/v1/auth/keys` | 签发新租户 API 密钥并配置角色与 RPM 配额 |
| `GET` | `/api/v1/audit` | 查询持久化租户/安全审计日志（含 `elapsed_ms`） |
| `GET` | `/api/v1/backends` | 列出 3 套纯软件仿真架构与噪声模型（`wukong_12q_grid`、`heron_12q_heavyhex`、`aria_10q_iontrap`） |
| `GET` | `/api/v1/backends/topology` | 获取仿真拓扑耦合图、双比特边保真度与架构状态 |
| `GET` | `/api/v1/backends/{backend_id}` | 获取单个仿真架构详细拓扑与门误差参数 |
| `GET` | `/api/v1/backends/{backend_id}/calibration` | 获取单个架构的单比特 $T_1/T_2$/读出误差噪声配置快照 |
| `POST` | `/api/v1/calibrate` | 执行仿真噪声基线校准快照更新 |
| `GET` | `/api/v1/calibrations` | 查询历史噪声模型基线记录 |
| `POST` | `/api/v1/benchmarks/qv` | 运行整机 Quantum Volume（`QV`）重输出认证基准 |

### 2. 工作区 CRUD、三路噪声/ZNE 对比、多框架互转、SABRE/ZX 编译器与 Runtime V2（`22` 规范路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET / POST` | `/api/v1/workspaces/circuits` | 列出/新建持久化 OpenQASM 2.0/3.0 线路（空库自动预置 4 套模板，严格 ASCII `->` 校验） |
| `GET / PUT / DELETE` | `/api/v1/workspaces/circuits/{circuit_id}` | 读取、更新与删除持久化线路 |
| `POST` | `/api/v1/workspaces/quick-benchmark` | 同步运行 2 条快速基准线路预热编译 LRU 缓存并推流 `/ws/jobs` |
| `POST` | `/api/v1/simulator/compare-noise` | **v8.0 三路自定义噪声与 ZNE 对比**：C++20 理想态矢 vs 自定义 Kraus 密度矩阵（$T_1/T_2$/1Q/2Q/读出）vs `1x/3x/5x` 酉门折叠 ZNE，返回 TVD、Hellinger 保真度与压制倍数 |
| `POST` | `/api/v1/compiler/convert` | **v8.0 多框架源码转译**：OpenQASM 2.0 一键转译 `openqasm3` / `qiskit` / `cirq` / `pennylane` 源码与 IR，附态矢精确等价验证（`fidelity=1.0`） |
| `POST` | `/api/v1/compile` | 7-Pass DAG/SABRE `O0–O3` 编译器 + SHA-256 Redis/LRU 编译缓存 |
| `POST` | `/api/v1/compiler/inspect` | 交互式 7-Pass SABRE + 可选 ZX-Calculus 管线观测器（逐 Pass 指标、O0–O3 矩阵与态矢预览） |
| `GET / POST` | `/api/v1/qasm3/demo` & `/api/v1/qasm3/simulate` | OpenQASM 3.0 动态控制流（`U3/for/if-else/gate/delay`）模板与仿真 |
| `POST` | `/api/v1/interop/convert` | 跨生态 IR 双向互转 |
| `POST / GET` | `/api/v1/jobs` & `/api/v1/jobs/{job_id}` | 提交优先级异步/同步量子作业并查询状态与结果 |
| `POST / GET` | `/api/v1/jobs/{job_id}/replay` & `/export` | 确定性作业重放与 JSON / RFC-4180 CSV 结果导出 |
| `WS` | `/ws/jobs` | 实时 WebSocket 作业生命周期事件流 |
| `POST` | `/api/v1/runtime/batch-execute` | **Batch Primitives Runtime V2（Sampler/Estimator PUBs）**：SHA-256 编译去重 + 三引擎 C++20 异构自动路由 |
| `POST` | `/api/v1/bridge/dispatch` & `/api/v1/hardware/dispatch-qcontrol` | 独立脉冲调度综合与 6 项波形安全校验（纯软件兼容端点） |

### 3. 真实业务 CSV/JSON 求解器、FTQC 6 架构纠错与 47/50 专业量子求解器（`16` 规范路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `POST` | `/api/v1/solvers/business/portfolio` | **v8.0 真实业务 CSV/JSON 投资组合优化**：Markowitz QUBO/QAOA vs 精确解、夏普比率、有效前沿与可下载 CSV |
| `POST` | `/api/v1/solvers/business/routing` | **v8.0 真实业务 CSV/JSON 物流路径 VRP**：CVaR-QAOA 路由求解、相对贪心节省率与 2D SVG 路径几何 |
| `POST` | `/api/v1/solvers/business/maxcut` | **v8.0 真实业务 CSV/JSON 加权图 MaxCut**：多深度 QAOA、近似比与二分节点坐标 |
| `POST` | `/api/v1/benchmark/cpp-sim` | 20 核实时基准：SoA 态矢 + 位压缩稳定子 + Jacobi-SVD MPS |
| `POST` | `/api/v1/qec/evaluate` · `/surface-code` · `/surface-threshold` · `/spacetime` · `/circuit-level-sweep` · `/qldpc` | 6 大容错量子纠错家族（Steane/Shor、2D/3D 表面码 + Stim `.dem`、IBM Gross `[[144,12,12]]` qLDPC） |
| `GET` | `/api/v1/solvers/catalog` | 4 大纯计算领域（`chemistry` 7 / `optimization` 10 / `many_body` 11 / `mitigation` 19 = `47` 求解器；`?include_legacy=true` 含历史 `50` 项） |
| `POST` | `/api/v1/algorithms/advanced` | 统一前沿物理、化学、优化与 QEC 求解器调度入口 |
| `POST / GET` | `/api/v1/security/pqc` · `/hybrid-qkd-pqc` · `/qkms` · `/keys` | 向后兼容历史安全仿真路由（生产级 PQC 平台见第二部分） |

### 4. v9.0 量子密码分析与比特币 FTQC 实验室（`4` 规范路由 · 公开计算端点，无需 `X-API-Key`）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/cryptanalysis/presets` | 返回玩具素域椭圆曲线预设（`secp256k1_fp11`、`secp256k1_fp13`、`secp256k1_fp17`、`cyclic_z8_fp7`）、Grover 参数与 FTQC 架构元数据 |
| `POST` | `/api/v1/cryptanalysis/ecdlp-shor` | **Shor ECDLP 精确态矢仿真**（第 26 引擎 `qv_shor_ecdlp_statevector`）：请求 `{preset_id?, p=11, a=0, b=7, gx=7, gy=8, secret_d=5, register_bits=4, noise_prob=0.0, shots=1024}`；返回 `curve`（含全部曲线点、群阶与子群阶 $r$）、`quantum_circuit`、$2^m \times 2^m$ `qft2d_heatmap`、`top_peaks[{j1,j2,probability,candidate_d,valid_key}]`、`recovered_d`、`verified`、`success_probability`、`elapsed_ms` |
| `POST` | `/api/v1/cryptanalysis/grover-pow` | **Grover PoW 哈希前像振幅放大**（`qv_grover_pow_preimage`）：请求 `{n_qubits=12, difficulty_zero_bits=8, header_seed=20261209, max_iterations=28}`；返回 `search_space_N`、`matching_solutions_M`、`optimal_iterations`、`quantum_peak_prob`、`quadratic_speedup_factor`、`trajectory[{iteration,target_probability,classical_cumulative_prob}]`、`winning_nonces` |
| `POST` | `/api/v1/cryptanalysis/ftqc-bitcoin-resources` | **256-bit `secp256k1` FTQC 资源估算**（`qv_ftqc_bitcoin_resource_estimate`）：请求 `{physical_error_rate=0.0005, cycle_time_ns=400.0, target_logical_failure=0.05}`；返回 4 架构（`surface_2d` / `xzzx_biased` / `litinski_active_volume` / `ibm_gross_qldpc`）码距、逻辑/物理比特、Toffoli、破解时间与 `breaks_mempool_600s` / `breaks_congestion_3600s`，以及 RSA / Grover / NIST PQC `targets_comparison` 与 `timeline_curve` |

---

## 第二部分 — 量盾 QShield PQC Enterprise `v2.0.0`（`http://127.0.0.1:8788` · `33` 路由）

### 1. 健康自检、安全态势、合规评估与 C++20 基准（`7` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/health` | 服务健康状态、版本 `2.0.0`、`7/7` C++20 密码内核加载状态与运行时长 |
| `GET` | `/api/v1/overview/summary` | 态势总览：PQC 就绪分、托管密钥数、风险资产分布、合规进度、审计链状态与近期事件 |
| `POST` | `/api/v1/compliance/assess` | **Mosca `X+Y>Z` HNDL 风险评估** + NIST IR 8547 / CNSA 2.0 / 商密 PQC 达标率、Shor/Grover 威胁矩阵与路线图 |
| `GET` | `/api/v1/system/doctor` | 完整诊断：`7/7` C++20 引擎、NIST/RFC/BIP KAT 自检、KMS 审计链完整性与 `web_dist` 状态 |
| `POST` | `/api/v1/benchmarks/pqc-suite` | 实时运行 C++20 AVX2+OpenMP 密码吞吐基准，对比 ML-KEM/ML-DSA/SLH-DSA/Hybrid 与古典 RSA-2048/ECDSA |
| `GET` | `/metrics` | Prometheus 文本指标导出 |
| `WS` | `/ws/events` | 实时安全审计事件 WebSocket 流 |

### 2. CBOM 密码资产扫描与迁移审计（`7` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/scanner/presets` | 获取内置 Python/Nginx/TLS 代码片段与 PEM 证书审计预设 |
| `POST` | `/api/v1/scanner/scan-snippet` | 扫描源码/配置片段，输出 `file:line`、量子风险等级与 `before -> after` 迁移代码补丁 |
| `POST` | `/api/v1/scanner/scan-workspace` | 扫描授权工作区目录（含严格路径穿越与符号链接逃逸防护 `HTTP 400`） |
| `POST` | `/api/v1/scanner/inspect-cert` | 纯 Python ASN.1 DER 解析 X.509 / RSA / EC / SSH / PQC PEM 证书与迁移建议 |
| `GET` | `/api/v1/scanner/scans` & `/scans/{scan_id}` | 查询历史扫描列表与单次扫描完整明细 |
| `GET` | `/api/v1/scanner/scans/{scan_id}/export` | 导出 **CycloneDX 1.6 CBOM JSON**（`cyclonedx`）、**RFC-4180 CSV**（`csv`）或 **Markdown** 报告 |

### 3. 抗量子 KMS 密钥托管与防篡改审计链（`6` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET / POST` | `/api/v1/kms/keys` | 列出或通过 C++20 内核创建托管密钥（`ML-KEM-512/768/1024`、`ML-DSA-44/65/87`、`SLH-DSA-SHAKE-128f`、`HYBRID-X25519-ML-KEM-768`） |
| `POST` | `/api/v1/kms/keys/{key_id}/rotate` | 版本轮换（保留旧版本用于历史密文解密，新操作使用最新版本） |
| `POST` | `/api/v1/kms/keys/{key_id}/revoke` | 吊销密钥并立即阻断后续签名与加密（`HTTP 400`） |
| `GET` | `/api/v1/kms/audit` | 查询带 `prev_hash` / `entry_hash` 的 SHA-256 哈希链审计日志 |
| `GET` | `/api/v1/kms/audit/verify` | **全链密码学验真**：逐行校验 SHA-256 连续性，数据库篡改任意行精确定位 `broken_at_seq` |

### 4. 混合加密网关、数字签名、TLS 1.3 分析与 3 级 PQC PKI（`9` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `POST` | `/api/v1/gateway/envelope/encrypt` | 实时执行 C++20 `X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM` 混合信封加密 |
| `POST` | `/api/v1/gateway/envelope/decrypt` | 混合信封解密与认证验真（支持 6 字段 1-byte 篡改测试，篡改返回 `HTTP 400` `GCM_AUTH_TAG_MISMATCH`） |
| `POST / POST` | `/api/v1/gateway/sign` & `/verify` | 托管 `ML-DSA-44/65/87` 与 `SLH-DSA` 数字签名与 1-bit 防篡改验签 |
| `POST` | `/api/v1/gateway/tls-handshake` | 实测对比 `X25519`、`X25519MLKEM768`、`X25519MLKEM1024` 的 TLS 1.3 握手字节与微秒延迟 |
| `GET` | `/api/v1/pki/certs` | 获取 3 级抗量子 PKI 证书树（`Root CA [SLH-DSA]` -> `Intermediate CA [ML-DSA-65]` -> `Leaf [ML-DSA-65]`） |
| `POST` | `/api/v1/pki/issue` | 由中间 CA 实时签发终端 Leaf 证书并输出 PEM |
| `POST` | `/api/v1/pki/verify-chain` | 验证完整 3 级证书链签名与 CRL 吊销状态 |
| `POST` | `/api/v1/pki/certs/{cert_id}/revoke` | 吊销证书写入 CRL（吊销中间 CA 将级联阻断所有下级 Leaf 证书验真） |

### 5. v2.0 比特币抗量子实验室（`4` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/bitcoin/status` | 第 7 引擎 `bitcoin_secp256k1_pqc_engine.cpp` 加载状态、`kats_total` / `kats_passed` / `kat_suites`（SHA-256 / SHA256d / RIPEMD-160 / HASH160 / secp256k1 / RFC 6979 ECDSA / BIP-340 / Bech32 / Bech32m / P2QRH），以及 `scheme_comparison`（ECDSA / Schnorr / ML-DSA-44 / ML-DSA-65 / SLH-DSA-128s 的公钥与签名字节、SegWit vBytes、每 4 MWU 区块最大交易数、验签微秒） |
| `POST` | `/api/v1/bitcoin/keygen-addresses` | `{private_key_hex?, pqc_alg}` → 压缩 / x-only 公钥、`HASH160`、PQC 公钥 `SHA3-256` 承诺，及 `P2PK` / `P2PKH` / `P2WPKH` / `P2TR` / `P2QRH` 五格式公钥暴露面矩阵（静态 / 传输攻击、风险等级、迁移建议） |
| `POST` | `/api/v1/bitcoin/audit-utxos` | `{utxos?, qpu_shor_time_sec=420, mempool_congestion_multiplier=1.0}` → 资产组合量子风险汇总、泊松内存池抢跑曲线 $P = e^{-t/(600k)}$ 与逐 UTXO 暴露分级 / 迁移动作（默认 6 个合成 UTXO） |
| `POST` | `/api/v1/bitcoin/hybrid-migrate` | `{utxo_txid, vout, amount_btc, destination_type, tamper_mode}` → BIP-340 Schnorr + ML-DSA-44/65 / SLH-DSA-128s 双签名绑定 `SHA256d` sighash 与 `SHA3-256` 承诺锚；`tamper_mode` 为 `classical_sig` / `pqc_sig` / `sighash` 时返回 HTTP 200 + `overall_verified: false` + `tamper_intercepted: true`；附见证权重、vBytes 与手续费指标 |
