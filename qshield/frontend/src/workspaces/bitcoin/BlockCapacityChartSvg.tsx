import React from "react";
import type { BtcSchemeComparison } from "../../types/bitcoin";
import { fmtInt } from "./btcFormat";

interface BlockCapacityChartSvgProps {
  schemes: BtcSchemeComparison[];
  highlight?: string;
}

const W = 900;
const ROW_H = 34;
const PAD_T = 30;
const PAD_B = 22;
const LABEL_W = 258;
const GAP = 26;
const PANEL_W = (W - LABEL_W - GAP - 16) / 2;

function compactSchemeName(name: string): string {
  return name
    .replace(" / FIPS 205 SHAKE", "")
    .replace(" key-path", "");
}

function logFrac(v: number, min: number, max: number): number {
  const lv = Math.log10(Math.max(min, v));
  return Math.max(0.02, (lv - Math.log10(min)) / (Math.log10(max) - Math.log10(min) || 1));
}

function schemeTone(s: BtcSchemeComparison): string {
  if (s.quantum_safe) return "var(--risk-safe)";
  return "var(--risk-critical)";
}

export const BlockCapacityChartSvg: React.FC<BlockCapacityChartSvgProps> = ({
  schemes,
  highlight,
}) => {
  if (schemes.length === 0) {
    return (
      <div className="qs-card-elevated" style={{ color: "var(--text-muted)", fontSize: 12 }}>
        等待 GET /api/v1/bitcoin/status 返回签名方案见证字节与 4 MB 区块容量对比数据...
      </div>
    );
  }

  const vbMax = Math.max(...schemes.map((s) => s.segwit_vbytes), 100) * 1.25;
  const vbMin = Math.max(10, Math.min(...schemes.map((s) => s.segwit_vbytes)) / 2);
  const txMax = Math.max(...schemes.map((s) => s.max_tx_per_4mb_block), 100) * 1.25;
  const txMin = Math.max(10, Math.min(...schemes.map((s) => s.max_tx_per_4mb_block)) / 2);
  const H = PAD_T + schemes.length * ROW_H + PAD_B;
  const x0 = LABEL_W;
  const x1 = LABEL_W + PANEL_W + GAP;

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className="qs-btc-chart-surface"
      role="img"
      aria-label="SegWit vBytes 与 4MB 区块容量对比"
    >
      <text x={x0} y={18} fill="var(--text-secondary)" fontSize="11" fontWeight="600">
        单输入见证开销 SegWit vBytes (对数轴，越短越好)
      </text>
      <text x={x1} y={18} fill="var(--text-secondary)" fontSize="11" fontWeight="600">
        4 MB WU 区块最大交易数 (对数轴，越长越好)
      </text>

      {schemes.map((s, i) => {
        const y = PAD_T + i * ROW_H;
        const tone = schemeTone(s);
        const isHi =
          !!highlight && s.scheme.toUpperCase().includes(highlight.toUpperCase());
        const vbW = logFrac(s.segwit_vbytes, vbMin, vbMax) * PANEL_W;
        const txW = logFrac(s.max_tx_per_4mb_block, txMin, txMax) * PANEL_W;
        return (
          <g key={s.scheme}>
            {isHi && (
              <rect
                x={4}
                y={y + 1}
                width={W - 8}
                height={ROW_H - 2}
                rx={5}
                fill="var(--accent-soft)"
                stroke="var(--border-accent)"
              />
            )}
            <title>{`${s.scheme} (${s.standard}) — ${s.segwit_vbytes} vBytes, ${s.max_tx_per_4mb_block} tx / 4MB block, verify ${s.verify_us} μs`}</title>
            <text
              x={10}
              y={y + 15}
              fill="var(--text-primary)"
              fontSize="11"
              fontWeight="700"
              fontFamily="var(--font-mono)"
            >
              {compactSchemeName(s.scheme)}
            </text>
            <text x={10} y={y + 27} fill="var(--text-muted)" fontSize="9.5" fontFamily="var(--font-mono)">
              {s.quantum_safe ? "抗量子" : "Shor 可破"} · pk {s.pubkey_bytes}B / sig {s.sig_bytes}B · {Math.round(s.verify_us)}μs
            </text>

            <rect x={x0} y={y + 8} width={PANEL_W} height={16} rx={3} fill="var(--chart-grid)" opacity={0.45} />
            <rect x={x0} y={y + 8} width={vbW} height={16} rx={3} fill={tone} opacity={0.85} />
            <text
              x={Math.min(x0 + vbW + 5, x0 + PANEL_W - 4)}
              y={y + 20}
              textAnchor={vbW > PANEL_W - 70 ? "end" : "start"}
              fill={vbW > PANEL_W - 70 ? "#ffffff" : "var(--text-primary)"}
              fontSize="10.5"
              fontWeight="700"
              fontFamily="var(--font-mono)"
            >
              {Number.isInteger(s.segwit_vbytes) ? s.segwit_vbytes : s.segwit_vbytes.toFixed(1)} vB
            </text>

            <rect x={x1} y={y + 8} width={PANEL_W} height={16} rx={3} fill="var(--chart-grid)" opacity={0.45} />
            <rect x={x1} y={y + 8} width={txW} height={16} rx={3} fill="var(--teal)" opacity={s.quantum_safe ? 0.9 : 0.55} />
            <text
              x={Math.min(x1 + txW + 5, x1 + PANEL_W - 4)}
              y={y + 20}
              textAnchor={txW > PANEL_W - 70 ? "end" : "start"}
              fill={txW > PANEL_W - 70 ? "#ffffff" : "var(--text-primary)"}
              fontSize="10.5"
              fontWeight="700"
              fontFamily="var(--font-mono)"
            >
              {fmtInt(s.max_tx_per_4mb_block)} tx
            </text>
          </g>
        );
      })}

      <text x={x0} y={H - 6} fill="var(--text-muted)" fontSize="9.5" fontFamily="var(--font-mono)">
        vB = (non-witness × 4 + witness) ÷ 4 · 区块上限 4,000,000 WU
      </text>
    </svg>
  );
};
