export type ThemeMode = "dark" | "light";

export type WorkspaceId = "overview" | "studio" | "runtime" | "qec" | "solvers" | "cryptanalysis" | "system";

export const WORKSPACE_IDS: WorkspaceId[] = ["overview", "studio", "runtime", "qec", "solvers", "cryptanalysis", "system"];

export type GateType =
  | "h"
  | "x"
  | "y"
  | "z"
  | "s"
  | "t"
  | "sx"
  | "rx"
  | "ry"
  | "rz"
  | "cx"
  | "cz"
  | "swap"
  | "ccx";

export interface CircuitOp {
  id: string;
  name: GateType;
  targets: number[];
  controls: number[];
  params: number[];
}

export interface BasisEntry {
  index: number;
  bitstring: string;
  re: number;
  im: number;
  prob: number;
  amplitude: number;
  phase: number;
}

export interface BlochCoord {
  qubit: number;
  x: number;
  y: number;
  z: number;
  purity: number;
  p0: number;
  p1: number;
}

export interface CircuitSnapshot {
  step: number;
  op: CircuitOp | null;
  basis: BasisEntry[];
  bloch: BlochCoord[];
}

export interface QubitCalibrationSpec {
  qubit_id: number;
  freq_ghz: number;
  t1_us: number;
  t2_us: number;
  error_1q: number;
  readout_error: number;
  readout_e01: number;
  readout_e10: number;
  gate_1q_ns: number;
  pi_pulse_amp: number;
  x_pos: number;
  y_pos: number;
}

export interface CouplerCalibrationSpec {
  u: number;
  v: number;
  error_2q: number;
  gate_2q_ns: number;
  cx_fidelity: number;
}

export interface QpuBackendProfile {
  backend_id: string;
  title: string;
  modality: string;
  num_qubits: number;
  status: string;
  queue_depth: number;
  description?: string;
  summary: {
    avg_t1_us: number;
    avg_t2_us: number;
    avg_1q_fidelity: number;
    avg_2q_fidelity: number;
    avg_readout_error: number;
  };
  qubits: QubitCalibrationSpec[];
  couplers: CouplerCalibrationSpec[];
}

export interface SavedCircuit {
  id: string;
  name: string;
  description: string;
  qasm: string;
  backend_id: string;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface TranspilerPassDelta {
  pass_name: string;
  depth_before: number;
  depth_after: number;
  gates_before: number;
  gates_after: number;
  two_qubit_after: number;
  elapsed_ms?: number;
  note?: string;
}

export interface TranspilerMetrics {
  depth: number;
  total_gates: number;
  two_qubit_gates: number;
  t_count: number;
  swaps?: number;
}

export interface TranspilerInspectResponse {
  backend_id: string;
  opt_level: number;
  enable_zx: boolean;
  original: TranspilerMetrics;
  compiled: TranspilerMetrics;
  inserted_swaps: number;
  estimated_fidelity: number;
  initial_layout: number[];
  final_layout: number[];
  virtual_z_gates: number;
  total_duration_ns: number;
  compiled_qasm: string;
  pass_breakdown: TranspilerPassDelta[];
  zx_reduction?: {
    applied: boolean;
    t_count_before: number;
    t_count_after: number;
    two_qubit_before: number;
    two_qubit_after: number;
  };
}

export interface NoiseCompareRequest {
  qasm: string;
  shots?: number;
  t1_us?: number;
  t2_us?: number;
  gate_1q_error?: number;
  gate_2q_error?: number;
  readout_error?: number;
  enable_zne?: boolean;
}

export interface NoiseCompareResponse {
  num_qubits: number;
  num_gates: number;
  shots: number;
  enable_zne: boolean;
  engine: string;
  noise_model: {
    t1_us: number;
    t2_us: number;
    effective_t2_us: number;
    gate_1q_error: number;
    gate_2q_error: number;
    readout_error: number;
  };
  ideal_probabilities: Record<string, number>;
  noisy_probabilities: Record<string, number>;
  zne_probabilities: Record<string, number>;
  comparison_bars: Array<{ bitstring: string; ideal: number; noisy: number; zne: number }>;
  metrics: {
    ideal_fidelity: number;
    noisy_state_fidelity: number;
    noisy_purity: number;
    noisy_entropy_bits: number;
    noisy_tvd: number;
    noisy_hellinger_fidelity: number;
    zne_tvd: number;
    zne_hellinger_fidelity: number;
    zne_error_reduction_factor: number;
    ideal_parity_z: number;
    noisy_parity_z: number;
    zne_parity_z: number;
  };
  fold_curve: Array<{
    scale_factor: number;
    num_gates: number;
    parity_expectation: number;
    state_fidelity: number;
    purity: number;
  }>;
  elapsed_ms: number;
}

export type CompilerConvertTarget = "openqasm3" | "qiskit" | "cirq" | "pennylane";

export interface CompilerConvertResponse {
  source_format: string;
  target_format: CompilerConvertTarget;
  language: "openqasm3" | "python";
  code: string;
  ir_json: Record<string, unknown> | null;
  num_qubits: number;
  gate_count: number;
  depth: number;
  two_qubit_gates: number;
  verified_equivalent: boolean;
  equivalence_fidelity: number;
  elapsed_ms: number;
}

export interface BusinessPortfolioResponse {
  solver: string;
  num_assets: number;
  budget_k: number;
  risk_aversion: number;
  assets: Array<{
    symbol: string;
    expected_return: number;
    volatility: number;
    selected: boolean;
    weight: number;
  }>;
  selected_portfolio: {
    bitstring: string;
    symbols: string[];
    weights: Record<string, number>;
    expected_return: number;
    portfolio_risk: number;
    sharpe_ratio: number;
    qubo_objective: number;
    qaoa_probability: number;
  };
  exact_optimum: {
    bitstring: string;
    symbols: string[];
    expected_return: number;
    portfolio_risk: number;
    sharpe_ratio: number;
    qubo_objective: number;
  };
  matches_exact_optimum: boolean;
  efficient_frontier: Array<{
    risk: number;
    expected_return: number;
    sharpe_ratio: number;
    symbols: string[];
    is_selected: boolean;
    is_exact_optimal: boolean;
  }>;
  csv_export: string;
  elapsed_ms: number;
}

export interface BusinessRoutingResponse {
  solver: string;
  depot: { id: string; x: number; y: number };
  num_stops: number;
  num_vehicles: number;
  stops: Array<{
    id: string;
    x: number;
    y: number;
    demand: number;
    is_depot: boolean;
    vehicle: number | null;
  }>;
  routes: Array<{
    vehicle_id: number;
    stop_ids: string[];
    coordinates: Array<[number, number]>;
    distance: number;
    total_demand: number;
  }>;
  total_distance: number;
  greedy_baseline_distance: number;
  exact_optimal_distance: number;
  savings_pct: number;
  matches_exact_optimum: boolean;
  cvar_qaoa_probability: number;
  bounds: { min_x: number; max_x: number; min_y: number; max_y: number };
  elapsed_ms: number;
}

export interface BusinessMaxCutResponse {
  solver: string;
  num_nodes: number;
  num_edges: number;
  nodes: Array<{
    index: number;
    id: string;
    partition: "A" | "B";
    bit: 0 | 1;
    x: number;
    y: number;
  }>;
  edges: Array<{
    u: string;
    v: string;
    u_idx: number;
    v_idx: number;
    weight: number;
    is_cut: boolean;
  }>;
  set_a: string[];
  set_b: string[];
  cut_bitstring: string;
  qaoa_cut_value: number;
  exact_max_cut: number;
  random_baseline_cut: number;
  approximation_ratio: number;
  qaoa_expected_cut: number;
  depth_progression: Array<{
    depth_p: number;
    expected_cut: number;
    approximation_ratio: number;
    optimal_prob: number;
  }>;
  elapsed_ms: number;
}

export interface CloudJobRecord {
  job_id: string;
  job_name: string;
  job_type: string;
  backend_id: string;
  priority: number;
  status: string;
  elapsed_ms?: number;
  created_at?: string;
  payload?: Record<string, unknown>;
  result?: Record<string, unknown>;
}

export interface CloudTelemetrySnapshot {
  version: string;
  http_requests_total: number;
  qasm3_dynamic_runs: number;
  ws_active_connections: number;
  storage: { db_driver: string; total_jobs: number; active_tenants: number };
  cache: { cache_backend: string; cache_hits: number; cache_misses: number; cache_hit_rate: number };
}

export interface BatchPubInput {
  pub_id: string;
  primitive: "sampler" | "estimator";
  qasm: string;
  shots: number;
  observablesText: string;
  executionMode: "auto" | "stabilizer" | "statevector" | "density_matrix";
}

export interface BatchPubResult {
  pub_id: string;
  primitive: "sampler" | "estimator";
  num_qubits: number;
  num_ops: number;
  is_clifford: boolean;
  compile_cache_hit: boolean;
  routed_engine: string;
  compilation: {
    cache_key: string;
    inserted_swaps: number;
    estimated_fidelity: number;
    compiled_depth: number;
    virtual_z_gates: number;
  };
  counts?: Record<string, number>;
  expectation_value?: number;
  observable_terms?: Array<{ pauli: string; coeff: number; expectation: number }>;
  noisy_telemetry?: { purity: number; state_fidelity_vs_ideal: number; trace: number };
  trace_spans_ms: { parse_ms: number; compile_ms: number; exec_ms: number };
}

export interface BatchRuntimeResponse {
  runtime: string;
  backend_id: string;
  opt_level: number;
  total_pubs: number;
  compile_cache_hits: number;
  compile_cache_hit_ratio: number;
  engine_routing_histogram: Record<string, number>;
  total_batch_ms: number;
  results: BatchPubResult[];
}

export type SolverDomainId = "chemistry" | "optimization" | "many_body" | "mitigation";

export interface SolverParamSpec {
  name: string;
  label: string;
  type: "number" | "integer" | "select" | "boolean";
  default: number | string | boolean;
  min?: number;
  max?: number;
  step?: number;
  options?: string[];
}

export interface SolverCatalogItem {
  mode: string;
  domain: SolverDomainId;
  title: string;
  summary: string;
  engine: string;
  qubits_label: string;
  params: SolverParamSpec[];
}

export interface SimulatorFabricBackend {
  id: string;
  name: string;
  max_qubits: number;
  ready: boolean;
}

export interface SystemDoctorReport {
  version: string;
  status: string;
  healthy?: boolean;
  pure_software_mode?: boolean;
  uptime_sec?: number;
  cpu_logical_cores?: number;
  cpp_native_loaded: boolean;
  engine_version: string;
  avx2_fma: boolean;
  openmp: boolean;
  symbols_loaded: number;
  symbols_total: number;
  symbols: Array<{ name: string; domain?: string; available: boolean }>;
  storage: { db_driver: string; total_jobs: number; active_tenants: number; saved_circuits?: number };
  cache: { cache_backend: string; cache_hits: number; cache_misses: number; cache_hit_rate: number };
  simulator_fabric?: {
    pure_software_ready: boolean;
    engines_loaded: number;
    engines_total: number;
    backends: SimulatorFabricBackend[];
  };
  rate_limiter?: { active_buckets: number; default_rpm: number };
  benchmark_summary?: Record<string, any> | null;
  audit_events?: Array<{ id?: number; method: string; path: string; status_code: number; elapsed_ms?: number; created_at?: string }>;
}

export interface SurfaceCodeLayout {
  distance: number;
  num_data_qubits: number;
  data_qubits?: Array<{ id: number; row: number; col: number }>;
  data_coords?: Array<[number, number]>;
  z_plaquettes: Array<{ id: number; row: number; col: number; qubits: number[]; is_boundary?: boolean }>;
  x_plaquettes: Array<{ id: number; row: number; col: number; qubits: number[]; is_boundary?: boolean }>;
}

export interface SurfaceDecoderChain {
  u: number;
  v: number;
  to_boundary?: boolean;
  qubits: number[];
  weight: number;
}

export interface SurfaceDecoderOutcome {
  decoder: string;
  elapsed_us: number;
  x_correction_qubits: number[];
  z_correction_qubits: number[];
  x_chains?: SurfaceDecoderChain[];
  z_chains?: SurfaceDecoderChain[];
  logical_x_error: boolean;
  logical_z_error: boolean;
  logical_preserved: boolean;
}

export interface SurfaceCodeShotResponse {
  layout: SurfaceCodeLayout;
  injected_errors: Record<string, string>;
  triggered_z_stabilizers: number[];
  triggered_x_stabilizers: number[];
  decoders: { mwpm?: SurfaceDecoderOutcome; union_find?: SurfaceDecoderOutcome };
}

// ---- v9.0 Quantum Cryptanalysis: Shor ECDLP / Grover PoW / FTQC Bitcoin resources ----

/** Affine point on E(F_p); `null` / missing coordinates encode the point at infinity O. */
export interface EcPoint {
  x: number | null;
  y: number | null;
  infinity?: boolean;
}

export interface EcdlpShorRequest {
  preset_id?: string | null;
  p: number;
  a: number;
  b: number;
  gx: number;
  gy: number;
  secret_d: number;
  register_bits: number;
  noise_prob: number;
  shots: number;
}

export interface EcdlpShorPeak {
  j1: number;
  j2: number;
  probability: number;
  candidate_d: number | null;
  valid_key: boolean;
  k1_mod_r?: number;
  k2_mod_r?: number;
  estimated_shots?: number;
}

export interface EcdlpShorResponse {
  engine: string;
  curve: {
    p: number;
    a: number;
    b: number;
    equation: string;
    group_order: number;
    subgroup_order_r: number;
    generator: EcPoint;
    public_key_Q: EcPoint;
    curve_points: EcPoint[];
  };
  quantum_circuit: {
    register_bits_m: number;
    total_qubits: number;
    hilbert_dim: number;
    noise_prob: number;
    /** e.g. "j1 + d * j2 ≡ 0 (mod r)" as reported by the C++20 engine */
    ridge_equation?: string;
  };
  /** 2^m x 2^m marginal interference probability matrix, indexed [j1][j2]. */
  qft2d_heatmap: number[][];
  top_peaks: EcdlpShorPeak[];
  secret_d: number;
  recovered_d: number | null;
  verified: boolean;
  success_probability: number;
  elapsed_ms: number;
}

export interface GroverPowRequest {
  n_qubits: number;
  difficulty_zero_bits: number;
  header_seed: number;
  max_iterations: number;
}

export interface GroverPowTrajectoryPoint {
  iteration: number;
  target_probability: number;
  classical_cumulative_prob: number;
}

export interface GroverPowNonce {
  nonce: number;
  nonce_hex: string;
  digest_bits: string;
  probability: number;
}

export interface GroverPowResponse {
  engine: string;
  n_qubits: number;
  search_space_N: number;
  difficulty_zero_bits: number;
  matching_solutions_M: number;
  optimal_iterations: number;
  classical_single_try_prob: number;
  quantum_peak_prob: number;
  quadratic_speedup_factor: number;
  trajectory: GroverPowTrajectoryPoint[];
  winning_nonces: GroverPowNonce[];
  elapsed_ms: number;
}

export interface FtqcBitcoinRequest {
  physical_error_rate: number;
  cycle_time_ns: number;
  target_logical_failure: number;
}

export interface FtqcArchitectureEstimate {
  arch_id: string;
  arch_name: string;
  code_distance_d: number;
  logical_qubits: number;
  toffoli_gates: number;
  t_factories: number;
  physical_qubits: number;
  break_time_sec: number;
  break_time_hours: number;
  breaks_static_p2pk_p2tr: boolean;
  breaks_mempool_600s: boolean;
  breaks_congestion_3600s: boolean;
}

export interface FtqcTargetComparison {
  target: string;
  algorithm: string;
  classical_security_bits: number;
  quantum_security_bits: number;
  logical_qubits: number | null;
  physical_qubits_surface: number | null;
  physical_qubits_qldpc: number | null;
  estimated_runtime_sec: number | null;
  threat_level: string;
}

export interface FtqcTimelinePoint {
  physical_error_rate: number;
  surface_qubits: number;
  qldpc_qubits: number;
  surface_break_sec: number;
  qldpc_break_sec: number;
}

export interface FtqcBitcoinResponse {
  bitcoin_mempool_window_sec: number;
  congestion_window_sec: number;
  architectures: FtqcArchitectureEstimate[];
  targets_comparison: FtqcTargetComparison[];
  timeline_curve: FtqcTimelinePoint[];
  engine?: string;
  elapsed_ms?: number;
}

/** Marks whether a response came from the live C++20 gateway or the in-browser exact fallback. */
export type ResultSource = "live" | "offline";
