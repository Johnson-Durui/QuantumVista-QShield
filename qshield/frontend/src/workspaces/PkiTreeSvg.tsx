import React from "react";
import type { PkiCertItem } from "../types/qshield";

interface PkiTreeSvgProps {
  certs: PkiCertItem[];
  selectedCertId: string | null;
  onSelect: (cert: PkiCertItem) => void;
}

function isCertValid(status?: string): boolean {
  const s = (status || "").toUpperCase();
  return s === "VALID" || s === "ACTIVE";
}

function tierRank(tier: string): number {
  const t = tier.toUpperCase();
  if (t.includes("ROOT")) return 0;
  if (t.includes("INTER")) return 1;
  return 2;
}

function tierLabelZh(tier: string): string {
  const t = tier.toUpperCase();
  if (t.includes("ROOT")) return "根 CA (Root)";
  if (t.includes("INTER")) return "中间 CA (Intermediate)";
  return "终端服务证书 (Leaf)";
}

export const PkiTreeSvg: React.FC<PkiTreeSvgProps> = ({
  certs,
  selectedCertId,
  onSelect,
}) => {
  const roots = certs.filter((c) => tierRank(c.tier) === 0);
  const inters = certs.filter((c) => tierRank(c.tier) === 1);
  const leaves = certs.filter((c) => tierRank(c.tier) === 2);

  const width = 680;
  const nodeW = 192;
  const nodeH = 66;
  const leafCols = Math.max(1, Math.min(3, leaves.length));
  const leafRows = Math.max(1, Math.ceil(leaves.length / leafCols));
  const height = 235 + leafRows * 88;

  const coords = new Map<string, { x: number; y: number }>();

  roots.forEach((c, idx) => {
    const step = width / (roots.length + 1);
    coords.set(c.cert_id, { x: step * (idx + 1) - nodeW / 2, y: 18 });
  });

  inters.forEach((c, idx) => {
    const step = width / (inters.length + 1);
    coords.set(c.cert_id, { x: step * (idx + 1) - nodeW / 2, y: 122 });
  });

  leaves.forEach((c, idx) => {
    const col = idx % leafCols;
    const row = Math.floor(idx / leafCols);
    const step = width / (leafCols + 1);
    coords.set(c.cert_id, {
      x: step * (col + 1) - nodeW / 2,
      y: 228 + row * 86,
    });
  });

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      width="100%"
      style={{
        display: "block",
        background: "var(--chart-surface)",
        borderRadius: 8,
        border: "1px solid var(--border-hairline)",
      }}
      role="img"
      aria-label="三级抗量子 PKI 信任链拓扑图"
    >
      {/* Trust edges */}
      {certs.map((c) => {
        if (!c.issuer_cert_id) return null;
        const from = coords.get(c.issuer_cert_id);
        const to = coords.get(c.cert_id);
        if (!from || !to) return null;
        const x1 = from.x + nodeW / 2;
        const y1 = from.y + nodeH;
        const x2 = to.x + nodeW / 2;
        const y2 = to.y;
        const midY = (y1 + y2) / 2;
        const isRevoked = !isCertValid(c.status);
        return (
          <path
            key={`edge-${c.cert_id}`}
            d={`M ${x1} ${y1} C ${x1} ${midY}, ${x2} ${midY}, ${x2} ${y2}`}
            fill="none"
            stroke={isRevoked ? "var(--risk-critical)" : "var(--accent)"}
            strokeWidth={selectedCertId === c.cert_id ? 2.4 : 1.5}
            strokeDasharray={isRevoked ? "4 3" : undefined}
            opacity={0.75}
          />
        );
      })}

      {/* Certificate nodes */}
      {certs.map((c) => {
        const pos = coords.get(c.cert_id);
        if (!pos) return null;
        const active = isCertValid(c.status);
        const selected = c.cert_id === selectedCertId;
        const borderStroke = !active
          ? "var(--risk-critical)"
          : selected
            ? "var(--accent)"
            : "var(--border-strong)";

        return (
          <g
            key={c.cert_id}
            transform={`translate(${pos.x}, ${pos.y})`}
            style={{ cursor: "pointer" }}
            onClick={() => onSelect(c)}
          >
            <rect
              width={nodeW}
              height={nodeH}
              rx={7}
              fill={selected ? "var(--bg-active)" : "var(--bg-surface)"}
              stroke={borderStroke}
              strokeWidth={selected ? 2 : 1.2}
            />
            <circle
              cx={14}
              cy={17}
              r={4}
              fill={active ? "var(--risk-safe)" : "var(--risk-critical)"}
            />
            <text
              x={24}
              y={20}
              fill="var(--text-muted)"
              fontSize="9.5"
              fontWeight="600"
              fontFamily="var(--font-sans)"
            >
              {tierLabelZh(c.tier)}
            </text>
            <text
              x={12}
              y={39}
              fill="var(--text-primary)"
              fontSize="11.5"
              fontWeight="650"
              fontFamily="var(--font-mono)"
            >
              {c.common_name.length > 23
                ? `${c.common_name.slice(0, 22)}...`
                : c.common_name}
            </text>
            <text
              x={12}
              y={55}
              fill={active ? "var(--accent)" : "var(--risk-critical)"}
              fontSize="9.8"
              fontFamily="var(--font-mono)"
            >
              {c.key_algorithm} | {active ? "有效" : "已吊销 CRL"}
            </text>
          </g>
        );
      })}
    </svg>
  );
};
