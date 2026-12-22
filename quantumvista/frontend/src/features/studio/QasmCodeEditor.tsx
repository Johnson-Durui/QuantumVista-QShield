import React from "react";
import { StatusPill } from "../../components/ui/Primitives";

interface Props {
  code: string;
  parseError: string;
  gateCount: number;
  numQubits: number;
  onChange: (nextCode: string) => void;
}

export const QasmCodeEditor: React.FC<Props> = ({ code, parseError, gateCount, numQubits, onChange }) => {
  const lines = code.split(/\r?\n/);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div className="qv-row" style={{ justifyContent: "space-between" }}>
        <span className="qv-card-title">OpenQASM 2.0 / 3.0 源码</span>
        <div className="qv-row" style={{ gap: 6 }}>
          <StatusPill label={`${numQubits}Q · ${gateCount} 门`} />
          {parseError ? (
            <StatusPill label="语法错误" tone="rose" dot />
          ) : (
            <StatusPill label="已同步" tone="emerald" dot />
          )}
        </div>
      </div>

      <div className="qv-editor-frame">
        <div className="qv-editor-gutter" aria-hidden="true">
          {lines.map((_, idx) => (
            <div key={idx}>{idx + 1}</div>
          ))}
        </div>
        <textarea
          aria-label="OpenQASM 源码编辑器"
          className="qv-editor-input"
          value={code}
          onChange={(e) => onChange(e.target.value)}
          spellCheck={false}
          rows={Math.max(10, Math.min(18, lines.length + 1))}
        />
      </div>

      {parseError && (
        <div className="qv-mono" style={{ fontSize: 11.5, color: "var(--rose)" }}>
          {parseError}
        </div>
      )}
    </div>
  );
};
