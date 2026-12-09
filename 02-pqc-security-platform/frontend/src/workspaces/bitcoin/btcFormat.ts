/* Shared formatting helpers for the Bitcoin quantum lab workspace. */

export function fmtBtc(v: number | undefined | null, digits = 2): string {
  const n = Number(v ?? 0);
  return `${n.toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })} BTC`;
}

export function fmtPct(v: number | undefined | null, digits = 1): string {
  const n = Number(v ?? 0);
  return `${(n * 100).toFixed(digits)}%`;
}

export function fmtSec(sec: number): string {
  if (!Number.isFinite(sec)) return "-";
  if (sec >= 3600) return `${(sec / 3600).toFixed(sec % 3600 === 0 ? 0 : 1)} h`;
  if (sec >= 60) return `${(sec / 60).toFixed(sec % 60 === 0 ? 0 : 1)} min`;
  return `${Math.round(sec)} s`;
}

export function shortHex(hex: string | undefined | null, head = 12, tail = 8): string {
  const s = String(hex || "");
  if (s.length <= head + tail + 3) return s;
  return `${s.slice(0, head)}…${s.slice(-tail)}`;
}

export function fmtInt(v: number | undefined | null): string {
  return Math.round(Number(v ?? 0)).toLocaleString();
}

/** Bitcoin target block interval (seconds). */
export const BLOCK_INTERVAL_SEC = 600;

/**
 * Poisson block-arrival model: confirmation waiting time T_conf ~ Exp(1 / tau).
 * Attacker succeeds if Shor key recovery (runtime t) completes before the
 * victim's spend confirms: P = P(T_conf > t) = exp(-t / tau).
 * tau = 600 s × congestion multiplier.
 */
export function poissonSnipeProb(shorSec: number, multiplier: number): number {
  const tau = BLOCK_INTERVAL_SEC * Math.max(0.05, multiplier);
  return Math.exp(-Math.max(0, shorSec) / tau);
}
