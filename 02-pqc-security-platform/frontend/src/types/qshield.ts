/* 量盾 QShield PQC Enterprise v2.0 — Frozen Backend API Type Definitions */

export type RiskSeverity = "CRITICAL" | "HIGH" | "MEDIUM" | "SAFE" | string;

export interface AuditEventItem {
  seq: number;
  id: string;
  timestamp: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string;
  detail_zh: string;
  prev_hash: string;
  entry_hash: string;
}

export interface OverviewSummary {
  product: string;
  version: string;
  pqc_readiness_score: number;
  readiness_grade: string;
  managed_keys_total: number;
  managed_keys_active: number;
  managed_keys_revoked: number;
  vulnerable_findings_count: number;
  critical_findings_count: number;
  high_findings_count: number;
  medium_findings_count: number;
  safe_findings_count: number;
  total_scans: number;
  active_certs_count: number;
  revoked_certs_count: number;
  audit_chain: {
    valid: boolean;
    entries_count: number;
    head_hash: string;
    checked_at: string;
  };
  native_core: {
    loaded: boolean;
    version: string;
    engines_ready: number;
    engines_total: number;
    simd_isa: string;
    threads: number;
    self_test_passed: boolean;
  };
  algorithm_distribution: Array<{
    category: string;
    risk: RiskSeverity;
    count: number;
    algorithms: string[];
  }>;
  compliance_progress: Array<{
    standard: string;
    score: number;
    status: string;
    deadline: string;
  }>;
  recent_events: AuditEventItem[];
}

export interface ThreatMatrixEntry {
  algorithm: string;
  family: string;
  quantum_attack: string;
  classical_bits: number;
  post_quantum_bits: number;
  logical_qubits: number;
  physical_qubits: number;
  estimated_break_hours: number;
  risk_level: RiskSeverity;
  replacement: string;
}

export interface ComplianceAssessResponse {
  readiness_score: number;
  readiness_grade: string;
  mosca: {
    x_shelf_life_years: number;
    y_migration_years: number;
    z_crqc_horizon_years: number;
    x_plus_y: number;
    margin_years: number;
    hndl_at_risk: boolean;
    urgency_level: string;
    urgency_score: number;
    summary_zh: string;
  };
  frameworks: Array<{
    id: string;
    name: string;
    score: number;
    status: string;
    controls_passed: number;
    controls_total: number;
    target_year: number | string;
    notes_zh: string;
  }>;
  threat_matrix: ThreatMatrixEntry[];
  roadmap: Array<{
    phase: string;
    priority: string;
    title: string;
    action: string;
    impact_score: number;
  }>;
}

export interface ScannerPresetSnippet {
  id: string;
  title: string;
  filename: string;
  language: string;
  description: string;
  content: string;
}

export interface ScannerPresetCert {
  id: string;
  title: string;
  description: string;
  pem_text: string;
}

export interface ScannerPresetsResponse {
  snippets: ScannerPresetSnippet[];
  certs: ScannerPresetCert[];
}

export interface ScanFinding {
  id: string;
  file_path: string;
  line: number;
  column: number;
  algorithm: string;
  category: string;
  severity: RiskSeverity;
  quantum_threat: string;
  rationale_zh: string;
  recommended_algorithm: string;
  matched_line: string;
  patch_before: string;
  patch_after: string;
  cwe: string;
}

export interface ScanReport {
  scan_id: string;
  source_type: string;
  target: string;
  created_at: string;
  files_scanned: number;
  lines_scanned: number;
  elapsed_ms: number;
  hndl_risk_score: number;
  summary: {
    total: number;
    critical: number;
    high: number;
    medium: number;
    safe: number;
  };
  findings: ScanFinding[];
}

export interface CertInspectResult {
  valid_pem: boolean;
  pem_type: string;
  subject: string;
  issuer: string;
  serial_number: string;
  not_before: string;
  not_after: string;
  public_key_algorithm: string;
  key_size_bits: number;
  signature_algorithm: string;
  sha256_fingerprint: string;
  quantum_risk: RiskSeverity;
  quantum_vulnerable: boolean;
  attack_vector: string;
  recommended_replacement: string;
  migration_guidance_zh: string;
}

export interface KmsKeyVersion {
  version: number;
  fingerprint_sha256: string;
  pk_bytes: number;
  status: string;
  created_at: string;
}

export interface KmsKeyItem {
  key_id: string;
  alias: string;
  algorithm: string;
  purpose: string;
  status: string;
  current_version: number;
  versions_count: number;
  nist_level: string | number;
  pk_bytes: number;
  sk_bytes: number;
  fingerprint_sha256: string;
  public_key_hex: string;
  public_key_preview: string;
  created_at: string;
  updated_at: string;
  description: string;
  versions: KmsKeyVersion[];
}

export interface KmsAuditVerifyResponse {
  valid: boolean;
  entries_checked: number;
  broken_at_seq: number | null;
  genesis_hash: string;
  head_hash: string;
  verified_at: string;
  message_zh: string;
}

export interface HybridEnvelopePayload {
  x25519_ephemeral_pk_hex: string;
  mlkem_ciphertext_b64: string;
  nonce_hex: string;
  ciphertext_b64: string;
  auth_tag_hex: string;
}

export interface EnvelopeEncryptResponse {
  envelope_id: string;
  key_id: string;
  key_alias: string;
  key_version: number;
  algorithm: string;
  aad: string;
  envelope: HybridEnvelopePayload;
  byte_breakdown: {
    plaintext_bytes: number;
    x25519_pk_bytes: number;
    mlkem_ct_bytes: number;
    nonce_bytes: number;
    ciphertext_bytes: number;
    auth_tag_bytes: number;
    total_envelope_bytes: number;
  };
  elapsed_us: number;
  native_cpp20: boolean;
}

export interface EnvelopeDecryptResponse {
  verified: boolean;
  authenticated: boolean;
  plaintext?: string;
  key_id?: string;
  key_version?: number;
  error_code?: string;
  tampered_target?: string;
  elapsed_us: number;
  native_cpp20?: boolean;
  message_zh: string;
  http_status: number;
}

export interface GatewaySignResponse {
  key_id: string;
  key_alias: string;
  key_version: number;
  algorithm: string;
  message_sha3_256: string;
  signature_b64: string;
  signature_bytes: number;
  public_key_hex: string;
  elapsed_us: number;
  native_cpp20: boolean;
}

export interface GatewayVerifyResponse {
  verified: boolean;
  algorithm: string;
  key_id?: string;
  message_sha3_256: string;
  elapsed_us: number;
  native_cpp20: boolean;
  message_zh: string;
}

export interface TlsHandshakeProfile {
  id: string;
  name: string;
  quantum_safe: boolean;
  kex_algorithm: string;
  sig_algorithm: string;
  client_hello_bytes: number;
  server_hello_bytes: number;
  cert_chain_bytes: number;
  total_handshake_bytes: number;
  tcp_packets_needed: number;
  mtu_fragmentation_risk: string;
  steps_us: {
    client_keygen_us: number;
    server_encaps_us: number;
    server_sign_us: number;
    client_decaps_us: number;
    client_verify_us: number;
    total_crypto_us: number;
  };
  overhead_ratio_vs_classical: number;
}

export interface TlsHandshakeResponse {
  iterations: number;
  mtu_bytes: number;
  native_cpp20: boolean;
  profiles: TlsHandshakeProfile[];
}

export interface PkiCertItem {
  cert_id: string;
  serial_number: string;
  tier: string;
  common_name: string;
  organization: string;
  sans: string[];
  issuer_cert_id: string | null;
  issuer_cn: string;
  key_algorithm: string;
  signature_algorithm: string;
  status: string;
  not_before: string;
  not_after: string;
  validity_days: number;
  public_key_bytes: number;
  signature_bytes: number;
  fingerprint_sha256: string;
  signature_hex_preview: string;
  pem_block: string;
  created_at: string;
  revoked_at: string | null;
}

export interface PkiVerifyChainResponse {
  valid: boolean;
  cert_id: string;
  chain_length: number;
  revoked_in_chain: boolean;
  failure_reason_zh: string | null;
  links: Array<{
    cert_id: string;
    tier: string;
    common_name: string;
    issuer_cn: string;
    signature_algorithm: string;
    status: string;
    signature_valid: boolean;
    validity_window_ok: boolean;
    verified: boolean;
  }>;
  elapsed_us: number;
  message_zh: string;
}

export interface SystemDoctorResponse {
  status: string;
  version: string;
  native_core: {
    loaded: boolean;
    dll_path: string;
    version: string;
    avx2: boolean;
    fma: boolean;
    openmp: boolean;
    threads: number;
    engines_ready: number;
    engines_total: number;
    engines: Array<{
      id: string;
      name: string;
      standard: string;
      ready: boolean;
      self_test_passed: boolean;
      detail: string;
    }>;
  };
  kat_self_tests: Array<{
    name: string;
    passed: boolean;
    detail: string;
  }>;
  database: Record<string, unknown>;
  audit_chain: {
    valid: boolean;
    entries_checked?: number;
    entries_count?: number;
    head_hash?: string;
    message_zh?: string;
  };
  web_dist: Record<string, unknown>;
}

export interface BenchmarkEngineResult {
  algorithm: string;
  category: string;
  nist_level: string | number;
  keygen_us: number;
  op1_name: string;
  op1_us: number;
  op2_name: string;
  op2_us: number;
  ops_per_sec: number;
  pk_bytes: number;
  sk_bytes: number;
  ct_or_sig_bytes: number;
  native_cpp20: boolean;
}

export interface BenchmarkSuiteResponse {
  engine_version: string;
  simd_isa: string;
  threads: number;
  total_elapsed_ms: number;
  results: BenchmarkEngineResult[];
  classical_baseline: Array<{
    algorithm: string;
    category: string;
    pk_bytes: number;
    ct_or_sig_bytes: number;
    keygen_us?: number;
    op_us?: number;
    ops_per_sec?: number;
    quantum_safe?: boolean;
  }>;
}
