# QuantumVista Studio v9.0 (`v9.0.0`) — REST & WebSocket 接口规范

启动纯软件企业级量子仿真、编译与优化服务（支持 SQLite WAL / MySQL 8.0 / Redis 7 / Prometheus）：

```bash
python -m quantumvista doctor                      # 核验 26/26 C++20 符号、5 引擎仿真织物与 web_dist
python -m quantumvista serve --host 127.0.0.1 --port 8765
```

运行时自动提供交互式 Swagger UI（`http://127.0.0.1:8765/docs`）与 OpenAPI `9.0.0` Schema（`/openapi.json`）。本仓库提供 **`56` 个规范端点**（v8.0 的 `52` 个 + v9.0 新增 `4` 个量子密码分析端点；含 `/api/health` 兼容别名共 **`57` 路由**）。双旗舰完整 `89` 规范端点总览见根目录 [`docs/API_REFERENCE.md`](../../docs/API_REFERENCE.md)，理论推导见 [`docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](../../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)。

---

## 一、核心平台网关、多租户 RBAC、噪声模型与系统诊断（`14` 规范路由）
- `GET /api/v1/health` *（别名 `GET /api/health`）* — 服务就绪状态、数据库引擎与 `26`-引擎 C++20 AVX2/FMA/OpenMP 原生核心状态
- `GET /api/v1/system/doctor` — **v9.0 纯软件系统诊断**：`26/26` 导出 C++20 符号矩阵、`pure_software_mode: true`、`simulator_fabric`（24Q 态矢 / 2048Q 稳定子 / 96Q MPS / 10Q Kraus DM / 24Q MPO）、20 核基准与缓存/数据库/限流遥测
- `GET /api/v1/cloud/metrics` & `GET /metrics` — JSON 运行指标与标准 Prometheus 文本导出
- `GET / POST /api/v1/auth/keys` & `GET /api/v1/audit` — 多租户 `X-API-Key` RBAC（`admin / researcher / viewer`）、TokenBucket 限流与审计日志
- `GET /api/v1/backends` & `GET /api/v1/backends/{backend_id}` — 目标仿真架构列表（`wukong_12q_grid`、`heron_12q_heavyhex`、`aria_10q_iontrap`）
- `GET /api/v1/backends/topology` & `GET /api/v1/backends/{backend_id}/calibration` — 仿真耦合拓扑图、边保真度与单比特噪声参数快照
- `POST /api/v1/calibrate` & `GET /api/v1/calibrations` — 仿真噪声基线校准快照更新与查询
- `POST /api/v1/benchmarks/qv` — 整机 Quantum Volume（`QV`）重输出基准测试

## 二、持久化工作区、交互式编译器、多框架互转、三路噪声对比与 Runtime V2（`22` 规范路由）
- `GET / POST /api/v1/workspaces/circuits` — 查询/新建持久化 OpenQASM 2.0/3.0 线路（空库自动预置 4 套工程模板，严格校验 ASCII `->`）
- `GET / PUT / DELETE /api/v1/workspaces/circuits/{circuit_id}` — 线路读取、更新与删除
- `POST /api/v1/workspaces/quick-benchmark` — 一键同步运行 2 条基准线路，预热编译 LRU 缓存并广播 `/ws/jobs`
- `POST /api/v1/simulator/compare-noise` — **v8.0 三路噪声与 ZNE 保真度对比**：接收自定义 `t1_us`、`t2_us`、`gate_1q_error`、`gate_2q_error`、`readout_error` 与 `enable_zne`，实时并行对比 **理想 C++20 态矢 vs 自定义 Kraus 含噪密度矩阵 vs 酉门折叠 ZNE（1x/3x/5x）**，返回概率分布、TVD、Hellinger 保真度与误差压制倍数
- `POST /api/v1/compiler/convert` — **v8.0 多框架源码互转**：支持 `OpenQASM 2.0` 一键转译为可执行 `openqasm3`、`qiskit`、`cirq`、`pennylane` 代码及结构化 IR JSON，并附精确态矢等价性验证（`equivalence_fidelity = 1.0`）
- `POST /api/v1/compile` & `POST /api/v1/compiler/inspect` — 7-Pass SABRE `O0–O3` + 可选 ZX-Calculus 图形化重写管线观测器（逐 Pass 门数/深度分析、O0–O3 矩阵与态矢预览）
- `POST /api/v1/runtime/batch-execute` — **Batch Primitives Runtime V2（Sampler & Estimator PUBs）**：SHA-256 编译去重缓存、三引擎 C++20 异构自动路由与微秒级追踪
- `GET /api/v1/qasm3/demo` & `POST /api/v1/qasm3/simulate` — OpenQASM 3.0 动态前馈控制流（`U3/for/if-else/gate/delay`）仿真
- `POST /api/v1/interop/convert` — 底层多生态 IR 双向转换
- `POST / GET /api/v1/jobs`、`GET /api/v1/jobs/{job_id}`、`POST /api/v1/jobs/{job_id}/replay`、`GET /api/v1/jobs/{job_id}/export?format=json|csv`、`WS /ws/jobs` — 作业调度、重放、RFC-4180 CSV/JSON 导出与 WebSocket 推流
- `POST /api/v1/bridge/dispatch` & `POST /api/v1/hardware/dispatch-qcontrol` — 兼容保留的独立脉冲调度综合与安全校验端点（纯软件独立运行）

## 三、真实业务数据求解器（CSV/JSON）、FTQC 纠错与 47/50 专业量子求解器（`16` 规范路由）
- `POST /api/v1/solvers/business/portfolio` — **v8.0 投资组合真实数据求解**：导入资产收益/波动率 CSV 或 JSON，运行 Markowitz QUBO/QAOA 与精确解对比，返回权重、夏普比率、有效前沿及可下载 CSV
- `POST /api/v1/solvers/business/routing` — **v8.0 物流路径 VRP 真实数据求解**：导入站点 `(id,x,y,demand)` CSV 或 JSON，运行 CVaR-QAOA 路由求解并返回 2D 路径坐标与里程节省率
- `POST /api/v1/solvers/business/maxcut` — **v8.0 加权图 MaxCut 真实数据求解**：导入边表 `(u,v,weight)` CSV 或 JSON，运行多深度 QAOA MaxCut 并返回二分节点坐标、割值与近似比
- `POST /api/v1/benchmark/cpp-sim` — 实时 20 核基准：SoA 态矢 + 位压缩稳定子 + Jacobi-SVD MPS
- `POST /api/v1/qec/evaluate` · `/surface-code` · `/surface-threshold` · `/spacetime` · `/circuit-level-sweep` · `/qldpc` — 6 大容错量子纠错家族与 Stim `.dem` 导出
- `GET /api/v1/solvers/catalog` — 默认返回 **4 大纯计算领域（`47` 求解器）**：`chemistry`（`7`）、`optimization`（`10`）、`many_body`（`11`）、`mitigation`（`19`）；传入 `?include_legacy=true` 可查询全部 `50` 模式
- `POST /api/v1/algorithms/advanced` — 统一调度全部量子物理、化学、优化与容错纠错算法引擎
- `POST /api/v1/security/pqc` · `/hybrid-qkd-pqc` · `/qkms` · `GET /api/v1/security/keys` — 历史向后兼容安全仿真接口（独立企业级 PQC 安全平台见 `02-pqc-security-platform/`）

## 四、v9.0 量子密码分析与比特币 FTQC 实验室（`4` 规范路由 · 无需 `X-API-Key`）

由第 26 个 C++20 引擎 `cpp_core/shor_ecdlp_grover_engine.cpp`（`qv_shor_ecdlp_statevector` / `qv_grover_pow_preimage` / `qv_ftqc_bitcoin_resource_estimate`）经 `quantumvista/verticals/shor_ecdlp_bitcoin.py` 暴露。与 `/api/v1/pure-software/*` 相同，这 4 个端点为公开只读计算端点，工作台可直接调用。

- `GET /api/v1/cryptanalysis/presets` — 返回玩具素域椭圆曲线预设列表（`secp256k1_fp11`、`secp256k1_fp13`、`secp256k1_fp17`、`cyclic_z8_fp7` 等）、Grover 默认参数与 FTQC 架构说明。

> [!IMPORTANT]
> 防御性与教学用途：Shor 仿真仅支持玩具级素域曲线（`3 ≤ m ≤ 5`，`2m` 控制比特 + 点寄存器），不可能攻击真实 256-bit `secp256k1` 密钥。详见根目录 [`SECURITY.md`](../../SECURITY.md)。

### 4.1 `POST /api/v1/cryptanalysis/ecdlp-shor` — Shor 椭圆曲线离散对数精确态矢仿真

请求体（全部可选，默认即比特币 `secp256k1` 同族玩具曲线 $y^2 \equiv x^3 + 7 \pmod{11}$）：

| 字段 | 类型 | 默认 | 说明 |
| :--- | :---: | :---: | :--- |
| `preset_id` | `str \| null` | `null` | 预置曲线 ID（覆盖下列曲线参数） |
| `p`, `a`, `b` | `int` | `11, 0, 7` | 曲线 $y^2 \equiv x^3 + ax + b \pmod p$（必须非奇异） |
| `gx`, `gy` | `int` | `7, 8` | 生成元 $G$（在 $p=11$ 上阶 $r = 12$） |
| `secret_d` | `int` | `5` | 待恢复私钥 $d$，公钥 $Q = dG$ |
| `register_bits` | `int` | `4` | 每个标量寄存器比特数 $m$（`3..5`） |
| `noise_prob` | `float` | `0.0` | 退极化 / 相位噪声概率 |
| `shots` | `int` | `1024` | 采样次数 |

响应：`{engine, curve:{p,a,b,equation,group_order,subgroup_order_r,generator,public_key_Q,curve_points}, quantum_circuit:{register_bits_m,total_qubits,hilbert_dim,noise_prob}, qft2d_heatmap, top_peaks:[{j1,j2,probability,candidate_d,valid_key}], secret_d, recovered_d, verified, success_probability, elapsed_ms}`。

算法：C++20 内核仅接收公钥 $Q = (q_x, q_y)$（不接收 `secret_d`），制备 $\sum_{x_1,x_2}|x_1,x_2\rangle|x_2 G - x_1 Q\rangle$ → 对两个标量寄存器做 $\text{QFT}_{2^m}^\dagger \otimes \text{QFT}_{2^m}^\dagger$ → 峰值 $(j_1,j_2)$ 经 $k_i = \lfloor r j_i / 2^m \rceil \bmod r$ 取整后满足脊线方程 $j_1 + d \cdot j_2 \equiv 0 \pmod r$（即 $k_1 + d\,k_2 \equiv 0 \pmod r$），由扩展欧几里得求模逆解出 $d = -k_1 k_2^{-1} \bmod r$ 并确定性校验 $d_{\text{rec}}G = Q$。

### 4.2 `POST /api/v1/cryptanalysis/grover-pow` — Grover 比特币 PoW 哈希前像振幅放大

请求：`{n_qubits=12 (4..16), difficulty_zero_bits=8, header_seed=20261209, max_iterations=28}`。
响应：`{engine, n_qubits, search_space_N, difficulty_zero_bits, matching_solutions_M, optimal_iterations, classical_single_try_prob, quantum_peak_prob, quadratic_speedup_factor, trajectory:[{iteration,target_probability,classical_cumulative_prob}], winning_nonces:[{nonce,nonce_hex,digest_bits,probability}], elapsed_ms}`。
精确 $2^n$ 态矢演化 $(2|s\rangle\langle s| - I)O_f$，轨迹满足 $P(k) = \sin^2((2k+1)\theta)$，$\sin^2\theta = M/N$，最优 $k^* = \lfloor \frac{\pi}{4}\sqrt{N/M} \rfloor$。

### 4.3 `POST /api/v1/cryptanalysis/ftqc-bitcoin-resources` — 256-bit `secp256k1` 容错量子资源估算

请求：`{physical_error_rate=0.0005, cycle_time_ns=400.0, target_logical_failure=0.05}`。
响应：`{bitcoin_mempool_window_sec:600.0, congestion_window_sec:3600.0, architectures:[{arch_id,arch_name,code_distance_d,logical_qubits,toffoli_gates,t_factories,physical_qubits,break_time_sec,break_time_hours,breaks_static_p2pk_p2tr,breaks_mempool_600s,breaks_congestion_3600s}], targets_comparison:[{target,algorithm,classical_security_bits,quantum_security_bits,logical_qubits,physical_qubits_surface,physical_qubits_qldpc,estimated_runtime_sec,threat_level}], timeline_curve:[{physical_error_rate,surface_qubits,qldpc_qubits,surface_break_sec,qldpc_break_sec}]}`。
四种 QEC 架构：`surface_2d`、`xzzx_biased`、`litinski_active_volume`、`ibm_gross_qldpc`；比较目标涵盖 `secp256k1`、RSA-2048/4096、Grover `SHA-256d` / `HASH160`、ML-KEM-768、ML-DSA-65、SLH-DSA-128s。所有输出为参数化工程模型（[Model]），不是对任何真实硬件的预测。
