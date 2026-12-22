/* 量盾 QShield PQC Enterprise v2.0 — Bitcoin secp256k1 / BIP-340 / BIP-360 P2QRH API Types
 * Aligned with backend contract (qs-btc-core):
 *   GET  /api/v1/bitcoin/status
 *   POST /api/v1/bitcoin/keygen-addresses
 *   POST /api/v1/bitcoin/audit-utxos
 *   POST /api/v1/bitcoin/hybrid-migrate
 */

import type { RiskSeverity } from "./qshield";

export type BtcPqcAlg = "ML-DSA-65" | "ML-DSA-44" | "SLH-DSA-128s";

export type BtcDestinationType =
  | "P2QRH-ML-DSA-65"
  | "P2QRH-ML-DSA-44"
  | "P2QRH-SLH-DSA-128s";

export type BtcTamperMode = "none" | "classical_sig" | "pqc_sig" | "sighash";

export interface BtcKatSuite {
  suite: string;
  passed: boolean;
  detail: string;
}

export interface BtcSchemeComparison {
  scheme: string;
  standard: string;
  pubkey_bytes: number;
  sig_bytes: number;
  segwit_vbytes: number;
  max_tx_per_4mb_block: number;
  quantum_safe: boolean;
  verify_us: number;
}

export interface BtcStatusResponse {
  engine_loaded: boolean;
  engine_name: string;
  kats_total: number;
  kats_passed: number;
  all_passed: boolean;
  kat_suites: BtcKatSuite[];
  scheme_comparison: BtcSchemeComparison[];
}

export interface BtcAddressFormat {
  format_id: string;
  label: string;
  address_or_script: string;
  pubkey_exposed_at_rest: boolean;
  at_rest_attack: string;
  in_transit_attack: string;
  risk_level: RiskSeverity;
  recommendation: string;
}

export interface BtcKeygenRequest {
  private_key_hex?: string | null;
  pqc_alg: BtcPqcAlg;
}

export interface BtcKeygenResponse {
  private_key_hex: string;
  compressed_pubkey_hex: string;
  xonly_pubkey_hex: string;
  hash160_hex: string;
  pqc_alg: string;
  pqc_pubkey_bytes: number;
  pqc_commitment_sha3_256: string;
  formats: BtcAddressFormat[];
}

export interface BtcUtxoInput {
  label?: string;
  script_type: string;
  address?: string;
  btc_amount: number;
  address_reused?: boolean;
}

export interface BtcAuditRequest {
  utxos?: BtcUtxoInput[] | null;
  qpu_shor_time_sec: number;
  mempool_congestion_multiplier: number;
}

export interface BtcAuditSummary {
  total_btc: number;
  at_rest_vulnerable_btc: number;
  mempool_snipe_vulnerable_btc: number;
  quantum_safe_btc: number;
  portfolio_risk_score: number;
  mempool_snipe_probability: number;
}

export interface BtcMempoolRacePoint {
  shor_runtime_sec: number;
  normal_mempool_snipe_prob: number;
  congested_mempool_snipe_prob: number;
}

export interface BtcAuditFinding {
  label: string;
  script_type: string;
  address: string;
  btc_amount: number;
  exposure_class: string;
  risk_level: RiskSeverity;
  shor_exposed_now: boolean;
  snipe_prob_on_spend: number;
  migration_action: string;
}

export interface BtcAuditResponse {
  summary: BtcAuditSummary;
  mempool_race_curve: BtcMempoolRacePoint[];
  findings: BtcAuditFinding[];
}

export interface BtcMigrateRequest {
  utxo_txid: string;
  vout: number;
  amount_btc: number;
  destination_type: BtcDestinationType;
  tamper_mode: BtcTamperMode;
}

export interface BtcWeightMetrics {
  legacy_vbytes: number;
  hybrid_witness_wu: number;
  hybrid_vbytes: number;
  fee_sats_at_10_sat_vb: number;
  sign_time_ms: number;
  verify_time_ms: number;
}

export interface BtcMigrateResponse {
  migration_id: string;
  destination_type: string;
  destination_address?: string;
  sighash_sha256d_hex: string;
  classical_scheme: string;
  classical_sig_hex: string;
  classical_sig_bytes: number;
  classical_verified: boolean;
  pqc_scheme: string;
  pqc_pubkey_bytes: number;
  pqc_sig_bytes: number;
  pqc_sig_preview_hex: string;
  pqc_verified: boolean;
  commit_reveal_sha3_anchor: string;
  overall_verified: boolean;
  tamper_mode: BtcTamperMode | string;
  tamper_intercepted: boolean;
  error_code: string | null;
  weight_metrics: BtcWeightMetrics;
  /** Populated client-side with the HTTP status (200 expected even for tamper). */
  http_status?: number;
  message_zh?: string;
}
