import{q as C,j as s}from"./index-CwfvcAjE.js";import{r as n,C as f,v as g,g as R,t as F,G as O,x as w}from"./vendor-icons-rLeA2dpQ.js";import{C as $}from"./DiffCodeBlock-BVRb02n-.js";import{a as D,r as H}from"./VisualCharts-ZK7o3LTS.js";import{B as K}from"./PerformanceCharts-BpUlkVjJ.js";import"./vendor-react-siHN6OVG.js";const X=`import httpx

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
`,G=`# 1. 核验 C++20 七引擎状态与 NIST KAT 自检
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
`,Q=`# 启动量盾 QShield PQC Enterprise v2.0 安全控制台 (:8788)
python -m qshield serve --port 8788

# 运行 7/7 C++20 引擎自检与 NIST / BIP-340 KAT 向量验证
python -m qshield doctor

# 扫描本地工程目录并输出标准 CycloneDX 1.6 CBOM JSON
python -m qshield scan ./qshield --out ./qshield-cbom.json

# 运行全套 AVX2+OpenMP 抗量子算法吞吐基准压测
python -m qshield bench
`;function A(a){return a<=0?"不可行":a>=1e6?`${(a/1e6).toFixed(2)}M`:a>=1e3?`${(a/1e3).toFixed(1)}K`:String(a)}function U(a){return a<=0?"宇宙年龄级":a>=8760?`${(a/8760).toFixed(1)} 年`:a>=24?`${(a/24).toFixed(1)} 天`:`${a.toFixed(1)} 小时`}const es=({doctor:a,onRefreshDoctor:k})=>{var y,q,v,_,N,S,b;const[i,M]=n.useState(null),[h,T]=n.useState(25),[m,E]=n.useState(!0),[r,p]=n.useState(!1),[d,P]=n.useState([]),[c,I]=n.useState("ALL"),[l,o]=n.useState("python"),[x,u]=n.useState(null);n.useEffect(()=>{let e=!0;return(async()=>{try{const t=await C.assessCompliance({data_shelf_life_years:7,migration_years:3,crqc_horizon_years:8});e&&P(t.threat_matrix||[])}catch{}})(),()=>{e=!1}},[]);const j=async()=>{p(!0),u(null);try{const e=await C.runPqcBenchmarks({iterations:h,include_slh_dsa:m});M(e)}catch(e){u(e instanceof Error?e.message:"C++20 吞吐基准运行失败")}finally{p(!1)}},L=n.useMemo(()=>c==="ALL"?d:d.filter(e=>{const t=(e.family||"").toUpperCase();return c==="ASYMMETRIC"?t.includes("RSA")||t.includes("ECC")||t.includes("ASYM"):c==="SYMMETRIC"?t.includes("SYM")||t.includes("HASH"):t.includes("PQC")||t.includes("LATTICE")||e.risk_level==="SAFE"}),[d,c]),B=((y=a==null?void 0:a.native_core)==null?void 0:y.engines)||[],z=(a==null?void 0:a.kat_self_tests)||[];return s.jsxs("div",{className:"qs-container",children:[s.jsxs("div",{className:"qs-page-head",children:[s.jsxs("div",{children:[s.jsx("h1",{className:"qs-page-title",children:"C++20 密码内核、威胁估算与 SDK"}),s.jsx("p",{className:"qs-page-desc",children:"7/7 零依赖 C++20 抗量子引擎健康矩阵 (含 secp256k1 / BIP-340 比特币引擎)、NIST/RFC/BIP KAT 向量自检、AVX2+OpenMP 吞吐基准与 Shor/Grover 量子破译估算"})]}),s.jsxs("div",{className:"qs-row",children:[s.jsxs("button",{type:"button",className:"qs-btn",onClick:k,children:[s.jsx(f,{size:13}),"重新自检内核"]}),s.jsxs("button",{type:"button",className:"qs-btn primary",onClick:j,disabled:r,children:[s.jsx(g,{size:13}),r?"基准压测中...":"运行 AVX2+OpenMP 吞吐基准"]})]})]}),x&&s.jsxs("div",{className:"qs-banner critical",children:[s.jsx(R,{size:15,style:{flexShrink:0}}),s.jsx("span",{children:x})]}),s.jsxs("section",{className:"qs-card",children:[s.jsxs("div",{className:"qs-card-head",children:[s.jsxs("div",{className:"qs-col",style:{gap:2},children:[s.jsxs("span",{className:"qs-card-title",children:[s.jsx(f,{size:15,style:{color:"var(--accent)"}}),"C++20 密码引擎健康矩阵 (",((q=a==null?void 0:a.native_core)==null?void 0:q.engines_ready)??0,"/",((v=a==null?void 0:a.native_core)==null?void 0:v.engines_total)??7,")"]}),s.jsxs("span",{className:"qs-card-subtitle qs-mono",children:["版本 ",((_=a==null?void 0:a.native_core)==null?void 0:_.version)||"2.0.0"," | AVX2:"," ",(N=a==null?void 0:a.native_core)!=null&&N.avx2?"启用":"否"," | FMA:"," ",(S=a==null?void 0:a.native_core)!=null&&S.fma?"启用":"否"," | OpenMP:"," ",(b=a==null?void 0:a.native_core)!=null&&b.openmp?`${a.native_core.threads} 线程`:"关闭"]})]}),s.jsx("div",{className:"qs-row",children:z.map(e=>s.jsxs("span",{className:`qs-pill ${e.passed?"safe":"critical"}`,title:e.detail,children:[s.jsx(F,{size:11}),e.name]},e.name))})]}),s.jsx("div",{className:"qs-kpi-grid-3",children:B.map(e=>s.jsxs("div",{className:"qs-card-elevated qs-col",style:{gap:6},children:[s.jsxs("div",{className:"qs-between",children:[s.jsx("span",{style:{fontWeight:600,fontSize:12.5},children:e.name}),s.jsx("span",{className:`qs-pill ${e.ready&&e.self_test_passed?"safe":"high"}`,children:e.ready?"就绪":"降级"})]}),s.jsx("div",{className:"qs-mono",style:{fontSize:11,color:"var(--accent)"},children:e.standard}),s.jsx("div",{style:{fontSize:11.5,color:"var(--text-secondary)"},children:e.detail})]},e.id))})]}),s.jsxs("section",{className:"qs-card",children:[s.jsxs("div",{className:"qs-card-head",children:[s.jsxs("span",{className:"qs-card-title",children:[s.jsx(O,{size:15,style:{color:"var(--teal)"}}),"实时 AVX2+OpenMP 吞吐基准与字节开销对比"]}),s.jsxs("div",{className:"qs-row",children:[s.jsxs("label",{className:"qs-row",style:{gap:6,fontSize:11.5},children:[s.jsx("span",{style:{color:"var(--text-secondary)"},children:"迭代次数"}),s.jsx("input",{type:"number",className:"qs-input qs-mono",style:{width:72},min:10,max:200,value:h,onChange:e=>T(Math.max(10,Number(e.target.value)||25))})]}),s.jsxs("label",{className:"qs-row",style:{gap:6,fontSize:11.5,cursor:"pointer"},children:[s.jsx("input",{type:"checkbox",checked:m,onChange:e=>E(e.target.checked)}),s.jsx("span",{children:"包含 SLH-DSA"})]}),s.jsxs("button",{type:"button",className:"qs-btn primary sm",onClick:j,disabled:r,children:[s.jsx(g,{size:12}),r?"执行中...":"立即压测"]})]})]}),i?s.jsxs("div",{className:"qs-col",style:{gap:12},children:[s.jsxs("div",{className:"qs-mono",style:{fontSize:11.5,color:"var(--text-secondary)"},children:["引擎 ",i.engine_version," | 指令集 ",i.simd_isa," | 线程数 ",i.threads," | 基准总耗时 ",i.total_elapsed_ms.toFixed(1)," ms"]}),s.jsx(K,{results:i.results}),s.jsx("div",{className:"qs-table-wrap",children:s.jsxs("table",{className:"qs-table",children:[s.jsx("thead",{children:s.jsxs("tr",{children:[s.jsx("th",{children:"算法"}),s.jsx("th",{children:"NIST 等级"}),s.jsx("th",{children:"KeyGen (μs)"}),s.jsx("th",{children:"核心操作 1 (μs)"}),s.jsx("th",{children:"核心操作 2 (μs)"}),s.jsx("th",{children:"吞吐量 (ops/s)"}),s.jsx("th",{children:"公钥 / 私钥 / 载荷 (Bytes)"})]})}),s.jsx("tbody",{children:i.results.map(e=>s.jsxs("tr",{children:[s.jsx("td",{className:"qs-mono",style:{fontWeight:600},children:e.algorithm}),s.jsxs("td",{className:"qs-mono",children:["L",e.nist_level]}),s.jsx("td",{className:"qs-mono",children:e.keygen_us.toFixed(1)}),s.jsxs("td",{className:"qs-mono",children:[e.op1_name,": ",e.op1_us.toFixed(1)]}),s.jsxs("td",{className:"qs-mono",children:[e.op2_name,": ",e.op2_us.toFixed(1)]}),s.jsx("td",{className:"qs-mono",style:{color:"var(--accent)",fontWeight:600},children:Math.round(e.ops_per_sec).toLocaleString()}),s.jsxs("td",{className:"qs-mono",children:[e.pk_bytes," / ",e.sk_bytes," / ",e.ct_or_sig_bytes]})]},e.algorithm))})]})})]}):s.jsx("div",{className:"qs-card-elevated",style:{color:"var(--text-muted)",fontSize:12},children:"点击「运行 AVX2+OpenMP 吞吐基准」实时调用 C++20 密码内核测算 ML-KEM-512/768/1024、ML-DSA-44/65/87、SLH-DSA 与混合信封的 ops/s 与微秒延迟。"})]}),s.jsxs("section",{className:"qs-card",children:[s.jsxs("div",{className:"qs-card-head",children:[s.jsx("span",{className:"qs-card-title",children:"Shor / Grover 量子破译资源估算矩阵"}),s.jsx("div",{className:"qs-tabs",children:[["ALL","全部"],["ASYMMETRIC","非对称 (RSA/ECC)"],["SYMMETRIC","对称/哈希"],["PQC","抗量子 PQC"]].map(([e,t])=>s.jsx("button",{type:"button",className:`qs-tab ${c===e?"active":""}`,onClick:()=>I(e),children:t},e))})]}),s.jsx("div",{className:"qs-table-wrap",children:s.jsxs("table",{className:"qs-table",children:[s.jsx("thead",{children:s.jsxs("tr",{children:[s.jsx("th",{children:"算法"}),s.jsx("th",{children:"量子攻击向量"}),s.jsx("th",{children:"经典 / 抗量子安全位"}),s.jsx("th",{children:"逻辑 / 物理比特需求"}),s.jsx("th",{children:"预估破译耗时"}),s.jsx("th",{children:"风险 / 替代建议"})]})}),s.jsx("tbody",{children:L.map(e=>s.jsxs("tr",{children:[s.jsx("td",{className:"qs-mono",style:{fontWeight:600},children:e.algorithm}),s.jsx("td",{className:"qs-mono",style:{fontSize:11},children:e.quantum_attack}),s.jsxs("td",{className:"qs-mono",children:[e.classical_bits," / ",e.post_quantum_bits," bit"]}),s.jsxs("td",{className:"qs-mono",children:[A(e.logical_qubits)," / ",A(e.physical_qubits)]}),s.jsx("td",{className:"qs-mono",children:U(e.estimated_break_hours)}),s.jsxs("td",{children:[s.jsx("span",{className:`qs-pill ${H(e.risk_level)}`,children:D(e.risk_level)})," ",s.jsx("span",{className:"qs-mono",style:{fontSize:11,color:"var(--text-secondary)"},children:e.replacement})]})]},e.algorithm))})]})})]}),s.jsxs("section",{className:"qs-card",children:[s.jsxs("div",{className:"qs-card-head",children:[s.jsxs("span",{className:"qs-card-title",children:[s.jsx(w,{size:15,style:{color:"var(--accent)"}}),"SDK 与 CLI 集成代码生成器"]}),s.jsxs("div",{className:"qs-tabs",children:[s.jsx("button",{type:"button",className:`qs-tab ${l==="python"?"active":""}`,onClick:()=>o("python"),children:"Python SDK"}),s.jsx("button",{type:"button",className:`qs-tab ${l==="curl"?"active":""}`,onClick:()=>o("curl"),children:"cURL REST"}),s.jsx("button",{type:"button",className:`qs-tab ${l==="cli"?"active":""}`,onClick:()=>o("cli"),children:"qshield CLI"})]})]}),s.jsx($,{title:l==="python"?"Python httpx 集成示例 (CBOM 扫描 + 混合信封加解密)":l==="curl"?"cURL REST API 快速调用示例":"qshield 命令行工具常用指令",code:l==="python"?X:l==="curl"?G:Q,maxHeight:340})]})]})};export{es as DiagnosticsWorkspace};
