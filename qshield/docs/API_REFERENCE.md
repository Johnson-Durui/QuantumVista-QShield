# 量盾 QShield PQC Enterprise v2.0 (`v2.0.0`) — REST & WebSocket API 规范（`33` 路由）

启动纯软件企业级抗量子密码安全与迁移平台（默认端口 `8788`；运行时自动提供交互式 Swagger UI `/docs` 与 OpenAPI `2.0.0` `/openapi.json`）：

```bash
python -m qshield doctor                   # 核验 7/7 C++20 引擎、NIST/RFC/BIP KAT 与审计链
python -m qshield serve --port 8788
```

本仓库提供 **`33` 个生产路由**（v1.0 的 `29` 个 + v2.0 新增 `4` 个比特币抗量子端点；含 Prometheus `/metrics` 与 WebSocket `/ws/events`）。双旗舰总览另见根目录 [`docs/API_REFERENCE.md`](../../docs/API_REFERENCE.md)。

---

## 1. 健康自检、安全态势总览、合规评估与 C++20 基准（`7` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/health` | 服务健康状态、版本 `2.0.0`、`7/7` C++20 引擎加载状态与运行时长 |
| `GET` | `/api/v1/overview/summary` | 统一态势总览：PQC 就绪评分、托管密钥统计、风险资产分布、合规进度、审计链状态与近期事件 |
| `POST` | `/api/v1/compliance/assess` | **Mosca `X+Y>Z` HNDL 风险评估** + NIST IR 8547 / CNSA 2.0 / 商密 PQC 达标率、威胁矩阵与迁移路线图 |
| `GET` | `/api/v1/system/doctor` | 完整系统诊断：`7/7` C++20 ABI、NIST/RFC/BIP KAT 自检、审计链完整性、数据库与 `web_dist` 状态 |
| `POST` | `/api/v1/benchmarks/pqc-suite` | 实时运行 C++20 AVX2+OpenMP 密码吞吐基准，返回 `ops/s`、微秒延迟与古典 RSA-2048/ECDSA 字节对比 |
| `GET` | `/metrics` | 标准 Prometheus 文本监控指标 |
| `WS` | `/ws/events` | 实时 WebSocket 安全审计事件流（扫描 / KMS 轮换 / 网关验签 / PKI 签发与吊销） |

## 2. CBOM 密码资产扫描与迁移审计（`7` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/scanner/presets` | 获取内置代码片段（Python/Nginx/TLS）与 PEM 证书审计预设 |
| `POST` | `/api/v1/scanner/scan-snippet` | 扫描粘贴的源码/配置，返回精确 `file:line`、严重等级、Shor/Grover 风险说明与 `before -> after` 迁移补丁 |
| `POST` | `/api/v1/scanner/scan-workspace` | 扫描本地授权工作区目录（含严格路径穿越与符号链接逃逸防护 `HTTP 400`） |
| `POST` | `/api/v1/scanner/inspect-cert` | 纯 Python ASN.1 DER 解析真实 X.509 / RSA / EC / SSH / PQC PEM 证书并输出抗量子迁移建议 |
| `GET` | `/api/v1/scanner/scans` | 列出历史 CBOM 扫描任务记录 |
| `GET` | `/api/v1/scanner/scans/{scan_id}` | 获取单次扫描的完整风险发现与统计明细 |
| `GET` | `/api/v1/scanner/scans/{scan_id}/export` | 导出标准 **`?format=cyclonedx`（CycloneDX 1.6 CBOM JSON）**、**`csv`（RFC-4180）** 或 **`markdown`** 迁移报告 |

## 3. 抗量子 KMS 密钥托管与防篡改审计链（`6` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/kms/keys` | 列出所有托管 PQC 密钥及历史版本（空库自动预置 4 把企业密钥） |
| `POST` | `/api/v1/kms/keys` | 通过 C++20 原生内核生成新密钥（`ML-KEM-512/768/1024`、`ML-DSA-44/65/87`、`SLH-DSA-SHAKE-128f`、`HYBRID-X25519-ML-KEM-768`） |
| `POST` | `/api/v1/kms/keys/{key_id}/rotate` | 安全版本轮换（`vN -> vN+1`），保留历史版本用于旧密文解密并写入哈希审计链 |
| `POST` | `/api/v1/kms/keys/{key_id}/revoke` | 吊销密钥并立即阻断后续签名/加密操作 |
| `GET` | `/api/v1/kms/audit` | 查询带 `prev_hash` / `entry_hash` 的 SHA-256 哈希链审计日志 |
| `GET` | `/api/v1/kms/audit/verify` | **全链密码学验真**：逐条校验 SHA-256 哈希链连续性，篡改任意行精确定位 `broken_at_seq` |

## 4. 混合加密网关、数字签名与 TLS 1.3 握手分析（`5` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `POST` | `/api/v1/gateway/envelope/encrypt` | 实时执行 C++20 **`X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM`** 混合信封加密并返回字节分解 |
| `POST` | `/api/v1/gateway/envelope/decrypt` | 混合信封解密与认证检验（支持 `tamper_byte_index` / `tamper_target` 注入，任意 1-bit 篡改返回 **`HTTP 400`** `GCM_AUTH_TAG_MISMATCH`） |
| `POST` | `/api/v1/gateway/sign` | 使用托管 `ML-DSA-44/65/87` 或 `SLH-DSA-SHAKE-128f` 密钥对载荷签名 |
| `POST` | `/api/v1/gateway/verify` | 验证抗量子数字签名（消息或签名任意 1-bit 篡改确定性返回 `valid: false`） |
| `POST` | `/api/v1/gateway/tls-handshake` | 实测对比古典 `X25519`、IETF `X25519MLKEM768` 与 `X25519MLKEM1024` 的 TLS 1.3 握手字节与微秒耗时 |

## 5. 3 级抗量子 PKI 证书体系与 CRL 吊销（`4` 路由）

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/pki/certs` | 获取预置与新签发的 3 级证书树（`Root CA [SLH-DSA]` -> `Intermediate CA [ML-DSA-65]` -> `Leaf [ML-DSA-65]`） |
| `POST` | `/api/v1/pki/issue` | 由中间 CA 实时签发抗量子终端 Leaf 证书并输出 PEM 文本 |
| `POST` | `/api/v1/pki/verify-chain` | 逐级验证完整证书链密码学签名与 CRL 吊销状态 |
| `POST` | `/api/v1/pki/certs/{cert_id}/revoke` | 吊销指定证书写入 CRL（吊销中间 CA 将级联拦截所有下级终端证书验真） |

## 6. v2.0 比特币抗量子实验室（`4` 路由）

由第 7 个零依赖 C++20 引擎 `cpp_core/bitcoin_secp256k1_pqc_engine.cpp` 与 Python 包 `qshield/bitcoin/` 驱动。

| 方法 | 端点 | 说明 |
| :---: | :--- | :--- |
| `GET` | `/api/v1/bitcoin/status` | 引擎加载状态与 KAT 套件（SHA-256 / SHA256d / RIPEMD-160 / HASH160 / secp256k1 / RFC 6979 ECDSA / BIP-340 Schnorr / Bech32 / Bech32m / P2QRH 混合见证）：`{engine_loaded, engine_name, kats_total, kats_passed, all_passed, kat_suites:[{suite,passed,detail}], scheme_comparison:[{scheme,standard,pubkey_bytes,sig_bytes,segwit_vbytes,max_tx_per_4mb_block,quantum_safe,verify_us}]}` |
| `POST` | `/api/v1/bitcoin/keygen-addresses` | `{private_key_hex?: str\|null, pqc_alg: "ML-DSA-65"\|"ML-DSA-44"\|"SLH-DSA-128s"}` → 原生 C++20 推导压缩 / x-only 公钥、`HASH160`、PQC 公钥 `SHA3-256` 承诺，以及 `P2PK` / `P2PKH` / `P2WPKH` / `P2TR` / `P2QRH` 五种格式的 `{format_id,label,address_or_script,pubkey_exposed_at_rest,at_rest_attack,in_transit_attack,risk_level,recommendation}` |
| `POST` | `/api/v1/bitcoin/audit-utxos` | `{utxos?: list\|null, qpu_shor_time_sec: 420.0, mempool_congestion_multiplier: 1.0}`（默认 6 个合成 UTXO：Satoshi Block #9 `P2PK`、Taproot `bc1p`、重用交易所热钱包 `1...`、重用 `bc1q`、冷存储 `bc1q`、`P2QRH` 金库）→ `{summary:{total_btc,at_rest_vulnerable_btc,mempool_snipe_vulnerable_btc,quantum_safe_btc,portfolio_risk_score,mempool_snipe_probability}, mempool_race_curve:[{shor_runtime_sec,normal_mempool_snipe_prob,congested_mempool_snipe_prob}], findings:[...]}` |
| `POST` | `/api/v1/bitcoin/hybrid-migrate` | `{utxo_txid, vout, amount_btc, destination_type: "P2QRH-ML-DSA-65"\|"P2QRH-ML-DSA-44"\|"P2QRH-SLH-DSA-128s", tamper_mode: "none"\|"classical_sig"\|"pqc_sig"\|"sighash"}` → BIP-340 Schnorr + PQC 双签名同时绑定 `SHA256d` sighash 与 `SHA3-256` commit-reveal 锚：`{migration_id, sighash_sha256d_hex, classical_verified, pqc_verified, overall_verified, tamper_intercepted, error_code, weight_metrics:{legacy_vbytes,hybrid_witness_wu,hybrid_vbytes,fee_sats_at_10_sat_vb,sign_time_ms,verify_time_ms}, ...}`；`tamper_mode != "none"` 时返回 HTTP 200 + `overall_verified: false` + `tamper_intercepted: true` |

> [!IMPORTANT]
> 防御性用途：所有密钥均为临时或确定性测试数据，UTXO 为合成样例，系统不连接比特币网络、不广播交易。请勿提交生产私钥。详见根目录 [`SECURITY.md`](../../SECURITY.md) 与白皮书 [`docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md`](../../docs/BITCOIN_QUANTUM_CRYPTANALYSIS_AND_PQC_MIGRATION.md)。
