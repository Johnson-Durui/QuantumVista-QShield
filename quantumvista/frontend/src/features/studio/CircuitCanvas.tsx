import React, { useState } from "react";
import { RotateCcw, RotateCw, Trash2 } from "lucide-react";
import { CircuitOp, GateType } from "../../types/cloud";
import { GATE_SPECS, makeOpId } from "../../engine/quantumCore";

interface Props {
  numQubits: number;
  ops: CircuitOp[];
  canUndo: boolean;
  canRedo: boolean;
  onChangeNumQubits: (n: number) => void;
  onChangeOps: (next: CircuitOp[]) => void;
  onUndo: () => void;
  onRedo: () => void;
  onClear: () => void;
}

export const CircuitCanvas: React.FC<Props> = ({
  numQubits,
  ops,
  canUndo,
  canRedo,
  onChangeNumQubits,
  onChangeOps,
  onUndo,
  onRedo,
  onClear,
}) => {
  const [selectedWire, setSelectedWire] = useState(0);
  const [angleDeg, setAngleDeg] = useState(60);
  const [draggingGate, setDraggingGate] = useState<GateType | null>(null);

  const appendGate = (gate: GateType, wire = selectedWire) => {
    const w = Math.max(0, Math.min(numQubits - 1, wire));
    const rad = (angleDeg * Math.PI) / 180;
    if (gate === "cx" || gate === "cz") {
      if (numQubits < 2) return;
      const target = (w + 1) % numQubits;
      onChangeOps([...ops, { id: makeOpId(), name: gate, controls: [w], targets: [target], params: [] }]);
    } else if (gate === "swap") {
      if (numQubits < 2) return;
      const q2 = (w + 1) % numQubits;
      onChangeOps([...ops, { id: makeOpId(), name: "swap", controls: [], targets: [w, q2], params: [] }]);
    } else if (gate === "ccx") {
      if (numQubits < 3) return;
      const c2 = (w + 1) % numQubits;
      const t = (w + 2) % numQubits;
      onChangeOps([...ops, { id: makeOpId(), name: "ccx", controls: [w, c2], targets: [t], params: [] }]);
    } else if (gate === "rx" || gate === "ry" || gate === "rz") {
      onChangeOps([...ops, { id: makeOpId(), name: gate, controls: [], targets: [w], params: [rad] }]);
    } else {
      onChangeOps([...ops, { id: makeOpId(), name: gate, controls: [], targets: [w], params: [] }]);
    }
  };

  const colW = 58;
  const rowH = 44;
  const padL = 62;
  const padT = 18;
  const cols = Math.max(8, ops.length + 2);
  const svgW = padL + cols * colW + 24;
  const svgH = padT + numQubits * rowH + 16;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* 门编排控件栏 */}
      <div className="qv-row" style={{ justifyContent: "space-between" }}>
        <div className="qv-row" style={{ gap: 6 }}>
          <label className="qv-row" style={{ fontSize: 11.5, color: "var(--text-muted)", gap: 5 }}>
            <span>比特数</span>
            <select
              className="qv-select"
              style={{ height: 26, fontSize: 11.5 }}
              value={numQubits}
              onChange={(e) => {
                const n = Number(e.target.value);
                onChangeNumQubits(n);
                if (selectedWire >= n) setSelectedWire(0);
              }}
            >
              {[2, 3, 4, 5, 6].map((n) => (
                <option key={n} value={n}>
                  {n}Q
                </option>
              ))}
            </select>
          </label>

          <label className="qv-row" style={{ fontSize: 11.5, color: "var(--text-muted)", gap: 5 }}>
            <span>目标导线</span>
            <select
              className="qv-select"
              style={{ height: 26, fontSize: 11.5 }}
              value={selectedWire}
              onChange={(e) => setSelectedWire(Number(e.target.value))}
            >
              {Array.from({ length: numQubits }, (_, i) => (
                <option key={i} value={i}>
                  q[{i}]
                </option>
              ))}
            </select>
          </label>

          <label className="qv-row" style={{ fontSize: 11.5, color: "var(--text-muted)", gap: 5 }}>
            <span>旋转角 (度)</span>
            <input
              type="number"
              className="qv-input qv-mono"
              style={{ width: 64, height: 26, fontSize: 11.5 }}
              value={angleDeg}
              step={15}
              onChange={(e) => setAngleDeg(Number(e.target.value))}
            />
          </label>
        </div>

        <div className="qv-row" style={{ gap: 5 }}>
          <button type="button" className="qv-btn sm" disabled={!canUndo} onClick={onUndo} title="撤销">
            <RotateCcw size={12} />
          </button>
          <button type="button" className="qv-btn sm" disabled={!canRedo} onClick={onRedo} title="重做">
            <RotateCw size={12} />
          </button>
          <button type="button" className="qv-btn sm" onClick={onClear} title="清空线路">
            <Trash2 size={12} />
            <span>清空</span>
          </button>
        </div>
      </div>

      <div className="qv-gate-palette">
        {GATE_SPECS.map((g) => (
          <button
            key={g.type}
            type="button"
            draggable
            onDragStart={() => setDraggingGate(g.type)}
            onDragEnd={() => setDraggingGate(null)}
            onClick={() => appendGate(g.type)}
            className="qv-gate-btn"
            title={`${g.label}: ${g.description}（点击追加到 q[${selectedWire}]，或拖放至任意导线）`}
          >
            <span
              style={{
                width: 6,
                height: 6,
                borderRadius: "50%",
                background:
                  g.category === "multi"
                    ? "var(--emerald)"
                    : g.category === "rotation"
                    ? "var(--amber)"
                    : "var(--accent-bright)",
              }}
            />
            <span>{g.label}</span>
          </button>
        ))}
      </div>

      {/* 交互式 SVG 时序图 */}
      <div
        style={{
          overflowX: "auto",
          borderRadius: "var(--radius-md)",
          border: `1px solid ${draggingGate ? "var(--accent)" : "var(--border-hairline)"}`,
          background: "var(--chart-surface)",
        }}
      >
        <svg
          width={Math.max(540, svgW)}
          height={svgH}
          viewBox={`0 0 ${svgW} ${svgH}`}
          style={{ display: "block" }}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (!draggingGate) return;
            const rect = e.currentTarget.getBoundingClientRect();
            const relY = ((e.clientY - rect.top) / rect.height) * svgH;
            const wire = Math.max(0, Math.min(numQubits - 1, Math.floor((relY - padT) / rowH)));
            appendGate(draggingGate, wire);
            setDraggingGate(null);
          }}
        >
          {Array.from({ length: numQubits }, (_, q) => {
            const y = padT + q * rowH + rowH / 2;
            const isSel = q === selectedWire;
            return (
              <g key={q} style={{ cursor: "pointer" }} onClick={() => setSelectedWire(q)}>
                {isSel && (
                  <rect
                    x={4}
                    y={y - rowH / 2 + 3}
                    width={svgW - 8}
                    height={rowH - 6}
                    rx={4}
                    fill="var(--accent-soft)"
                    fillOpacity={0.35}
                  />
                )}
                <text
                  x={12}
                  y={y + 4}
                  fontSize={11.5}
                  fontWeight={650}
                  fontFamily="var(--font-mono)"
                  fill={isSel ? "var(--accent-bright)" : "var(--text-secondary)"}
                >
                  q[{q}]
                </text>
                <line x1={padL} y1={y} x2={svgW - 18} y2={y} stroke="var(--border-strong)" strokeWidth={1.5} />
              </g>
            );
          })}

          {ops.map((op, idx) => {
            const cx = padL + idx * colW + colW / 2;
            const allQs = [...op.controls, ...op.targets];
            const minQ = Math.min(...allQs);
            const maxQ = Math.max(...allQs);
            const strokeCol =
              op.controls.length > 0 || op.name === "swap"
                ? "var(--emerald)"
                : op.params.length > 0
                ? "var(--amber)"
                : "var(--accent-bright)";

            return (
              <g
                key={op.id}
                style={{ cursor: "pointer" }}
                onClick={() => onChangeOps(ops.filter((_, i) => i !== idx))}
              >
                <title>{`第 ${idx + 1} 步: ${op.name.toUpperCase()}（点击移除）`}</title>
                {allQs.length > 1 && (
                  <line
                    x1={cx}
                    y1={padT + minQ * rowH + rowH / 2}
                    x2={cx}
                    y2={padT + maxQ * rowH + rowH / 2}
                    stroke={strokeCol}
                    strokeWidth={2}
                  />
                )}
                {op.controls.map((c) => (
                  <circle key={c} cx={cx} cy={padT + c * rowH + rowH / 2} r={5} fill={strokeCol} />
                ))}
                {op.name === "swap" ? (
                  op.targets.map((t) => {
                    const ty = padT + t * rowH + rowH / 2;
                    return (
                      <g key={t}>
                        <line x1={cx - 6} y1={ty - 6} x2={cx + 6} y2={ty + 6} stroke={strokeCol} strokeWidth={2.2} />
                        <line x1={cx - 6} y1={ty + 6} x2={cx + 6} y2={ty - 6} stroke={strokeCol} strokeWidth={2.2} />
                      </g>
                    );
                  })
                ) : op.name === "cx" || op.name === "ccx" ? (
                  <g>
                    <circle
                      cx={cx}
                      cy={padT + op.targets[0] * rowH + rowH / 2}
                      r={11}
                      fill="var(--bg-surface)"
                      stroke={strokeCol}
                      strokeWidth={2}
                    />
                    <line
                      x1={cx - 6.5}
                      y1={padT + op.targets[0] * rowH + rowH / 2}
                      x2={cx + 6.5}
                      y2={padT + op.targets[0] * rowH + rowH / 2}
                      stroke={strokeCol}
                      strokeWidth={1.8}
                    />
                    <line
                      x1={cx}
                      y1={padT + op.targets[0] * rowH + rowH / 2 - 6.5}
                      x2={cx}
                      y2={padT + op.targets[0] * rowH + rowH / 2 + 6.5}
                      stroke={strokeCol}
                      strokeWidth={1.8}
                    />
                  </g>
                ) : (
                  <g>
                    <rect
                      x={cx - 19}
                      y={padT + op.targets[0] * rowH + rowH / 2 - 14}
                      width={38}
                      height={28}
                      rx={5}
                      fill="var(--bg-surface)"
                      stroke={strokeCol}
                      strokeWidth={1.6}
                    />
                    <text
                      x={cx}
                      y={padT + op.targets[0] * rowH + rowH / 2 + (op.params.length ? -1 : 4)}
                      textAnchor="middle"
                      fontSize={11}
                      fontWeight={700}
                      fontFamily="var(--font-mono)"
                      fill="var(--text-primary)"
                    >
                      {op.name.toUpperCase()}
                    </text>
                    {op.params.length > 0 && (
                      <text
                        x={cx}
                        y={padT + op.targets[0] * rowH + rowH / 2 + 10}
                        textAnchor="middle"
                        fontSize={8.5}
                        fontFamily="var(--font-mono)"
                        fill="var(--text-muted)"
                      >
                        {(op.params[0] / Math.PI).toFixed(2)}pi
                      </text>
                    )}
                  </g>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
};
