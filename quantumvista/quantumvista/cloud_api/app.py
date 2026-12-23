"""
QuantumVista Studio v9.0 — Pure-Software Quantum Simulation, Compilation, Cryptanalysis & Optimization FastAPI Gateway
======================================================================================================================

全栈纯软件量子仿真、编译、密码破译与优化工作台 v9.0 核心服务网关：
- FastAPI + Pydantic v2 + SQLAlchemy 2.0 (SQLite WAL / MySQL 8.0) + Redis/LRU 缓存 + 多租户 RBAC 限流
- 26-Engine C++20 AVX2+FMA+OpenMP 异构算力引擎：Shor ECDLP 椭圆曲线破译 / Grover PoW 前像 / FTQC 资源估算 /
  24Q Statevector / 2048Q Bit-Packed Stabilizer / 96Q MPS / 10Q Kraus DM / 24Q Noisy MPO / 32Q TEBD / 16Q 2D Ising / 12Q CD Annealing / 8Q LiH UCCSD / Soft-IQ LLR QEC
- 理想态矢 vs 自定义 Kraus 噪声 vs 酉折叠 ZNE 三路保真度对比 + OpenQASM 3.0 / Qiskit / Cirq / PennyLane 多框架互转
- 真实业务 CSV/JSON 数据导入求解器（投资组合 QUBO/QAOA、物流路径 CVaR-VRP、加权图 MaxCut）
- 持久化量子线路工作区 CRUD + 交互式 SABRE/ZX 编译管线观测器 + 目标架构噪声模型 + Batch Primitives Runtime V2
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..compiler import from_qasm2
from ..dag_compiler import (
    QuantumPassManager,
    run_clifford_t_synthesis_benchmark,
    run_phase_polynomial_t_benchmark,
    run_zx_calculus_benchmark_suite,
)
from ..dag_compiler.compiler_bench import run_compiler_benchmark_matrix
from ..hardware import (
    BACKEND_FLEET,
    DEFAULT_BRIDGE_QASM,
    calibrate_qubit_pipeline,
    dispatch_circuit_to_qcontrolos,
    get_backend,
    is_qcontrolos_bridge_available,
)
from ..interop import (
    SYNDROME_LOOP_QASM3_DEMO,
    TELEPORTATION_QASM3_DEMO,
    convert_quantum_ir,
    simulate_openqasm3,
)
from ..qec import (
    estimate_ftqc_resources,
    evaluate_surface_code_threshold,
    export_stim_detector_error_model,
    run_circuit_level_threshold_sweep,
    run_ftqc_portfolio_comparison,
    run_lattice_surgery_benchmark_suite,
    run_qec_decoder_tournament,
    run_qldpc_bposd_study,
    run_xzzx_biased_noise_benchmark,
    simulate_3d_spacetime_surface_code,
    simulate_circuit_level_surface_code,
    simulate_surface_code_shot,
)
from ..runtime import QuantumJobManager, execute_runtime_batch_pubs
from ..security import (
    analyze_decoy_state_bb84,
    benchmark_mlkem_constant_time_profile,
    compute_qkd_rate_vs_distance,
    estimate_quantum_cryptanalysis_resources,
    run_full_qkms_pipeline,
    run_hybrid_qkd_pqc_session,
    run_mlkem_session_demo,
    run_quantum_repeater_network_simulation,
    sign_quantum_job_receipt,
)
from ..simulators import (
    benchmark_quantum_engines,
    cpp_core_info,
    evaluate_steane_threshold_curve,
    run_shor_9qubit_qec,
    run_steane_7qubit_qec,
)
from ..simulators.cpp_engine import (
    benchmark_mpo_noisy_cpp,
    benchmark_pqc_ntt_cpp,
    run_2d_ising_4x4_phase_transition_cpp,
    run_bosonic_gkp_cat_wigner_cpp,
    run_fermi_hubbard_12q_mott_quench_cpp,
    run_floquet_dtc_12q_cpp,
    run_lih_8q_uccsd_pes_cpp,
    run_magic_state_15to1_and_color_code_cpp,
    run_majorana_topological_braiding_cpp,
    run_pauli_twirling_and_rc_cpp,
    run_photonic_boson_sampling_cpp,
    run_quantum_annealing_cd_12q_cpp,
    run_quantum_gibbs_qbm_cpp,
    run_rydberg_neutral_atom_udmis_cpp,
    run_soft_iq_llr_qec_decoder_cpp,
    run_tebd_32q_lightcone_cpp,
    run_vqa_vqe_adam_cpp,
)
from ..verticals.spin_models import lowest_levels
from ..verticals import (
    analyze_barren_plateau_scaling,
    benchmark_quantum_volume,
    compare_jw_vs_bk_h2,
    compute_h2_dissociation_pes,
    compute_heh_plus_sto3g_scf_and_pes,
    run_adapt_vqe_h2,
    run_classical_shadows_benchmark,
    run_clifford_data_regression_mitigation,
    run_density_matrix_unitary_zne,
    run_error_mitigation_comparison,
    run_hhl_linear_solver,
    run_iqae_european_option_pricing,
    run_linear_xeb_benchmark,
    run_qite_ground_state_cooling,
    run_qpe_eigenphase,
    run_qsvt_hamiltonian_and_matrix_demo,
    run_quantum_walk_and_spatial_search,
    run_shor_suite_15_and_21,
    run_vqd_excited_states_h2,
    solve_quantum_protein_folding_qaoa,
    solve_quantum_qft_spectral_pde_benchmark,
    solve_quantum_warehouse_vrp_cvar_qaoa,
    solve_weighted_maxcut_qaoa,
    train_data_reuploading_vqc,
    estimate_ftqc_bitcoin_cryptanalysis,
    list_ecdlp_curve_presets,
    run_grover_bitcoin_pow_search,
    run_shor_ecdlp_cryptanalysis,
)
from .cache import CacheService, TokenBucketLimiter
from .compiler_inspector import (
    build_backend_topology_calibration,
    build_fleet_topology_payload,
    inspect_compilation_pipeline,
    parse_qasm_circuit,
)
from .diagnostics import (
    build_job_export_csv,
    build_job_export_json,
    build_system_doctor_payload,
)
from .pure_software_v8 import (
    compare_noise_and_zne,
    convert_circuit_framework,
    solve_business_maxcut,
    solve_business_portfolio,
    solve_business_routing,
)
from .schemas import (
    AdvancedAlgorithmRequest,
    ApiKeyCreateRequest,
    BatchRuntimeRequest,
    BridgeDispatchRequest,
    BusinessMaxCutRequest,
    BusinessPortfolioRequest,
    BusinessRoutingRequest,
    CalibrateRequest,
    CompileRequest,
    CompilerConvertRequest,
    CompilerInspectRequest,
    CppSimBenchmarkRequest,
    EcdlpShorRequest,
    FtqcBitcoinResourcesRequest,
    GroverPowRequest,
    HybridQkdPqcRequest,
    IRConvertRequest,
    JobReplayRequest,
    JobSubmitRequest,
    NoiseCompareRequest,
    PqcBenchmarkRequest,
    Qasm3SimulateRequest,
    QControlDispatchRequest,
    QecEvaluateRequest,
    QkmsRequest,
    QuickBenchmarkRequest,
    QvBenchmarkRequest,
    SpacetimeQecRequest,
    SurfaceCodeShotRequest,
    SurfaceThresholdRequest,
    WorkspaceCircuitCreateRequest,
    WorkspaceCircuitUpdateRequest,
)
from .solvers_catalog import get_solvers_catalog
from .storage import DEFAULT_STARTER_CIRCUITS, CloudRepository


class JobEventHub:
    """WebSocket 实时作业状态推送中心."""

    def __init__(self) -> None:
        self._clients: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def broadcast(self, event: Dict[str, Any]) -> None:
        stale: List[WebSocket] = []
        for ws in list(self._clients):
            try:
                await ws.send_json(event)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self._clients.discard(ws)

    @property
    def active_connections(self) -> int:
        return len(self._clients)


def create_cloud_app(
    database_url: Optional[str] = None,
    redis_url: Optional[str] = None,
    require_auth: Optional[bool] = None,
    start_worker: bool = True,
) -> FastAPI:
    db_url = database_url or os.getenv("QV_DATABASE_URL", "sqlite:///./data/quantumvista_cloud.db")
    r_url = redis_url if redis_url is not None else os.getenv("QV_REDIS_URL")
    auth_enforced = require_auth if require_auth is not None else (os.getenv("QV_REQUIRE_AUTH", "0") == "1")

    repo = CloudRepository(database_url=db_url)
    cache = CacheService(redis_url=r_url)
    limiter = TokenBucketLimiter()
    jobs = QuantumJobManager(repo, start_background_worker=start_worker)  # type: ignore[arg-type]
    hub = JobEventHub()
    started_at = time.time()
    req_counter = {
        "total": 0,
        "errors": 0,
        "qasm3_runs": 0,
        "surface_code_runs": 0,
        "pqc_sessions": 0,
        "qcontrol_dispatches": 0,
        "noise_compares": 0,
        "framework_converts": 0,
        "business_solves": 0,
        "cryptanalysis_runs": 0,
    }

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        jobs.shutdown()
        repo.close()

    app = FastAPI(
        title="QuantumVista Studio v9.0 API",
        version=__version__,
        description=(
            "纯软件量子仿真、编译、密码破译与优化工作台 v9.0：26-Engine C++20 AVX2/FMA/OpenMP 异构仿真 "
            "(Shor ECDLP 椭圆曲线破译 / Grover 比特币 PoW 前像 / FTQC 资源估算 / 24Q 态矢 / 2048Q 稳定子 / 96Q MPS / "
            "32Q TEBD / 24Q MPO / 10Q Kraus DM / 8Q LiH UCCSD / Soft-IQ LLR QEC) + "
            "理想/噪声/ZNE 三路对比 + OpenQASM 3.0/Qiskit/Cirq/PennyLane 多框架互转 + 真实业务 CSV/JSON 求解器 + "
            "持久化线路工作区 CRUD + SABRE/ZX 编译管线观测器 + Batch Primitives Runtime V2"
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.repo = repo
    app.state.cache = cache
    app.state.jobs = jobs
    app.state.hub = hub
    app.state.limiter = limiter

    def resolve_tenant(x_api_key: Optional[str] = Header(default=None, alias="X-API-Key")) -> Dict[str, Any]:
        if x_api_key:
            info = repo.verify_api_key(x_api_key)
            if info is None:
                raise HTTPException(status_code=401, detail="Invalid or revoked X-API-Key")
            allowed, remaining = limiter.allow(info["tenant_id"], info["rate_limit_rpm"])
            if not allowed:
                raise HTTPException(status_code=429, detail="Tenant rate limit exceeded")
            return {**info, "rate_remaining": remaining}

        if auth_enforced:
            raise HTTPException(status_code=401, detail="Missing X-API-Key header")

        allowed, remaining = limiter.allow("quantum-lab-demo", 600)
        if not allowed:
            raise HTTPException(status_code=429, detail="Demo rate limit exceeded")
        return {
            "key_id": "key-demo-admin",
            "tenant_id": "quantum-lab-demo",
            "role": "admin",
            "rate_limit_rpm": 600,
            "rate_remaining": remaining,
        }

    app.state.resolve_tenant = resolve_tenant

    @app.middleware("http")
    async def telemetry_and_audit_middleware(request: Request, call_next):
        req_id = f"req-{uuid.uuid4().hex[:10]}"
        t0 = time.perf_counter()
        req_counter["total"] += 1
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if response.status_code >= 400:
            req_counter["errors"] += 1
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        if request.url.path.startswith("/api/v1/") and request.url.path not in ("/api/v1/health", "/api/v1/audit"):
            tenant_hdr = "authenticated" if request.headers.get("X-API-Key") else "quantum-lab-demo"
            try:
                repo.record_audit_event(req_id, tenant_hdr, request.method, request.url.path, response.status_code, elapsed_ms)
            except Exception:
                pass
        return response

    # ----------------------------- Health & Observability -----------------------------
    @app.get("/api/health")
    @app.get("/api/v1/health")
    def health():
        return {
            "status": "ok",
            "platform": "QuantumVista Studio",
            "pure_software_mode": True,
            "version": __version__,
            "framework": "FastAPI + SQLAlchemy 2.0 + C++20 AVX2/OpenMP + WebSocket",
            "uptime_sec": round(time.time() - started_at, 2),
            "cpp20_core": cpp_core_info(),
            "qcontrolos_bridge_connected": is_qcontrolos_bridge_available(),
            "registered_backends": list(BACKEND_FLEET.keys()),
            "storage_metrics": repo.summary_counts(),
            "cache_metrics": cache.metrics(),
            "ws_clients": hub.active_connections,
        }

    @app.get("/api/v1/cloud/metrics")
    def cloud_metrics():
        return {
            "platform": "QuantumVista Studio",
            "pure_software_mode": True,
            "version": __version__,
            "uptime_sec": round(time.time() - started_at, 2),
            "http_requests_total": req_counter["total"],
            "http_errors_total": req_counter["errors"],
            "qasm3_dynamic_runs": req_counter["qasm3_runs"],
            "surface_code_runs": req_counter["surface_code_runs"],
            "pqc_sessions": req_counter["pqc_sessions"],
            "qcontrol_dispatches": req_counter["qcontrol_dispatches"],
            "noise_compares": req_counter["noise_compares"],
            "framework_converts": req_counter["framework_converts"],
            "business_solves": req_counter["business_solves"],
            "cpp20_core": cpp_core_info(),
            "qcontrolos_bridge_connected": is_qcontrolos_bridge_available(),
            "ws_active_connections": hub.active_connections,
            "storage": repo.summary_counts(),
            "cache": cache.metrics(),
            "demo_api_key": repo.DEMO_API_KEY,
        }

    @app.get("/api/v1/system/doctor")
    def system_doctor():
        return build_system_doctor_payload(
            uptime_sec=time.time() - started_at,
            storage_metrics=repo.summary_counts(),
            cache_metrics=cache.metrics(),
            rate_limiter_stats=limiter.stats(),
            http_telemetry=req_counter,
            ws_active_connections=hub.active_connections,
            recent_audit_events=repo.list_audit_events(limit=15),
        )

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus_metrics():
        st = repo.summary_counts()
        cm = cache.metrics()
        lines = [
            "# HELP qv_http_requests_total Total HTTP requests handled by QuantumVista Cloud v4",
            "# TYPE qv_http_requests_total counter",
            f"qv_http_requests_total {req_counter['total']}",
            "# HELP qv_jobs_total Total quantum jobs persisted in database",
            "# TYPE qv_jobs_total gauge",
            f"qv_jobs_total {st['total_jobs']}",
            "# HELP qv_surface_code_runs_total Total 2D/3D Surface Code decoding executions",
            "# TYPE qv_surface_code_runs_total counter",
            f"qv_surface_code_runs_total {req_counter['surface_code_runs']}",
            "# HELP qv_pqc_sessions_total Total NIST FIPS 203/204 & Hybrid QKD-PQC sessions",
            "# TYPE qv_pqc_sessions_total counter",
            f"qv_pqc_sessions_total {req_counter['pqc_sessions']}",
            "# HELP qv_qcontrol_dispatches_total Total Cloud-to-QControlOS FPGA HIL dispatches",
            "# TYPE qv_qcontrol_dispatches_total counter",
            f"qv_qcontrol_dispatches_total {req_counter['qcontrol_dispatches']}",
            "# HELP qv_compile_cache_hit_rate Compilation artifact cache hit ratio",
            "# TYPE qv_compile_cache_hit_rate gauge",
            f"qv_compile_cache_hit_rate {cm['cache_hit_rate']}",
            "# HELP qv_ws_connections Active WebSocket telemetry connections",
            "# TYPE qv_ws_connections gauge",
            f"qv_ws_connections {hub.active_connections}",
        ]
        return "\n".join(lines) + "\n"

    # ----------------------------- Multi-Tenant Auth & Audit -----------------------------
    @app.get("/api/v1/auth/keys")
    def list_keys(tenant: Dict[str, Any] = Depends(resolve_tenant)):
        return {"current_tenant": tenant["tenant_id"], "keys": repo.list_api_keys()}

    @app.post("/api/v1/auth/keys", status_code=201)
    def issue_key(req: ApiKeyCreateRequest, tenant: Dict[str, Any] = Depends(resolve_tenant)):
        if tenant["role"] != "admin":
            raise HTTPException(status_code=403, detail="Only admin API keys can provision new tenant keys")
        return repo.create_api_key(req.tenant_id, req.role, req.rate_limit_rpm)

    @app.get("/api/v1/audit")
    def list_audit(limit: int = Query(default=30, ge=1, le=200)):
        return {"events": repo.list_audit_events(limit=limit)}

    # ----------------------------- Persistent Saved Workspaces CRUD -----------------------------
    @app.get("/api/v1/workspaces/circuits")
    def list_workspace_circuits(
        backend_id: Optional[str] = Query(default=None),
        tag: Optional[str] = Query(default=None),
        search: Optional[str] = Query(default=None),
        limit: int = Query(default=100, ge=1, le=200),
    ):
        items = repo.list_workspace_circuits(backend_id=backend_id, tag=tag, search=search, limit=limit)
        return {"circuits": items, "total": len(items)}

    @app.get("/api/v1/workspaces/circuits/{circuit_id}")
    def get_workspace_circuit(circuit_id: str):
        item = repo.get_workspace_circuit(circuit_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Circuit '{circuit_id}' not found.")
        return {"circuit": item}

    @app.post("/api/v1/workspaces/circuits", status_code=201)
    def create_workspace_circuit(
        req: WorkspaceCircuitCreateRequest,
        tenant: Dict[str, Any] = Depends(resolve_tenant),
    ):
        try:
            get_backend(req.backend_id)
            qc = parse_qasm_circuit(req.qasm)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        created = repo.create_workspace_circuit(
            name=req.name,
            qasm=req.qasm,
            description=req.description,
            backend_id=req.backend_id,
            tags=req.tags,
            num_qubits=qc.num_qubits,
            gate_count=len(qc.ops),
            tenant_id=tenant["tenant_id"],
        )
        return {"circuit": created}

    @app.put("/api/v1/workspaces/circuits/{circuit_id}")
    def update_workspace_circuit(
        circuit_id: str,
        req: WorkspaceCircuitUpdateRequest,
        _tenant: Dict[str, Any] = Depends(resolve_tenant),
    ):
        existing = repo.get_workspace_circuit(circuit_id)
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Circuit '{circuit_id}' not found.")
        num_qubits: Optional[int] = None
        gate_count: Optional[int] = None
        try:
            if req.backend_id is not None:
                get_backend(req.backend_id)
            if req.qasm is not None:
                qc = parse_qasm_circuit(req.qasm)
                num_qubits = qc.num_qubits
                gate_count = len(qc.ops)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        updated = repo.update_workspace_circuit(
            circuit_id=circuit_id,
            name=req.name,
            description=req.description,
            qasm=req.qasm,
            backend_id=req.backend_id,
            tags=req.tags,
            num_qubits=num_qubits,
            gate_count=gate_count,
        )
        return {"circuit": updated}

    @app.delete("/api/v1/workspaces/circuits/{circuit_id}")
    def delete_workspace_circuit(
        circuit_id: str,
        _tenant: Dict[str, Any] = Depends(resolve_tenant),
    ):
        deleted = repo.delete_workspace_circuit(circuit_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Circuit '{circuit_id}' not found.")
        return {"deleted": True, "circuit_id": circuit_id}

    @app.post("/api/v1/workspaces/quick-benchmark", status_code=201)
    async def run_workspace_quick_benchmark(
        req: Optional[QuickBenchmarkRequest] = Body(default=None),
        tenant: Dict[str, Any] = Depends(resolve_tenant),
    ):
        t0 = time.perf_counter()
        opts = req or QuickBenchmarkRequest()
        try:
            backend = get_backend(opts.backend_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        # Run 2 fast real circuits (Bell-GHZ 4Q & QAOA MaxCut 4Q) and populate compile cache hit telemetry
        probes = [
            ("bell_ghz_4q_benchmark", DEFAULT_STARTER_CIRCUITS[0]["qasm"]),
            ("qaoa_maxcut_4q_benchmark", DEFAULT_STARTER_CIRCUITS[1]["qasm"]),
        ]
        # Warm & hit compilation LRU cache on the first probe circuit
        primary_qasm = probes[0][1]
        cache_key = cache.build_compile_key(primary_qasm, opts.backend_id, opts.opt_level, False)
        if cache.get_json(cache_key) is None:
            qc_warm = from_qasm2(primary_qasm)
            art_warm = QuantumPassManager(backend, optimization_level=opts.opt_level).compile(qc_warm)
            cache.set_json(cache_key, {"primary": art_warm.to_summary_dict(), "level_comparison": []}, ttl_sec=600)
        # Second lookup exercises a real cache hit so fresh Overview KPI reflects live compile caching
        cache.get_json(cache_key)

        created_jobs: List[Dict[str, Any]] = []
        for job_name, qasm_src in probes:
            job = jobs.submit_job(
                job_type="CIRCUIT_QASM",
                job_name=job_name,
                backend_id=opts.backend_id,
                priority=7,
                opt_level=opts.opt_level,
                shots=opts.shots,
                mitigate_readout=True,
                payload={"qasm": qasm_src, "_tenant_id": tenant["tenant_id"], "_source": "quick_benchmark"},
                run_sync=True,
            )
            await hub.broadcast({"event": "job_updated", "job": job})
            created_jobs.append(job)

        return {
            "backend_id": opts.backend_id,
            "opt_level": opts.opt_level,
            "shots": opts.shots,
            "jobs_created": len(created_jobs),
            "jobs": created_jobs,
            "cache_metrics": cache.metrics(),
            "storage_metrics": repo.summary_counts(),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    # ----------------------------- Backends & Calibration -----------------------------
    @app.get("/api/v1/backends")
    def list_backends():
        job_stats = repo.backend_job_stats()
        enriched = []
        for v in BACKEND_FLEET.values():
            d = v.to_dict()
            js = job_stats.get(v.backend_id, {"queue_depth": 0, "pending_jobs": 0, "completed_jobs": 0})
            d["status"] = "ONLINE"
            d["queue_depth"] = int(js.get("queue_depth", 0))
            enriched.append(d)
        return {"backends": enriched}

    @app.get("/api/v1/backends/topology")
    def get_backends_topology():
        return build_fleet_topology_payload(
            all_job_stats=repo.backend_job_stats(),
            calibrations_fetcher=repo.list_calibrations,
        )

    @app.get("/api/v1/backends/{backend_id}")
    def get_backend_detail(backend_id: str):
        try:
            d = get_backend(backend_id).to_dict()
            js = repo.backend_job_stats().get(backend_id, {"queue_depth": 0})
            d["status"] = "ONLINE"
            d["queue_depth"] = int(js.get("queue_depth", 0))
            return d
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/v1/backends/{backend_id}/calibration")
    def get_backend_calibration(backend_id: str):
        try:
            vqpu = get_backend(backend_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        js = repo.backend_job_stats().get(backend_id)
        recs = repo.list_calibrations(backend_id=backend_id, limit=12)
        return build_backend_topology_calibration(vqpu, job_stats=js, recent_calibrations=recs)

    @app.post("/api/v1/calibrate")
    def run_calibration(req: CalibrateRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            backend = get_backend(req.backend_id)
            cal = calibrate_qubit_pipeline(backend, qubit_id=req.qubit_id)
            rec_id = repo.insert_calibration(cal)
            return {"record_id": rec_id, "calibration": cal}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/calibrations")
    def get_calibrations(backend_id: Optional[str] = None):
        return {"calibrations": repo.list_calibrations(backend_id=backend_id)}

    # ----------------------------- Cached O0~O3 SABRE Compiler & Interactive Inspector -----------------------------
    @app.post("/api/v1/compiler/inspect")
    def inspect_compiler_pipeline(req: CompilerInspectRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            return inspect_compilation_pipeline(
                qasm=req.qasm,
                backend_id=req.backend_id,
                opt_level=req.opt_level,
                enable_zx=req.enable_zx,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/compiler/convert")
    def convert_circuit(req: CompilerConvertRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        src = req.source_qasm if req.source_qasm is not None else req.qasm
        if not src or not src.strip():
            raise HTTPException(status_code=400, detail="Provide 'source_qasm' or 'qasm' circuit source.")
        try:
            req_counter["framework_converts"] += 1
            return convert_circuit_framework(source_qasm=src, target_format=req.target_format)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/simulator/compare-noise")
    def simulator_compare_noise(req: NoiseCompareRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            req_counter["noise_compares"] += 1
            return compare_noise_and_zne(
                qasm=req.qasm,
                shots=req.shots,
                t1_us=req.t1_us,
                t2_us=req.t2_us,
                gate_1q_error=req.gate_1q_error,
                gate_2q_error=req.gate_2q_error,
                readout_error=req.readout_error,
                enable_zne=req.enable_zne,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/compile")
    def compile_circuit(req: CompileRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        cache_key = cache.build_compile_key(req.qasm, req.backend_id, req.opt_level, req.compare_all_levels)
        cached = cache.get_json(cache_key)
        if cached is not None:
            return {**cached, "cache_hit": True}

        try:
            qc = from_qasm2(req.qasm)
            backend = get_backend(req.backend_id)
            primary = QuantumPassManager(backend, optimization_level=req.opt_level).compile(qc).to_summary_dict()
            level_matrix = []
            if req.compare_all_levels:
                for lv in (0, 1, 2, 3):
                    art_lv = QuantumPassManager(backend, optimization_level=lv).compile(qc)
                    level_matrix.append(
                        {
                            "opt_level": f"O{lv}",
                            "initial_layout": art_lv.initial_layout,
                            "inserted_swaps": art_lv.inserted_swaps,
                            "compiled_depth": art_lv.compiled_stats["dag_depth"],
                            "physical_pulses": art_lv.schedule_bundle["physical_awg_pulses"],
                            "dd_sequences": art_lv.schedule_bundle["xy4_dd_sequences_inserted"],
                            "estimated_fidelity": round(art_lv.estimated_fidelity, 5),
                        }
                    )
            result = {"primary": primary, "level_comparison": level_matrix}
            cache.set_json(cache_key, result, ttl_sec=600)
            return {**result, "cache_hit": False}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ----------------------------- OpenQASM 3.0 & Multi-SDK Interop -----------------------------
    @app.get("/api/v1/qasm3/demo")
    def qasm3_demo_template():
        return {
            "name": "OpenQASM 3.0 Real-Time Feed-Forward Teleportation",
            "qasm3": TELEPORTATION_QASM3_DEMO,
            "syndrome_loop_demo": SYNDROME_LOOP_QASM3_DEMO,
        }

    @app.post("/api/v1/qasm3/simulate")
    def run_qasm3(req: Qasm3SimulateRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            req_counter["qasm3_runs"] += 1
            return simulate_openqasm3(req.qasm3, shots=req.shots, seed=req.seed, delay_t1_us=req.delay_t1_us)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/interop/convert")
    def convert_ir(req: IRConvertRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            return convert_quantum_ir(req.source_format, req.target_format, req.content)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ----------------------------- C++20 HPC Heterogeneous Simulators -----------------------------
    @app.post("/api/v1/benchmark/cpp-sim")
    def benchmark_cpp_simulators(req: CppSimBenchmarkRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        return benchmark_quantum_engines(
            max_sv_qubits=req.max_sv_qubits,
            stabilizer_qubits=req.stabilizer_qubits,
            mps_qubits=req.mps_qubits,
        )

    # ----------------------------- 2D & 3D Rotated Surface Code QEC -----------------------------
    @app.post("/api/v1/qec/evaluate")
    def evaluate_qec(req: QecEvaluateRequest):
        if req.code.lower().startswith("shor"):
            single = run_shor_9qubit_qec(req.logical_state, req.pauli, min(8, req.corrupted_qubit))
        else:
            single = run_steane_7qubit_qec(req.logical_state, req.pauli, min(6, req.corrupted_qubit))
        curve = evaluate_steane_threshold_curve(trials_per_point=180) if req.include_threshold_curve else None
        return {"qec_result": single, "threshold_curve": curve}

    @app.post("/api/v1/qec/surface-code")
    def surface_code_shot(req: SurfaceCodeShotRequest):
        if req.distance % 2 == 0:
            raise HTTPException(status_code=400, detail="Surface code distance d must be odd (3, 5, 7, 9).")
        try:
            req_counter["surface_code_runs"] += 1
            inj = {int(k): v for k, v in req.injected_errors.items()}
            return simulate_surface_code_shot(distance=req.distance, injected_errors=inj, decoder=req.decoder)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/qec/surface-threshold")
    def surface_code_threshold(req: SurfaceThresholdRequest):
        for d in req.distances:
            if d not in (3, 5, 7):
                raise HTTPException(status_code=400, detail=f"Distance {d} unsupported for live sweep (use 3, 5, 7).")
        req_counter["surface_code_runs"] += 1
        return evaluate_surface_code_threshold(
            distances=req.distances,
            error_rates=req.error_rates,
            trials_per_point=req.trials_per_point,
            seed=req.seed,
        )

    @app.post("/api/v1/qec/spacetime")
    def surface_code_spacetime(req: SpacetimeQecRequest):
        if req.distance not in (3, 5, 7):
            raise HTTPException(status_code=400, detail="3D spacetime distance must be 3, 5, or 7.")
        req_counter["surface_code_runs"] += 1
        return simulate_3d_spacetime_surface_code(
            distance=req.distance,
            rounds=req.rounds,
            data_error_rate=req.p_data,
            meas_error_rate=req.p_meas,
            trials=req.trials,
            seed=req.seed,
        )

    @app.post("/api/v1/qec/circuit-level-sweep")
    def run_circuit_level_qec_sweep(req: SurfaceThresholdRequest):
        req_counter["surface_code_runs"] += 1
        dists = tuple(int(d) for d in (req.distances or [3, 5, 7]) if int(d) in (3, 5, 7))
        return run_circuit_level_threshold_sweep(
            distances=dists or (3, 5, 7),
            rounds=3,
            trials_per_point=max(500, min(8000, int(req.trials_per_point) * 8)),
            seed=req.seed,
        )

    @app.post("/api/v1/qec/qldpc")
    def run_qldpc_endpoint(req: AdvancedAlgorithmRequest):
        req_counter["surface_code_runs"] += 1
        p = req.params or {}
        spec_id = str(p.get("spec_id", "bb_144_12_12_gross"))
        trials = max(200, min(5000, int(p.get("trials_per_point", 1000))))
        try:
            return run_qldpc_bposd_study(spec_id=spec_id, trials_per_point=trials, seed=int(p.get("seed", 2026)))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ----------------------------- Post-Quantum Cryptography & Hybrid QKD-PQC -----------------------------
    @app.post("/api/v1/security/pqc")
    def run_pqc_suite(req: PqcBenchmarkRequest):
        try:
            req_counter["pqc_sessions"] += 1
            kem = run_mlkem_session_demo(
                variant=req.kem_variant,
                tamper_ciphertext=req.tamper_ciphertext,
                seed=req.seed,
            )
            dsa = sign_quantum_job_receipt(
                {
                    "platform": f"QuantumVista Cloud v{__version__}",
                    "kem_variant": req.kem_variant,
                    "ek_fp": kem["ek_fingerprint_sha3"],
                    "seed": req.seed,
                },
                variant=req.dsa_variant,
                seed=req.seed,
                tamper_receipt=req.tamper_receipt,
            )
            ct_prof = (
                benchmark_mlkem_constant_time_profile(variant=req.kem_variant, iterations=8, seed=req.seed)
                if req.include_constant_time_profile
                else None
            )
            shor_table = estimate_quantum_cryptanalysis_resources(physical_error_rate=req.physical_error_rate)
            return {
                "ml_kem": kem,
                "ml_dsa_receipt": dsa,
                "constant_time_profile": ct_prof,
                "shor_cryptanalysis": shor_table,
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/security/hybrid-qkd-pqc")
    def run_hybrid_security(req: HybridQkdPqcRequest):
        try:
            req_counter["pqc_sessions"] += 1
            res = run_hybrid_qkd_pqc_session(
                kem_variant=req.kem_variant,
                dsa_variant=req.dsa_variant,
                distance_km=req.distance_km,
                e91_pairs=req.e91_pairs,
                eavesdrop_rate=req.eavesdrop_rate,
                pns_attack_active=req.pns_attack_active,
                tamper_ciphertext=req.tamper_ciphertext,
                tamper_signature=req.tamper_signature,
                seed=req.seed,
            )
            stored_record = None
            if res["session_established"]:
                stored_record = repo.store_distilled_key(
                    key_id=f"hyb-{uuid.uuid4().hex[:10]}",
                    protocol=f"Hybrid-QKD+{req.kem_variant}+{req.dsa_variant}",
                    metric_value=float(res["qkd_layer"]["chsh_s"]),
                    key_length_bits=256,
                    key_fingerprint_hex=str(res["hybrid_key_alice_hex"])[:32],
                )
            return {"hybrid_session": res, "key_pool_entry": stored_record}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/security/qkms")
    def run_qkms(req: QkmsRequest):
        if req.mode.lower() == "decoy_bb84":
            rep = analyze_decoy_state_bb84(distance_km=req.distance_km, pns_attack_active=req.pns_attack_active)
            curve = compute_qkd_rate_vs_distance(max_km=120.0, step_km=15.0)
            return {"decoy_analysis": rep, "distance_curve": curve}

        res = run_full_qkms_pipeline(num_pairs=2400, eavesdrop_rate=req.eavesdrop_rate)
        stored_record = None
        if res["status"] == "KEY_DISTILLED_READY":
            pa = res["privacy_amplification"]
            stored_record = repo.store_distilled_key(
                key_id=f"qkey-{uuid.uuid4().hex[:10]}",
                protocol="E91-Cascade-Toeplitz",
                metric_value=float(res["e91_summary"]["chsh_s_value"]),
                key_length_bits=int(pa["final_secure_length"]),
                key_fingerprint_hex=str(pa["final_key_hex"]),
            )
        return {"pipeline": res, "key_pool_entry": stored_record}

    @app.get("/api/v1/security/keys")
    def list_qkd_keys():
        return {"keys": repo.list_distilled_keys()}

    # ----------------------------- v9.0 Public Quantum Cryptanalysis & Bitcoin FTQC Endpoints -----------------------------
    @app.get("/api/v1/cryptanalysis/presets")
    def cryptanalysis_ecdlp_presets():
        return {"presets": list_ecdlp_curve_presets()}

    @app.post("/api/v1/cryptanalysis/ecdlp-shor")
    def cryptanalysis_ecdlp_shor(req: EcdlpShorRequest):
        try:
            req_counter["cryptanalysis_runs"] += 1
            return run_shor_ecdlp_cryptanalysis(
                preset_id=req.preset_id,
                p=req.p,
                a=req.a,
                b=req.b,
                gx=req.gx,
                gy=req.gy,
                secret_d=req.secret_d,
                register_bits=req.register_bits,
                noise_prob=req.noise_prob,
                shots=req.shots,
                explicit_fields=frozenset(req.model_fields_set),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/cryptanalysis/grover-pow")
    def cryptanalysis_grover_pow(req: GroverPowRequest):
        try:
            req_counter["cryptanalysis_runs"] += 1
            return run_grover_bitcoin_pow_search(
                n_qubits=req.n_qubits,
                difficulty_zero_bits=req.difficulty_zero_bits,
                header_seed=req.header_seed,
                max_iterations=req.max_iterations,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/cryptanalysis/ftqc-bitcoin-resources")
    def cryptanalysis_ftqc_bitcoin_resources(req: FtqcBitcoinResourcesRequest):
        try:
            req_counter["cryptanalysis_runs"] += 1
            return estimate_ftqc_bitcoin_cryptanalysis(
                physical_error_rate=req.physical_error_rate,
                cycle_time_ns=req.cycle_time_ns,
                target_logical_failure=req.target_logical_failure,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ----------------------------- Domain Solvers Catalog & Business CSV/JSON Solvers -----------------------------
    @app.get("/api/v1/solvers/catalog")
    def solvers_catalog(
        domain: Optional[str] = Query(default=None),
        include_legacy: bool = Query(default=False),
    ):
        try:
            return get_solvers_catalog(domain=domain, include_legacy=include_legacy)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/solvers/business/portfolio")
    def business_portfolio_solver(req: BusinessPortfolioRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            req_counter["business_solves"] += 1
            return solve_business_portfolio(
                assets=req.assets,
                csv_text=req.csv_text,
                correlations=req.correlations,
                budget_k=req.budget_k,
                risk_aversion=req.risk_aversion,
                risk_free_rate=req.risk_free_rate,
                qaoa_layers=req.qaoa_layers,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/solvers/business/routing")
    def business_routing_solver(req: BusinessRoutingRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            req_counter["business_solves"] += 1
            return solve_business_routing(
                stops=req.stops,
                csv_text=req.csv_text,
                num_vehicles=req.num_vehicles,
                cvar_alpha=req.cvar_alpha,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/solvers/business/maxcut")
    def business_maxcut_solver(req: BusinessMaxCutRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            req_counter["business_solves"] += 1
            return solve_business_maxcut(
                edges=req.edges,
                csv_text=req.csv_text,
                depths=req.depths,
                seed=req.seed,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/algorithms/advanced")
    def run_advanced_algorithm(req: AdvancedAlgorithmRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        mode = req.mode.lower().strip()
        p = req.params or {}
        try:
            if mode == "qpe":
                return run_qpe_eigenphase(
                    target_phase=float(p.get("target_phase", 0.3125)),
                    counting_qubits=int(p.get("counting_qubits", 5)),
                )
            if mode == "hhl":
                return run_hhl_linear_solver(
                    matrix_a=p.get("matrix_a"),
                    vec_b=p.get("vec_b"),
                    clock_qubits=int(p.get("clock_qubits", 3)),
                )
            if mode == "adapt_vqe":
                return run_adapt_vqe_h2(max_iters=int(p.get("max_iters", 4)))
            if mode == "fermion_jw_bk":
                return compare_jw_vs_bk_h2()
            if mode == "barren_plateau":
                q_list = p.get("qubit_counts", [2, 4, 6, 8])
                return analyze_barren_plateau_scaling(
                    qubit_counts=[int(x) for x in q_list],
                    layers=int(p.get("layers", 3)),
                    num_samples=int(p.get("num_samples", 16)),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "error_mitigation":
                return run_error_mitigation_comparison(
                    depolarizing_p=float(p.get("depolarizing_p", 0.025)),
                    pec_samples=int(p.get("pec_samples", 600)),
                    seed=int(p.get("seed", 42)),
                )
            if mode == "linear_xeb":
                return run_linear_xeb_benchmark(
                    num_qubits=int(p.get("num_qubits", 5)),
                    depth=int(p.get("depth", 6)),
                    depolarizing_p=float(p.get("depolarizing_p", 0.008)),
                    shots=int(p.get("shots", 1500)),
                    seed=int(p.get("seed", 42)),
                )
            if mode == "h2_dissociation_pes":
                return compute_h2_dissociation_pes()
            if mode == "maxcut_qaoa":
                return solve_weighted_maxcut_qaoa(
                    num_nodes=int(p.get("num_nodes", 8)),
                    depths=tuple(int(d) for d in p.get("depths", [1, 2, 3])),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "circuit_level_dem":
                d = int(p.get("distance", 3))
                r = int(p.get("rounds", 3))
                pp = float(p.get("p_phys", 0.004))
                return {
                    "dem": export_stim_detector_error_model(distance=d, rounds=r, p_phys=pp),
                    "simulation": simulate_circuit_level_surface_code(distance=d, rounds=r, p_phys=pp, trials=int(p.get("trials", 200))),
                    "cpp20_sweep": run_circuit_level_threshold_sweep(distances=(3, 5, 7), rounds=r, trials_per_point=2000),
                }
            if mode == "pqc_ntt_cpp":
                return benchmark_pqc_ntt_cpp(num_polys=int(p.get("num_polys", 4000)))
            if mode == "qml_reuploading":
                return train_data_reuploading_vqc(
                    num_layers=int(p.get("num_layers", 4)),
                    epochs=int(p.get("epochs", 26)),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "density_matrix_zne":
                return run_density_matrix_unitary_zne(
                    num_qubits=int(p.get("num_qubits", 6)),
                    p_depol_1q=float(p.get("p_depol_1q", 0.001)),
                    p_depol_2q=float(p.get("p_depol_2q", 0.012)),
                    t1_us=float(p.get("t1_us", 110.0)),
                    t2_us=float(p.get("t2_us", 70.0)),
                )
            if mode == "sabre_matrix":
                return run_compiler_benchmark_matrix()
            if mode == "qldpc_gross":
                return run_qldpc_bposd_study(
                    spec_id=str(p.get("spec_id", "bb_144_12_12_gross")),
                    trials_per_point=max(200, min(4000, int(p.get("trials_per_point", 1000)))),
                )
            if mode == "heh_plus_scf_pes":
                return compute_heh_plus_sto3g_scf_and_pes()
            if mode == "qsp_qsvt":
                return run_qsvt_hamiltonian_and_matrix_demo(
                    tau=float(p.get("tau", 2.0)),
                    degree=int(p.get("degree", 10)),
                )
            if mode == "cpp20_vqe_tfim":
                n_q = max(4, min(10, int(p.get("num_qubits", 8))))
                ham: Dict[str, float] = {}
                for i in range(n_q - 1):
                    s = ["I"] * n_q
                    s[i] = "Z"
                    s[i + 1] = "Z"
                    ham["".join(s)] = -1.0
                for i in range(n_q):
                    s = ["I"] * n_q
                    s[i] = "X"
                    ham["".join(s)] = -0.8
                return run_vqa_vqe_adam_cpp(n_q, ham, num_layers=3, learning_rate=0.10, max_iters=100)
            if mode == "mpo_noisy_24q":
                return benchmark_mpo_noisy_cpp(
                    num_qubits=max(6, min(40, int(p.get("num_qubits", 24)))),
                    depth=max(1, min(4, int(p.get("depth", 2)))),
                    chi_max=max(4, min(32, int(p.get("chi_max", 16)))),
                    p_depol_2q=float(p.get("p_depol_2q", 0.015)),
                )
            if mode == "clifford_t_ftqc":
                return {
                    "solovay_kitaev": run_clifford_t_synthesis_benchmark(
                        angle_rad=float(p.get("angle_rad", 1.13729)),
                        max_depth=max(0, min(3, int(p.get("max_depth", 3)))),
                    ),
                    "phase_polynomial_t_opt": run_phase_polynomial_t_benchmark(),
                }
            if mode == "ftqc_factory":
                return run_ftqc_portfolio_comparison(
                    physical_error_rate=float(p.get("physical_error_rate", 0.001)),
                    hardware_profile=str(p.get("hardware_profile", "superconducting_heron_class")),
                )
            if mode == "qite_quantum_walks":
                return {
                    "qite": run_qite_ground_state_cooling(
                        num_qubits=int(p.get("num_qubits", 4)),
                        j_zz=float(p.get("j_zz", 1.0)),
                        h_x=float(p.get("h_x", 0.85)),
                        beta_max=float(p.get("beta_max", 3.0)),
                        num_steps=int(p.get("num_steps", 30)),
                    ),
                    "quantum_walks": run_quantum_walk_and_spatial_search(
                        walk_1d_steps=int(p.get("walk_1d_steps", 40)),
                        torus_side=int(p.get("torus_side", 8)),
                    ),
                }
            if mode == "pauli_twirling_rc":
                return run_pauli_twirling_and_rc_cpp(
                    eps_zz=float(p.get("eps_zz", 0.055)),
                    eps_ix=float(p.get("eps_ix", 0.045)),
                    eps_zi=float(p.get("eps_zi", 0.035)),
                    p_depol=float(p.get("p_depol", 0.004)),
                    num_rc_samples=max(16, min(256, int(p.get("num_rc_samples", 128)))),
                )
            if mode == "shor_15_21":
                return run_shor_suite_15_and_21()
            if mode == "tebd_32q_lightcone":
                return run_tebd_32q_lightcone_cpp(
                    num_qubits=max(8, min(48, int(p.get("num_qubits", 32)))),
                    chi_max=max(4, min(24, int(p.get("chi_max", 16)))),
                    init_mode=int(p.get("init_mode", 0)),
                    num_steps=max(10, min(50, int(p.get("num_steps", 35)))),
                )
            if mode == "cdr_mitigation":
                return run_clifford_data_regression_mitigation(
                    num_training_circuits=max(10, min(40, int(p.get("num_training_circuits", 24)))),
                    p_depol_2q=float(p.get("p_depol_2q", 0.025)),
                )
            if mode == "lanczos":
                model = str(p.get("model", "heisenberg_chain"))
                if model == "ising_2d":
                    return lowest_levels(model, g=float(p.get("g", 3.0)))
                return lowest_levels(model, n=max(5, min(14, int(p.get("n", 14)))))
            if mode == "classical_shadows":
                return run_classical_shadows_benchmark(
                    num_qubits=max(4, min(7, int(p.get("num_qubits", 6)))),
                )
            if mode == "magic_state_color_code":
                return run_magic_state_15to1_and_color_code_cpp(
                    trials_per_point=max(10000, min(300000, int(p.get("trials_per_point", 120000)))),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "iqae_option_pricing":
                return run_iqae_european_option_pricing(
                    spot_s0=float(p.get("spot_s0", 100.0)),
                    strike_k=float(p.get("strike_k", 105.0)),
                    volatility=float(p.get("volatility", 0.22)),
                    rate_r=float(p.get("rate_r", 0.04)),
                    maturity_t=float(p.get("maturity_t", 1.0)),
                    target_eps=float(p.get("target_eps", 0.0025)),
                    shots_per_round=max(40, min(500, int(p.get("shots_per_round", 120)))),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "bosonic_gkp_cat":
                return run_bosonic_gkp_cat_wigner_cpp(
                    state_mode=str(p.get("state_mode", "gkp_zero")),
                    param_val=float(p.get("param_val", 0.32)),
                    grid_n=max(21, min(55, int(p.get("grid_n", 45)))),
                    qp_limit=float(p.get("qp_limit", 5.5)),
                )
            if mode == "quantum_repeater_400km":
                return run_quantum_repeater_network_simulation(
                    max_distance_km=float(p.get("max_distance_km", 400.0)),
                    fiber_attenuation_db_per_km=float(p.get("fiber_attenuation_db_per_km", 0.20)),
                    memory_t2_ms=float(p.get("memory_t2_ms", 120.0)),
                    raw_link_fidelity=float(p.get("raw_link_fidelity", 0.88)),
                )
            if mode == "rydberg_neutral_atom":
                return run_rydberg_neutral_atom_udmis_cpp(
                    total_t_us=float(p.get("total_t_us", 3.8)),
                    omega_max_rad_us=float(p.get("omega_max_rad_us", 11.5)),
                )
            if mode == "zx_calculus_opt":
                return run_zx_calculus_benchmark_suite()
            if mode == "fermi_hubbard_12q":
                return run_fermi_hubbard_12q_mott_quench_cpp(
                    num_time_steps=max(12, min(60, int(p.get("num_time_steps", 36)))),
                    max_time=float(p.get("max_time", 3.2)),
                )
            if mode == "vqd_excited_states":
                return run_vqd_excited_states_h2(seed=int(p.get("seed", 2026)))
            if mode == "floquet_dtc_12q":
                return run_floquet_dtc_12q_cpp(
                    num_qubits=max(8, min(12, int(p.get("num_qubits", 12)))),
                    num_cycles=max(20, min(80, int(p.get("num_cycles", 50)))),
                    eps_perturb=float(p.get("eps_perturb", 0.08)),
                    disorder_realizations=max(2, min(12, int(p.get("disorder_realizations", 6)))),
                )
            if mode == "lattice_surgery_ftqc":
                return run_lattice_surgery_benchmark_suite()
            if mode == "quantum_gibbs_qbm":
                return run_quantum_gibbs_qbm_cpp(
                    transverse_gamma_x=float(p.get("transverse_gamma_x", 0.45)),
                    qbm_train_epochs=max(30, min(250, int(p.get("qbm_train_epochs", 120)))),
                )
            if mode == "quantum_vrp_cvar":
                return solve_quantum_warehouse_vrp_cvar_qaoa(
                    cvar_alpha=float(p.get("cvar_alpha", 0.20)),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "boson_sampling_ryser":
                return run_photonic_boson_sampling_cpp(
                    max_perm_n=max(12, min(18, int(p.get("max_perm_n", 18)))),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "quantum_pde_fluid":
                return solve_quantum_qft_spectral_pde_benchmark(
                    num_qubits=max(4, min(7, int(p.get("num_qubits", 6)))),
                    evolution_time=float(p.get("evolution_time", 0.25)),
                )
            if mode == "majorana_braiding":
                return run_majorana_topological_braiding_cpp(
                    wire_xi_um=float(p.get("wire_xi_um", 0.25)),
                    local_noise_ghz=float(p.get("local_noise_ghz", 0.05)),
                )
            if mode == "protein_folding_qaoa":
                return solve_quantum_protein_folding_qaoa(
                    cvar_alpha=float(p.get("cvar_alpha", 0.25)),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "ising_2d_4x4_qpt":
                return run_2d_ising_4x4_phase_transition_cpp(
                    max_krylov=max(16, min(40, int(p.get("max_krylov", 28)))),
                )
            if mode == "qec_decoder_tournament":
                return run_qec_decoder_tournament(
                    p_phys=float(p.get("p_phys", 0.01)),
                    trials=max(1000, min(30000, int(p.get("trials", 8000)))),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "lih_8q_uccsd_pes":
                return run_lih_8q_uccsd_pes_cpp(
                    max_iters=max(40, min(400, int(p.get("max_iters", 180)))),
                )
            if mode == "xzzx_biased_qec":
                return run_xzzx_biased_noise_benchmark(
                    distance=max(3, min(9, int(p.get("distance", 7)))),
                    bias_eta=float(p.get("bias_eta", 100.0)),
                    trials=max(1000, min(20000, int(p.get("trials", 8000)))),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "soft_iq_llr_qec":
                return run_soft_iq_llr_qec_decoder_cpp(
                    p_data_per_round=float(p.get("p_data_per_round", 0.015)),
                    trials_per_point=max(2000, min(50000, int(p.get("trials_per_point", 20000)))),
                    seed=int(p.get("seed", 2026)),
                )
            if mode == "counterdiabatic_anneal_12q":
                return run_quantum_annealing_cd_12q_cpp()
            if mode == "shor_ecdlp_bitcoin":
                return run_shor_ecdlp_cryptanalysis(
                    preset_id=p.get("preset_id"),
                    p=int(p.get("p", 11)),
                    a=int(p.get("a", 0)),
                    b=int(p.get("b", 7)),
                    gx=int(p.get("gx", 7)),
                    gy=int(p.get("gy", 8)),
                    secret_d=int(p.get("secret_d", 5)),
                    register_bits=int(p.get("register_bits", 4)),
                    noise_prob=float(p.get("noise_prob", 0.0)),
                    shots=int(p.get("shots", 1024)),
                    explicit_fields=frozenset(p.keys()),
                )
            if mode == "grover_pow_preimage":
                return run_grover_bitcoin_pow_search(
                    n_qubits=int(p.get("n_qubits", 12)),
                    difficulty_zero_bits=int(p.get("difficulty_zero_bits", 8)),
                    header_seed=int(p.get("header_seed", 20261209)),
                    max_iterations=int(p.get("max_iterations", 28)),
                )
            if mode == "ftqc_bitcoin_resources":
                return estimate_ftqc_bitcoin_cryptanalysis(
                    physical_error_rate=float(p.get("physical_error_rate", 0.0005)),
                    cycle_time_ns=float(p.get("cycle_time_ns", 400.0)),
                    target_logical_failure=float(p.get("target_logical_failure", 0.05)),
                )
            raise ValueError(
                f"Unsupported algorithm mode '{mode}'. Choose from "
                "qpe | hhl | adapt_vqe | fermion_jw_bk | barren_plateau | error_mitigation | linear_xeb | h2_dissociation_pes | heh_plus_scf_pes | maxcut_qaoa | circuit_level_dem | pqc_ntt_cpp | qml_reuploading | density_matrix_zne | sabre_matrix | qldpc_gross | qsp_qsvt | cpp20_vqe_tfim | mpo_noisy_24q | clifford_t_ftqc | ftqc_factory | qite_quantum_walks | pauli_twirling_rc | shor_15_21 | tebd_32q_lightcone | cdr_mitigation | lanczos | classical_shadows | magic_state_color_code | iqae_option_pricing | bosonic_gkp_cat | quantum_repeater_400km | rydberg_neutral_atom | zx_calculus_opt | fermi_hubbard_12q | vqd_excited_states | floquet_dtc_12q | lattice_surgery_ftqc | quantum_gibbs_qbm | quantum_vrp_cvar | boson_sampling_ryser | quantum_pde_fluid | majorana_braiding | protein_folding_qaoa | ising_2d_4x4_qpt | qec_decoder_tournament | lih_8q_uccsd_pes | xzzx_biased_qec | soft_iq_llr_qec | counterdiabatic_anneal_12q."
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ----------------------------- Batch Primitives Runtime V2 -----------------------------
    @app.post("/api/v1/runtime/batch-execute")
    def run_runtime_batch(req: BatchRuntimeRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            return execute_runtime_batch_pubs(
                pubs=req.pubs,
                backend_id=req.backend_id,
                opt_level=req.opt_level,
                seed=req.seed,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ----------------------------- Cloud -> QControlOS Hardware Bridge -----------------------------
    @app.post("/api/v1/hardware/dispatch-qcontrol")
    def dispatch_to_qcontrolos(req: QControlDispatchRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            req_counter["qcontrol_dispatches"] += 1
            return dispatch_circuit_to_qcontrolos(
                qasm_source=req.qasm_source,
                backend_id=req.backend_id,
                optimization_level=req.optimization_level,
                shots=req.shots,
                t1_us=req.t1_us,
                t2_us=req.t2_us,
                readout_error=req.readout_error,
                seed=req.seed,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/bridge/dispatch")
    def bridge_dispatch(req: BridgeDispatchRequest, _tenant: Dict[str, Any] = Depends(resolve_tenant)):
        qasm_src = req.qasm_source if req.qasm_source is not None else (req.qasm if req.qasm is not None else DEFAULT_BRIDGE_QASM)
        opt_lv = req.optimization_level if req.optimization_level is not None else (req.opt_level if req.opt_level is not None else 3)
        try:
            req_counter["qcontrol_dispatches"] += 1
            return dispatch_circuit_to_qcontrolos(
                qasm_source=qasm_src,
                backend_id=req.backend_id,
                optimization_level=opt_lv,
                shots=req.shots,
                t1_us=req.t1_us,
                t2_us=req.t2_us,
                readout_error=req.readout_error,
                seed=req.seed,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ----------------------------- Priority Job Queue, Replay, Export & WebSocket -----------------------------
    @app.post("/api/v1/jobs", status_code=201)
    async def submit_job(req: JobSubmitRequest, tenant: Dict[str, Any] = Depends(resolve_tenant)):
        try:
            job = jobs.submit_job(
                job_type=req.job_type,
                job_name=req.job_name,
                backend_id=req.backend_id,
                priority=req.priority,
                opt_level=req.opt_level,
                shots=req.shots,
                mitigate_readout=req.mitigate_readout,
                payload={**req.payload, "_tenant_id": tenant["tenant_id"]},
                run_sync=req.run_sync,
            )
            await hub.broadcast({"event": "job_updated", "job": job})
            return {"job": job}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/jobs")
    def list_jobs(limit: int = Query(default=30, ge=1, le=100)):
        return {"jobs": repo.list_jobs(limit=limit)}

    @app.get("/api/v1/jobs/{job_id}")
    def get_job(job_id: str):
        job = repo.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        return {"job": job}

    @app.post("/api/v1/jobs/{job_id}/replay", status_code=201)
    async def replay_job(
        job_id: str,
        req: Optional[JobReplayRequest] = Body(default=None),
        tenant: Dict[str, Any] = Depends(resolve_tenant),
    ):
        orig = repo.get_job(job_id)
        if orig is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        opts = req or JobReplayRequest()
        target_backend = opts.backend_id or str(orig["backend_id"])
        try:
            get_backend(target_backend)
        except KeyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        orig_payload = dict(orig.get("payload") or {})
        orig_payload["_tenant_id"] = tenant["tenant_id"]
        orig_payload["_replayed_from"] = job_id
        base_name = str(orig.get("job_name") or "cloud_job")
        replay_name = base_name if base_name.endswith("(replay)") else f"{base_name[:118]} (replay)"

        try:
            new_job = jobs.submit_job(
                job_type=str(orig["job_type"]),
                job_name=replay_name,
                backend_id=target_backend,
                priority=opts.priority if opts.priority is not None else int(orig["priority"]),
                opt_level=opts.opt_level if opts.opt_level is not None else int(orig["opt_level"]),
                shots=opts.shots if opts.shots is not None else int(orig["shots"]),
                mitigate_readout=bool(orig.get("mitigate_readout", True)),
                payload=orig_payload,
                run_sync=opts.run_sync,
            )
            await hub.broadcast({"event": "job_updated", "job": new_job})
            return {"job": new_job, "replayed_from": job_id}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/jobs/{job_id}/export")
    def export_job(
        job_id: str,
        format: str = Query(default="json", pattern="^(json|csv)$"),
    ):
        fmt = format.lower().strip()
        if fmt not in ("json", "csv"):
            raise HTTPException(status_code=422, detail="Unsupported export format. Use 'json' or 'csv'.")
        job = repo.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        if fmt == "csv":
            csv_body = build_job_export_csv(job)
            return PlainTextResponse(
                content=csv_body,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{job_id}_report.csv"'},
            )
        report = build_job_export_json(job)
        return JSONResponse(
            content=report,
            headers={"Content-Disposition": f'attachment; filename="{job_id}_report.json"'},
        )

    @app.websocket("/ws/jobs")
    async def jobs_websocket(ws: WebSocket):
        await hub.connect(ws)
        try:
            await ws.send_json({"event": "snapshot", "jobs": repo.list_jobs(limit=15), "metrics": cache.metrics()})
            while True:
                try:
                    msg = await asyncio.wait_for(ws.receive_text(), timeout=3.0)
                    if msg == "ping":
                        await ws.send_json({"event": "pong", "ts": time.time()})
                except asyncio.TimeoutError:
                    await ws.send_json(
                        {
                            "event": "heartbeat",
                            "jobs_total": repo.summary_counts()["total_jobs"],
                            "cache": cache.metrics(),
                        }
                    )
        except WebSocketDisconnect:
            hub.disconnect(ws)
        except Exception:
            hub.disconnect(ws)

    @app.post("/api/v1/benchmarks/qv")
    def run_qv(req: QvBenchmarkRequest):
        return benchmark_quantum_volume(backend_id=req.backend_id, max_width=req.max_width, trials_per_width=6)

    # ----------------------------- Static React SPA Mount -----------------------------
    repo_root = Path(__file__).resolve().parents[2]
    dist_dir = repo_root / "web_dist"
    web_root = dist_dir if (dist_dir / "index.html").is_file() else (repo_root / "web")
    if (web_root / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(web_root / "assets")), name="assets")

    @app.get("/", include_in_schema=False)
    def serve_index():
        idx = web_root / "index.html"
        if idx.is_file():
            return FileResponse(str(idx))
        return {"message": f"QuantumVista Studio v{__version__} Pure-Software API Online. Visit /docs for Swagger UI."}

    return app


def run_cloud_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    database_url: Optional[str] = None,
    redis_url: Optional[str] = None,
) -> None:
    import uvicorn

    app = create_cloud_app(database_url=database_url, redis_url=redis_url, start_worker=True)
    print("=" * 84)
    print(f"  QuantumVista Studio v{__version__} — 纯软件 26-Engine C++20 量子仿真、编译、密码破译与优化工作台")
    print(f"  Web 工作台   : http://{host}:{port}")
    print(f"  Swagger 文档 : http://{host}:{port}/docs")
    print(f"  Prometheus   : http://{host}:{port}/metrics")
    print(f"  WebSocket    : ws://{host}:{port}/ws/jobs")
    print(f"  C++20 内核   : {cpp_core_info()['engine_version']} | 纯软件模式=True")
    print("=" * 84)
    uvicorn.run(app, host=host, port=port, log_level="info")
