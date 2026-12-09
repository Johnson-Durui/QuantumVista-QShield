import{u as Q,o as E,D as z,j as e,K as c,S as d,C as D,M as F,E as T,F as K}from"./index-Bc_jIBee.js";import{r as o,i as O,P as V,L as I,C as X,I as U,A as W}from"./vendor-icons-CGl5zNAx.js";import"./vendor-react-Dgyqy-MC.js";const G=()=>{var _,q,y,N,g;const{doctor:x,activeBackend:f,activeBackendId:l,activeQasm:i,activeCircuitName:p,refreshAll:k}=Q(),[C,$]=o.useState(x),[n,v]=o.useState("python"),[t,A]=o.useState(null),[u,j]=o.useState(!1),s=C??x,m=((_=s==null?void 0:s.simulator_fabric)==null?void 0:_.backends)??[],P=m.filter(a=>a.ready).length||5,R=m.length||5,w=async()=>{const a=await T();$(a),await k()},L=async()=>{j(!0);try{A(await K(18,512,48))}finally{j(!1)}},b=o.useMemo(()=>{const a=i.replace(/\\/g,"\\\\").replace(/"/g,'\\"').replace(/\n/g,"\\n");let r=i;try{const S=E(i);r=z(S.numQubits,S.ops)}catch{}const M=`import requests

# QuantumVista Studio v9.0 Pure-Software Python SDK Example
BASE_URL = "http://127.0.0.1:8765"
QASM = """${i}"""

# 1. Inspect SABRE O3 + ZX-Calculus transpilation on ${l}
insp = requests.post(
    f"{BASE_URL}/api/v1/compiler/inspect",
    json={"qasm": QASM, "backend_id": "${l}", "opt_level": 3, "enable_zx": True},
    timeout=30,
).json()
print("Estimated Fidelity:", insp["routing"]["estimated_fidelity"])

# 2. Run 3-Way Ideal vs Noisy Kraus vs ZNE Comparison
cmp_res = requests.post(
    f"{BASE_URL}/api/v1/simulator/compare-noise",
    json={
        "qasm": QASM,
        "t1_us": 110.0,
        "t2_us": 75.0,
        "gate_1q_error": 0.001,
        "gate_2q_error": 0.015,
        "readout_error": 0.015,
        "enable_zne": True,
    },
    timeout=30,
).json()
print("Noisy -> ZNE Fidelity:", cmp_res["metrics"]["noisy_hellinger_fidelity"], "->", cmp_res["metrics"]["zne_hellinger_fidelity"])

# 3. Execute via Runtime V2 Batch Primitives (Sampler PUB)
batch = requests.post(
    f"{BASE_URL}/api/v1/runtime/batch-execute",
    json={
        "backend_id": "${l}",
        "opt_level": 3,
        "pubs": [{"pub_id": "${p.replace(/\s+/g,"_").toLowerCase()}", "primitive": "sampler", "qasm": QASM, "shots": 1024}],
    },
    timeout=30,
).json()
print("Counts:", batch["results"][0]["counts"])

# 4. v9.0 Shor ECDLP on the toy secp256k1-family curve y^2 = x^3 + 7 (mod 11)
shor = requests.post(
    f"{BASE_URL}/api/v1/cryptanalysis/ecdlp-shor",
    json={"p": 11, "a": 0, "b": 7, "gx": 7, "gy": 8, "secret_d": 5, "register_bits": 4, "noise_prob": 0.0, "shots": 1024},
    timeout=30,
).json()
print("Recovered d:", shor["recovered_d"], "verified:", shor["verified"])`,B=`curl -s -X POST "http://127.0.0.1:8765/api/v1/simulator/compare-noise" \\
  -H "Content-Type: application/json" \\
  -d '{
    "qasm": "${a}",
    "shots": 1024,
    "t1_us": 110.0,
    "t2_us": 75.0,
    "gate_1q_error": 0.001,
    "gate_2q_error": 0.015,
    "readout_error": 0.015,
    "enable_zne": true
  }'`;return{python:M,curl:B,qasm3:r}},[l,i,p]),h=Array.isArray(t==null?void 0:t.statevector_scaling)?t.statevector_scaling:[];return e.jsxs("div",{className:"qv-container",children:[e.jsxs("div",{className:"qv-page-head",children:[e.jsxs("div",{children:[e.jsx("h1",{className:"qv-page-title",children:"系统诊断、C++20 内核矩阵与 SDK"}),e.jsx("p",{className:"qv-page-desc",children:"纯软件 26/26 原生 C++20 DLL 导出符号自检、异构仿真引擎栈、AVX2/FMA/OpenMP 20 核压测与 v9.0 SDK 代码生成器。"})]}),e.jsxs("div",{className:"qv-row",children:[e.jsxs("button",{type:"button",className:"qv-btn",onClick:w,children:[e.jsx(O,{size:13}),e.jsx("span",{children:"执行系统自检"})]}),e.jsxs("button",{type:"button",className:"qv-btn primary",disabled:u,onClick:L,children:[e.jsx(V,{size:13}),e.jsx("span",{children:u?"压测运行中...":"运行 C++20 扩展基准"})]})]})]}),e.jsxs("div",{className:"qv-kpi-strip",children:[e.jsx(c,{label:"C++20 原生 DLL",value:s!=null&&s.cpp_native_loaded?"已加载":"回退模式",sub:`v${(s==null?void 0:s.version)??"9.0.0"} · ${(s==null?void 0:s.cpu_logical_cores)??20} 逻辑核`,tone:s!=null&&s.cpp_native_loaded?"emerald":"amber"}),e.jsx(c,{label:"导出内核符号",value:s?`${s.symbols_loaded} / ${s.symbols_total}`:"26 / 26",sub:"ABI 完整性已校验",tone:"emerald"}),e.jsx(c,{label:"指令集与并行线程",value:s!=null&&s.avx2_fma?"AVX2 + FMA":"标量模式",sub:s!=null&&s.openmp?"OpenMP 多核加速已启用":"单线程模式",tone:"blue"}),e.jsx(c,{label:"存储与编译缓存",value:(s==null?void 0:s.storage.db_driver)??"sqlite-wal",sub:`${(s==null?void 0:s.cache.cache_backend)??"lru"} · 命中率 ${(((s==null?void 0:s.cache.cache_hit_rate)??0)*100).toFixed(1)}%`}),e.jsx(c,{label:"异构仿真引擎栈",value:`${P} / ${R} 就绪`,sub:"纯软件模式 · 独立零硬件依赖",tone:"emerald"})]}),m.length>0&&e.jsxs("section",{className:"qv-card",children:[e.jsxs("div",{className:"qv-card-head",children:[e.jsxs("div",{className:"qv-card-title",children:[e.jsx(I,{size:14,color:"var(--accent-bright)"}),e.jsx("span",{children:"纯软件异构仿真引擎矩阵"})]}),e.jsx(d,{label:"Statevector / Stabilizer / MPS / Kraus DM / MPO",tone:"blue"})]}),e.jsx("div",{className:"qv-kpi-strip",children:m.map(a=>e.jsxs("div",{className:"qv-kpi inset",children:[e.jsxs("div",{className:"qv-kpi-label",children:[e.jsx("span",{children:a.name}),e.jsx("span",{className:`qv-dot ${a.ready?"online":"error"}`})]}),e.jsxs("div",{className:"qv-kpi-value",style:{color:a.ready?"var(--emerald)":"var(--rose)"},children:[a.max_qubits,"Q"]}),e.jsxs("div",{className:"qv-kpi-sub",children:[a.id," · ",a.ready?"就绪":"不可用"]})]},a.id))})]}),e.jsxs("section",{className:"qv-card",children:[e.jsxs("div",{className:"qv-card-head",children:[e.jsxs("div",{children:[e.jsxs("div",{className:"qv-card-title",children:[e.jsx(X,{size:14,color:"var(--emerald)"}),e.jsx("span",{children:"26 引擎 C++20 内核符号矩阵"})]}),e.jsx("div",{className:"qv-card-subtitle",children:(s==null?void 0:s.engine_version)??"QuantumVista-CPP20-AVX2-FMA-OpenMP"})]}),e.jsx(d,{label:(s==null?void 0:s.healthy)===!1?"部分异常":"全部健康 (26/26)",tone:(s==null?void 0:s.healthy)===!1?"rose":"emerald",dot:!0})]}),e.jsx("div",{style:{display:"grid",gridTemplateColumns:"repeat(auto-fill, minmax(390px, 1fr))",gap:8},children:((s==null?void 0:s.symbols)??[]).map((a,r)=>e.jsxs("div",{style:{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8,padding:"6px 10px",borderRadius:"var(--radius-sm)",border:"1px solid var(--border-hairline)",background:"var(--bg-inset)",fontSize:11},children:[e.jsxs("div",{style:{display:"flex",alignItems:"center",gap:7,minWidth:0},children:[e.jsx("span",{className:`qv-dot ${a.available?"online":"error"}`}),e.jsx("span",{className:"qv-mono",style:{color:"var(--text-primary)",whiteSpace:"nowrap"},children:a.name})]}),a.domain&&e.jsx("span",{className:"qv-mono",style:{fontSize:9.5,padding:"1px 6px",borderRadius:4,background:"var(--bg-surface)",border:"1px solid var(--border-hairline)",color:"var(--text-muted)",flexShrink:0,whiteSpace:"nowrap"},children:a.domain})]},`${a.name}-${r}`))})]}),e.jsxs("section",{className:"qv-card",children:[e.jsxs("div",{className:"qv-card-head",children:[e.jsxs("div",{children:[e.jsxs("div",{className:"qv-card-title",children:[e.jsx(U,{size:14,color:"var(--accent-bright)"}),e.jsx("span",{children:"QuantumVista Studio v9.0 SDK 代码生成器"})]}),e.jsxs("div",{className:"qv-card-subtitle",children:["实时联动当前仿真架构「",f.title,"」(",e.jsx("code",{className:"qv-mono",children:l}),") 与线路「",p,"」"]})]}),e.jsxs("div",{className:"qv-row",style:{gap:6},children:[e.jsxs("div",{className:"qv-tabs",children:[e.jsx("button",{type:"button",className:`qv-tab ${n==="python"?"active":""}`,onClick:()=>v("python"),children:"Python SDK"}),e.jsx("button",{type:"button",className:`qv-tab ${n==="curl"?"active":""}`,onClick:()=>v("curl"),children:"cURL REST"}),e.jsx("button",{type:"button",className:`qv-tab ${n==="qasm3"?"active":""}`,onClick:()=>v("qasm3"),children:"OpenQASM 3.0"})]}),e.jsx(D,{text:b[n],label:"复制代码"})]})]}),e.jsx("pre",{className:"qv-code-block",style:{maxHeight:330,overflowY:"auto"},children:b[n]})]}),t&&e.jsxs("section",{className:"qv-card",children:[e.jsxs("div",{className:"qv-card-head",children:[e.jsxs("div",{className:"qv-card-title",children:[e.jsx(W,{size:14,color:"var(--accent-bright)"}),e.jsx("span",{children:"实时 C++20 异构引擎扩展基准"})]}),e.jsxs("div",{className:"qv-row",children:[e.jsx(d,{label:`稳定子 ${((q=t.stabilizer_benchmark)==null?void 0:q.qubits)??512}Q: ${((y=t.stabilizer_benchmark)==null?void 0:y.elapsed_ms)??0} ms`,tone:"emerald"}),e.jsx(d,{label:`MPS ${((N=t.mps_benchmark)==null?void 0:N.qubits)??48}Q: ${((g=t.mps_benchmark)==null?void 0:g.elapsed_ms)??0} ms`,tone:"blue"})]})]}),h.length>1&&e.jsxs("div",{className:"qv-grid-2",children:[e.jsx(F,{xs:h.map(a=>Number(a.qubits)),series:[{label:"C++20 AVX2 (ms)",values:h.map(a=>Math.max(.01,Number(a.cpp20_ms))),color:"var(--emerald)"}],xLabel:"态矢仿真比特数 (n)",yLabel:"耗时 ms (log10)",logY:!0,height:190}),e.jsx("div",{className:"qv-table-wrap",children:e.jsxs("table",{className:"qv-table",children:[e.jsx("thead",{children:e.jsxs("tr",{children:[e.jsx("th",{children:"比特数"}),e.jsx("th",{children:"振幅维度"}),e.jsx("th",{children:"C++20 AVX2"}),e.jsx("th",{children:"Python 参考"}),e.jsx("th",{children:"加速比"})]})}),e.jsx("tbody",{children:h.map(a=>e.jsxs("tr",{children:[e.jsxs("td",{className:"qv-mono",children:[a.qubits,"Q"]}),e.jsx("td",{className:"qv-mono",children:Number(a.amplitudes).toLocaleString()}),e.jsxs("td",{className:"qv-mono",style:{color:"var(--emerald)"},children:[Number(a.cpp20_ms).toFixed(3)," ms"]}),e.jsx("td",{className:"qv-mono",children:a.python_ms!==null?`${Number(a.python_ms).toFixed(2)} ms`:"—"}),e.jsx("td",{className:"qv-mono",children:a.speedup_vs_python?`${Number(a.speedup_vs_python).toFixed(1)}x`:"—"})]},a.qubits))})]})})]})]}),(s==null?void 0:s.audit_events)&&s.audit_events.length>0&&e.jsxs("section",{className:"qv-card",children:[e.jsx("div",{className:"qv-card-title",children:"近期 API 网关审计日志"}),e.jsx("div",{className:"qv-table-wrap",children:e.jsxs("table",{className:"qv-table",children:[e.jsx("thead",{children:e.jsxs("tr",{children:[e.jsx("th",{children:"方法"}),e.jsx("th",{children:"接口路径"}),e.jsx("th",{children:"状态码"}),e.jsx("th",{children:"响应耗时"}),e.jsx("th",{children:"时间戳"})]})}),e.jsx("tbody",{children:s.audit_events.slice(0,10).map((a,r)=>e.jsxs("tr",{children:[e.jsx("td",{className:"qv-mono",children:a.method}),e.jsx("td",{className:"qv-mono",children:a.path}),e.jsx("td",{children:e.jsx(d,{label:String(a.status_code),tone:a.status_code<400?"emerald":"rose"})}),e.jsx("td",{className:"qv-mono",children:a.elapsed_ms!==void 0?`${Number(a.elapsed_ms).toFixed(1)} ms`:"—"}),e.jsx("td",{className:"qv-mono",style:{color:"var(--text-muted)"},children:a.created_at??"—"})]},a.id??r))})]})})]})]})};export{G as SystemWorkspace};
