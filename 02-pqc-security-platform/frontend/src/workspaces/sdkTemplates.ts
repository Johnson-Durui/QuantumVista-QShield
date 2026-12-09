export const PYTHON_SDK_SNIPPET = `import httpx

BASE = "http://127.0.0.1:8788"

with httpx.Client(base_url=BASE, timeout=15.0) as client:
    # 1. 对业务配置执行 CBOM 抗量子扫描
    scan = client.post("/api/v1/scanner/scan-snippet", json={
        "filename": "nginx-edge.conf",
        "content": "ssl_protocols TLSv1.2; ssl_ciphers ECDHE-RSA-AES128-GCM-SHA256;",
    }).json()
    print("HNDL Risk:", scan["hndl_risk_score"], "Findings:", scan["summary"])

    # 2. X25519 + ML-KEM-768 + AES-256-GCM 生产级混合信封加密
    enc = client.post("/api/v1/gateway/envelope/encrypt", json={
        "plaintext": '{"order_id":"QS-2026-001","amount":500000}',
        "aad": "tenant=bank-core",
    }).json()

    # 3. 验证正常解密
    dec = client.post("/api/v1/gateway/envelope/decrypt", json={
        "key_id": enc["key_id"],
        "key_version": enc["key_version"],
        "aad": enc["aad"],
        "envelope": enc["envelope"],
    }).json()
    assert dec["authenticated"] is True
`;

export const CURL_REST_SNIPPET = `# 1. 核验 C++20 七引擎状态与 NIST KAT 自检
curl -s http://127.0.0.1:8788/api/v1/system/doctor

# 1b. 比特币 secp256k1 / BIP-340 引擎 KAT 与签名方案容量对比
curl -s http://127.0.0.1:8788/api/v1/bitcoin/status

# 1c. UTXO 资产组合量子暴露面审计 (默认 6 UTXO 预置组合)
curl -s -X POST http://127.0.0.1:8788/api/v1/bitcoin/audit-utxos \\
  -H "Content-Type: application/json" \\
  -d '{"qpu_shor_time_sec":420,"mempool_congestion_multiplier":1.0}'

# 2. 扫描代码库并导出 CycloneDX 1.6 CBOM
SCAN_ID=$(curl -s -X POST http://127.0.0.1:8788/api/v1/scanner/scan-workspace \\
  -H "Content-Type: application/json" \\
  -d '{"target_subdir":"qshield","max_files":100}' | jq -r '.scan_id')
curl -s "http://127.0.0.1:8788/api/v1/scanner/scans/\${SCAN_ID}/export?format=cyclonedx" -o cbom.json

# 3. 核验 KMS SHA-256 防篡改审计链
curl -s http://127.0.0.1:8788/api/v1/kms/audit/verify
`;

export const CLI_USAGE_SNIPPET = `# 启动量盾 QShield PQC Enterprise v2.0 安全控制台 (:8788)
python -m qshield serve --port 8788

# 运行 7/7 C++20 引擎自检与 NIST / BIP-340 KAT 向量验证
python -m qshield doctor

# 扫描本地工程目录并输出标准 CycloneDX 1.6 CBOM JSON
python -m qshield scan ./qshield --out ./qshield-cbom.json

# 运行全套 AVX2+OpenMP 抗量子算法吞吐基准压测
python -m qshield bench
`;
