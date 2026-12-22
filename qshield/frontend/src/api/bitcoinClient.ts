import type {
  BtcAuditRequest,
  BtcAuditResponse,
  BtcKeygenRequest,
  BtcKeygenResponse,
  BtcMigrateRequest,
  BtcMigrateResponse,
  BtcStatusResponse,
} from "../types/bitcoin";

async function readJson(res: Response): Promise<Record<string, unknown>> {
  const text = await res.text();
  if (!text) return {};
  try {
    const parsed = JSON.parse(text) as unknown;
    return parsed && typeof parsed === "object"
      ? (parsed as Record<string, unknown>)
      : { detail: String(parsed) };
  } catch {
    return { detail: text };
  }
}

function errorMessage(body: Record<string, unknown>, status: number): string {
  const detail = body.detail;
  if (typeof body.message_zh === "string" && body.message_zh) return body.message_zh;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) =>
        d && typeof d === "object" && "msg" in d
          ? String((d as Record<string, unknown>).msg)
          : String(d)
      )
      .join("; ");
  }
  if (detail && typeof detail === "object") {
    const obj = detail as Record<string, unknown>;
    if (typeof obj.message_zh === "string") return obj.message_zh;
    if (typeof obj.error_code === "string") return obj.error_code;
  }
  if (status === 404) return "比特币抗量子引擎接口尚未挂载 (HTTP 404)，请确认 QShield v2.0 后端已启动";
  return `请求失败 (${status})`;
}

async function btcJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  const body = await readJson(res);
  if (!res.ok) throw new Error(errorMessage(body, res.status));
  return body as unknown as T;
}

export const bitcoinApi = {
  getStatus: () => btcJson<BtcStatusResponse>("/api/v1/bitcoin/status"),

  keygenAddresses: (payload: BtcKeygenRequest) =>
    btcJson<BtcKeygenResponse>("/api/v1/bitcoin/keygen-addresses", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  auditUtxos: (payload: BtcAuditRequest) =>
    btcJson<BtcAuditResponse>("/api/v1/bitcoin/audit-utxos", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  /**
   * Hybrid BIP-340 Schnorr + PQC migration signing.
   * Backend returns HTTP 200 with `overall_verified:false, tamper_intercepted:true`
   * for tamper modes; we additionally tolerate 4xx/422 bodies carrying the same
   * fields inside `detail` so the UI always renders the red interception alert.
   */
  hybridMigrate: async (payload: BtcMigrateRequest): Promise<BtcMigrateResponse> => {
    const res = await fetch("/api/v1/bitcoin/hybrid-migrate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const body = await readJson(res);
    const inner =
      body.detail && typeof body.detail === "object" && !Array.isArray(body.detail)
        ? (body.detail as Record<string, unknown>)
        : body;
    const looksLikeResult =
      "overall_verified" in inner || "tamper_intercepted" in inner;
    if (!res.ok && !looksLikeResult) {
      throw new Error(errorMessage(body, res.status));
    }
    return {
      ...(inner as unknown as BtcMigrateResponse),
      http_status: res.status,
    };
  },
};
