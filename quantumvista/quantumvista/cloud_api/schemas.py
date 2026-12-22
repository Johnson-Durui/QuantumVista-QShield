"""
QuantumVista Cloud Enterprise v7.0 — Pydantic v2 Request / Response Schemas
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class CalibrateRequest(BaseModel):
    backend_id: str = Field(default="wukong_12q_grid", description="目标虚拟量子处理器 ID")
    qubit_id: int = Field(default=1, ge=0, le=32, description="物理量子比特编号")


class CompileRequest(BaseModel):
    qasm: str = Field(
        default='OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\nh q[0];\ncx q[0],q[3];\nccx q[0],q[1],q[3];',
        description="OpenQASM 2.0 源码",
    )
    backend_id: str = Field(default="wukong_12q_grid")
    opt_level: int = Field(default=3, ge=0, le=3)
    compare_all_levels: bool = Field(default=True)


class JobSubmitRequest(BaseModel):
    job_type: str = Field(default="CIRCUIT_QASM", description="CIRCUIT_QASM | STABILIZER_GHZ | PORTFOLIO_QUBO | SPSA_CHEMISTRY")
    job_name: str = Field(default="cloud_workbench_job")
    backend_id: str = Field(default="wukong_12q_grid")
    priority: int = Field(default=5, ge=1, le=10)
    opt_level: int = Field(default=3, ge=0, le=3)
    shots: int = Field(default=1024, ge=32, le=8192)
    mitigate_readout: bool = Field(default=True)
    payload: Dict[str, Any] = Field(default_factory=dict)
    run_sync: bool = Field(default=False)


class QecEvaluateRequest(BaseModel):
    code: str = Field(default="steane7")
    logical_state: str = Field(default="+")
    pauli: str = Field(default="Y")
    corrupted_qubit: int = Field(default=4, ge=0, le=8)
    include_threshold_curve: bool = Field(default=False)


class SurfaceCodeShotRequest(BaseModel):
    distance: int = Field(default=3, ge=3, le=9)
    injected_errors: Dict[str, str] = Field(default_factory=lambda: {"4": "Y"})
    decoder: str = Field(default="both", pattern="^(mwpm|union_find|both)$")


class SurfaceThresholdRequest(BaseModel):
    distances: List[int] = Field(default_factory=lambda: [3, 5, 7])
    error_rates: List[float] = Field(default_factory=lambda: [0.02, 0.05, 0.08, 0.11, 0.14])
    trials_per_point: int = Field(default=150, ge=30, le=1000)
    seed: int = Field(default=2026)


class SpacetimeQecRequest(BaseModel):
    distance: int = Field(default=3, ge=3, le=7)
    rounds: int = Field(default=3, ge=2, le=7)
    p_data: float = Field(default=0.02, ge=0.001, le=0.15)
    p_meas: float = Field(default=0.02, ge=0.001, le=0.15)
    trials: int = Field(default=200, ge=40, le=1000)
    seed: int = Field(default=2026)


class QkmsRequest(BaseModel):
    mode: str = Field(default="e91_distill", description="e91_distill | decoy_bb84")
    distance_km: float = Field(default=50.0, ge=1.0, le=200.0)
    pns_attack_active: bool = Field(default=False)
    eavesdrop_rate: float = Field(default=0.0, ge=0.0, le=1.0)


class PqcBenchmarkRequest(BaseModel):
    kem_variant: str = Field(default="ML-KEM-768")
    dsa_variant: str = Field(default="ML-DSA-44")
    tamper_ciphertext: bool = Field(default=False)
    tamper_receipt: bool = Field(default=False)
    include_constant_time_profile: bool = Field(default=False)
    physical_error_rate: float = Field(default=1e-3, ge=1e-5, le=5e-3)
    seed: int = Field(default=2026)


class HybridQkdPqcRequest(BaseModel):
    kem_variant: str = Field(default="ML-KEM-768")
    dsa_variant: str = Field(default="ML-DSA-44")
    distance_km: float = Field(default=50.0, ge=1.0, le=180.0)
    e91_pairs: int = Field(default=2000, ge=400, le=6000)
    eavesdrop_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    pns_attack_active: bool = Field(default=False)
    tamper_ciphertext: bool = Field(default=False)
    tamper_signature: bool = Field(default=False)
    seed: int = Field(default=2026)


class CppSimBenchmarkRequest(BaseModel):
    max_sv_qubits: int = Field(default=16, ge=8, le=20)
    stabilizer_qubits: int = Field(default=512, ge=64, le=1024)
    mps_qubits: int = Field(default=40, ge=8, le=64)


class AdvancedAlgorithmRequest(BaseModel):
    mode: str = Field(
        default="qpe",
        description="qpe | hhl | adapt_vqe | fermion_jw_bk | barren_plateau | error_mitigation | linear_xeb",
    )
    params: Dict[str, Any] = Field(default_factory=dict)


class QControlDispatchRequest(BaseModel):
    qasm_source: str = Field(
        default='OPENQASM 3.0;\ninclude "stdgates.inc";\nqubit[2] q;\nbit[2] c;\nh q[0];\ncx q[0], q[1];\nrz(pi/4) q[1];\nc[0] = measure q[0];\nc[1] = measure q[1];\n'
    )
    backend_id: str = Field(default="wukong_12q_grid")
    optimization_level: int = Field(default=3, ge=0, le=3)
    shots: int = Field(default=512, ge=64, le=4096)
    t1_us: float = Field(default=92.0, ge=10.0, le=500.0)
    t2_us: float = Field(default=48.0, ge=5.0, le=300.0)
    readout_error: float = Field(default=0.015, ge=0.0, le=0.2)
    seed: int = Field(default=2026)


class QvBenchmarkRequest(BaseModel):
    backend_id: str = Field(default="heron_12q_heavyhex")
    max_width: int = Field(default=4, ge=2, le=5)


class Qasm3SimulateRequest(BaseModel):
    qasm3: str = Field(..., description="OpenQASM 3.0 动态量子线路源码（支持中段测量、for循环、if/else前馈与自定义门）")
    shots: int = Field(default=1024, ge=16, le=8192)
    seed: int = Field(default=42)
    delay_t1_us: float = Field(default=0.0, ge=0.0, le=500.0)


class IRConvertRequest(BaseModel):
    source_format: str = Field(default="openqasm2", description="openqasm2 | openqasm3 | qiskit_json | pennylane_json | cirq_json")
    target_format: str = Field(default="openqasm3", description="openqasm2 | openqasm3 | qiskit_json | pennylane_json | cirq_json")
    content: Any = Field(..., description="待转换的量子线路源码或 JSON 字典")


class ApiKeyCreateRequest(BaseModel):
    tenant_id: str = Field(..., min_length=2, max_length=64)
    role: str = Field(default="researcher", pattern="^(researcher|admin)$")
    rate_limit_rpm: int = Field(default=120, ge=10, le=6000)


class BatchRuntimeRequest(BaseModel):
    pubs: List[Dict[str, Any]] = Field(..., min_length=1, max_length=32, description="List of Sampler/Estimator PUB workloads")
    backend_id: str = Field(default="wukong_12q_grid")
    opt_level: int = Field(default=3, ge=0, le=3)
    seed: int = Field(default=2026)


class WorkspaceCircuitCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160, description="Engineering circuit project name")
    description: str = Field(default="", max_length=2000)
    qasm: str = Field(..., min_length=8, description="OpenQASM 2.0 or 3.0 circuit source")
    backend_id: str = Field(default="wukong_12q_grid", max_length=64)
    tags: List[str] = Field(default_factory=list, max_length=12)

    @field_validator("name")
    @classmethod
    def _validate_non_blank_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Circuit name must not be blank or whitespace-only.")
        return stripped


class WorkspaceCircuitUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=2000)
    qasm: Optional[str] = Field(default=None, min_length=8)
    backend_id: Optional[str] = Field(default=None, max_length=64)
    tags: Optional[List[str]] = Field(default=None, max_length=12)

    @field_validator("name")
    @classmethod
    def _validate_optional_non_blank_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("Circuit name must not be blank or whitespace-only.")
        return stripped


class CompilerInspectRequest(BaseModel):
    qasm: str = Field(
        default='OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\nh q[0];\ncx q[0],q[3];\nccx q[0],q[1],q[3];',
        min_length=8,
        description="OpenQASM 2.0 or 3.0 source circuit",
    )
    backend_id: str = Field(default="wukong_12q_grid", max_length=64)
    opt_level: int = Field(default=3, ge=0, le=3)
    enable_zx: bool = Field(default=False)


class JobReplayRequest(BaseModel):
    backend_id: Optional[str] = Field(default=None, max_length=64)
    shots: Optional[int] = Field(default=None, ge=32, le=8192)
    opt_level: Optional[int] = Field(default=None, ge=0, le=3)
    priority: Optional[int] = Field(default=None, ge=1, le=10)
    run_sync: bool = Field(default=True)


class QuickBenchmarkRequest(BaseModel):
    backend_id: str = Field(default="wukong_12q_grid", max_length=64)
    shots: int = Field(default=512, ge=32, le=4096)
    opt_level: int = Field(default=3, ge=0, le=3)


class NoiseCompareRequest(BaseModel):
    qasm: str = Field(
        default='OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\nh q[0];\ncx q[0],q[1];\ncx q[1],q[2];\ncx q[2],q[3];',
        min_length=8,
        description="OpenQASM 2.0 or 3.0 circuit (1..8 qubits)",
    )
    shots: int = Field(default=1024, ge=64, le=16384)
    t1_us: float = Field(default=110.0, ge=5.0, le=10000.0)
    t2_us: float = Field(default=75.0, ge=3.0, le=10000.0)
    gate_1q_error: float = Field(default=0.001, ge=0.0, le=0.1)
    gate_2q_error: float = Field(default=0.015, ge=0.0, le=0.2)
    readout_error: float = Field(default=0.015, ge=0.0, le=0.25)
    enable_zne: bool = Field(default=True)


class CompilerConvertRequest(BaseModel):
    source_qasm: Optional[str] = Field(default=None, min_length=8)
    qasm: Optional[str] = Field(default=None, min_length=8)
    target_format: str = Field(default="qiskit", pattern="^(openqasm3|qiskit|cirq|pennylane)$")


class BusinessPortfolioRequest(BaseModel):
    assets: Optional[List[Dict[str, Any]]] = Field(default=None)
    csv_text: Optional[str] = Field(default=None)
    correlations: Optional[List[List[float]]] = Field(default=None)
    budget_k: int = Field(default=3, ge=1, le=10)
    risk_aversion: float = Field(default=0.5, ge=0.01, le=10.0)
    risk_free_rate: float = Field(default=0.02, ge=0.0, le=0.2)
    qaoa_layers: int = Field(default=2, ge=1, le=3)


class BusinessRoutingRequest(BaseModel):
    stops: Optional[List[Dict[str, Any]]] = Field(default=None)
    csv_text: Optional[str] = Field(default=None)
    num_vehicles: int = Field(default=2, ge=1, le=4)
    cvar_alpha: float = Field(default=0.25, ge=0.05, le=1.0)


class BusinessMaxCutRequest(BaseModel):
    edges: Optional[List[Dict[str, Any]]] = Field(default=None)
    csv_text: Optional[str] = Field(default=None)
    depths: List[int] = Field(default_factory=lambda: [1, 2])
    seed: int = Field(default=2026)


class BridgeDispatchRequest(BaseModel):
    qasm: Optional[str] = Field(default=None, description="OpenQASM 2.0/3.0 source (alias for qasm_source)")
    qasm_source: Optional[str] = Field(default=None, description="OpenQASM 2.0/3.0 source")
    backend_id: str = Field(default="wukong_12q_grid", max_length=64)
    opt_level: Optional[int] = Field(default=None, ge=0, le=3)
    optimization_level: Optional[int] = Field(default=None, ge=0, le=3)
    shots: int = Field(default=512, ge=64, le=4096)
    t1_us: float = Field(default=92.0, ge=10.0, le=500.0)
    t2_us: float = Field(default=48.0, ge=5.0, le=300.0)
    readout_error: float = Field(default=0.015, ge=0.0, le=0.2)
    seed: int = Field(default=2026)


class EcdlpShorRequest(BaseModel):
    preset_id: Optional[str] = Field(default=None, max_length=64)
    p: int = Field(default=11, ge=5, le=257)
    a: int = Field(default=0, ge=-257, le=257)
    b: int = Field(default=7, ge=-257, le=257)
    gx: int = Field(default=7, ge=0, le=256)
    gy: int = Field(default=8, ge=0, le=256)
    secret_d: int = Field(default=5, ge=1, le=512)
    register_bits: int = Field(default=4, ge=3, le=6)
    noise_prob: float = Field(default=0.0, ge=0.0, le=0.95)
    shots: int = Field(default=1024, ge=64, le=16384)


class GroverPowRequest(BaseModel):
    n_qubits: int = Field(default=12, ge=4, le=16)
    difficulty_zero_bits: int = Field(default=8, ge=1, le=24)
    header_seed: int = Field(default=20261209)
    max_iterations: int = Field(default=28, ge=1, le=128)


class FtqcBitcoinResourcesRequest(BaseModel):
    physical_error_rate: float = Field(default=0.0005, gt=0.0, le=0.05)
    cycle_time_ns: float = Field(default=400.0, ge=10.0, le=50000.0)
    target_logical_failure: float = Field(default=0.05, gt=0.0, le=0.5)
