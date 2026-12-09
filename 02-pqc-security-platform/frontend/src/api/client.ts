import type {
  AuditEventItem,
  BenchmarkSuiteResponse,
  CertInspectResult,
  ComplianceAssessResponse,
  EnvelopeDecryptResponse,
  EnvelopeEncryptResponse,
  GatewaySignResponse,
  GatewayVerifyResponse,
  HybridEnvelopePayload,
  KmsAuditVerifyResponse,
  KmsKeyItem,
  OverviewSummary,
  PkiCertItem,
  PkiVerifyChainResponse,
  ScanReport,
  ScannerPresetsResponse,
  SystemDoctorResponse,
  TlsHandshakeResponse,
} from "../types/qshield";

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    ...init,
  });
  const text = await res.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { detail: text };
    }
  }
  if (!res.ok) {
    const obj = parsed as Record<string, unknown> | null;
    const detailVal = obj?.detail;
    const detailArrMsg = Array.isArray(detailVal)
      ? detailVal
          .map((d) =>
            d && typeof d === "object" && "msg" in d
              ? String((d as Record<string, unknown>).msg)
              : String(d)
          )
          .join("; ")
      : "";
    const msg =
      (obj?.message_zh as string) ||
      (typeof detailVal === "string"
        ? detailVal
        : detailArrMsg ||
          ((detailVal as Record<string, unknown> | undefined)?.message_zh as string)) ||
      `请求失败 (${res.status})`;
    throw new Error(msg);
  }
  return parsed as T;
}

export const qshieldApi = {
  getOverviewSummary: () => apiJson<OverviewSummary>("/api/v1/overview/summary"),

  assessCompliance: (payload: {
    data_shelf_life_years: number;
    migration_years: number;
    crqc_horizon_years: number;
    scan_id?: string;
    org_sector?: string;
  }) =>
    apiJson<ComplianceAssessResponse>("/api/v1/compliance/assess", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getScannerPresets: () => apiJson<ScannerPresetsResponse>("/api/v1/scanner/presets"),

  scanSnippet: (payload: {
    filename: string;
    language?: string;
    content: string;
    persist?: boolean;
  }) =>
    apiJson<ScanReport>("/api/v1/scanner/scan-snippet", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  scanWorkspace: (payload: {
    target_subdir?: string;
    max_files?: number;
    persist?: boolean;
  }) =>
    apiJson<ScanReport>("/api/v1/scanner/scan-workspace", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  inspectCert: (pem_text: string) =>
    apiJson<CertInspectResult>("/api/v1/scanner/inspect-cert", {
      method: "POST",
      body: JSON.stringify({ pem_text }),
    }),

  listScans: () =>
    apiJson<{ items: ScanReport[]; total: number }>("/api/v1/scanner/scans"),

  getScan: (scanId: string) =>
    apiJson<ScanReport>(`/api/v1/scanner/scans/${encodeURIComponent(scanId)}`),

  exportScanUrl: (scanId: string, format: "cyclonedx" | "csv" | "markdown") =>
    `/api/v1/scanner/scans/${encodeURIComponent(scanId)}/export?format=${format}`,

  listKmsKeys: () =>
    apiJson<{ items: KmsKeyItem[]; total: number }>("/api/v1/kms/keys"),

  createKmsKey: (payload: {
    alias: string;
    algorithm: string;
    purpose?: string;
    description?: string;
  }) =>
    apiJson<KmsKeyItem>("/api/v1/kms/keys", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  rotateKmsKey: (keyId: string, reason?: string) =>
    apiJson<{
      key: KmsKeyItem;
      rotated_from_version: number;
      rotated_to_version: number;
      audit_entry_hash: string;
    }>(`/api/v1/kms/keys/${encodeURIComponent(keyId)}/rotate`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || "例行抗量子密钥版本轮换" }),
    }),

  revokeKmsKey: (keyId: string, reason?: string) =>
    apiJson<{ key: KmsKeyItem; audit_entry_hash: string }>(
      `/api/v1/kms/keys/${encodeURIComponent(keyId)}/revoke`,
      {
        method: "POST",
        body: JSON.stringify({ reason: reason || "安全策略触发吊销" }),
      }
    ),

  listKmsAudit: (limit = 50) =>
    apiJson<{ items: AuditEventItem[]; total: number; chain_valid: boolean }>(
      `/api/v1/kms/audit?limit=${limit}`
    ),

  verifyKmsAudit: () =>
    apiJson<KmsAuditVerifyResponse>("/api/v1/kms/audit/verify"),

  envelopeEncrypt: (payload: {
    plaintext: string;
    aad?: string;
    key_id?: string;
  }) =>
    apiJson<EnvelopeEncryptResponse>("/api/v1/gateway/envelope/encrypt", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  envelopeDecrypt: async (payload: {
    key_id: string;
    key_version?: number;
    aad?: string;
    envelope: HybridEnvelopePayload;
    tamper_byte_index?: number;
    tamper_target?: string;
  }): Promise<EnvelopeDecryptResponse> => {
    const res = await fetch("/api/v1/gateway/envelope/decrypt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const text = await res.text();
    let parsed: Record<string, unknown> = {};
    if (text) {
      try {
        parsed = JSON.parse(text) as Record<string, unknown>;
      } catch {
        parsed = { message_zh: text };
      }
    }
    const detail =
      parsed.detail && typeof parsed.detail === "object"
        ? (parsed.detail as Record<string, unknown>)
        : parsed;
    return {
      verified: Boolean(detail.verified),
      authenticated: Boolean(detail.authenticated),
      plaintext: detail.plaintext as string | undefined,
      key_id: detail.key_id as string | undefined,
      key_version: detail.key_version as number | undefined,
      error_code: detail.error_code as string | undefined,
      tampered_target: detail.tampered_target as string | undefined,
      elapsed_us: Number(detail.elapsed_us || 0),
      native_cpp20: detail.native_cpp20 as boolean | undefined,
      message_zh:
        (detail.message_zh as string) ||
        (typeof parsed.detail === "string" ? parsed.detail : "") ||
        (res.ok ? "解密并通过 AEAD 完整性校验" : "认证标签校验失败，已拒绝解密"),
      http_status: res.status,
    };
  },

  gatewaySign: (payload: {
    message: string;
    key_id?: string;
    algorithm?: string;
  }) =>
    apiJson<GatewaySignResponse>("/api/v1/gateway/sign", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  gatewayVerify: (payload: {
    message: string;
    signature_b64: string;
    key_id?: string;
    key_version?: number;
    public_key_hex?: string;
    algorithm?: string;
  }) =>
    apiJson<GatewayVerifyResponse>("/api/v1/gateway/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  tlsHandshake: (payload: { iterations?: number; mtu_bytes?: number }) =>
    apiJson<TlsHandshakeResponse>("/api/v1/gateway/tls-handshake", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listPkiCerts: () =>
    apiJson<{ items: PkiCertItem[]; total: number; crl_count: number }>(
      "/api/v1/pki/certs"
    ),

  issuePkiCert: (payload: {
    common_name: string;
    organization?: string;
    sans?: string[];
    key_algorithm?: string;
    issuer_cert_id?: string;
    validity_days?: number;
  }) =>
    apiJson<PkiCertItem>("/api/v1/pki/issue", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  verifyPkiChain: (cert_id: string) =>
    apiJson<PkiVerifyChainResponse>("/api/v1/pki/verify-chain", {
      method: "POST",
      body: JSON.stringify({ cert_id }),
    }),

  revokePkiCert: (certId: string, reason?: string) =>
    apiJson<{ cert: PkiCertItem; crl_serials: string[]; audit_entry_hash: string }>(
      `/api/v1/pki/certs/${encodeURIComponent(certId)}/revoke`,
      {
        method: "POST",
        body: JSON.stringify({ reason: reason || "证书私钥轮换或策略吊销" }),
      }
    ),

  getSystemDoctor: () => apiJson<SystemDoctorResponse>("/api/v1/system/doctor"),

  runPqcBenchmarks: (payload: {
    iterations?: number;
    include_slh_dsa?: boolean;
  }) =>
    apiJson<BenchmarkSuiteResponse>("/api/v1/benchmarks/pqc-suite", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

export function triggerFileDownload(url: string, fallbackFilename: string): void {
  const link = document.createElement("a");
  link.href = url;
  link.download = fallbackFilename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

export function connectAuditWebSocket(
  onEvent: (event: Record<string, unknown>) => void,
  onStatus: (connected: boolean) => void
): () => void {
  let closed = false;
  let ws: WebSocket | null = null;
  let retryTimer: number | null = null;

  const connect = () => {
    if (closed) return;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/events`;
    try {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => onStatus(true);
      ws.onclose = () => {
        onStatus(false);
        if (!closed) {
          retryTimer = window.setTimeout(connect, 3500);
        }
      };
      ws.onerror = () => {
        onStatus(false);
      };
      ws.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(evt.data) as Record<string, unknown>;
          onEvent(parsed);
        } catch {
          // ignore malformed non-JSON heartbeat frame
        }
      };
    } catch {
      onStatus(false);
      if (!closed) {
        retryTimer = window.setTimeout(connect, 4000);
      }
    }
  };

  connect();

  return () => {
    closed = true;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    if (ws && ws.readyState < 2) ws.close();
  };
}
