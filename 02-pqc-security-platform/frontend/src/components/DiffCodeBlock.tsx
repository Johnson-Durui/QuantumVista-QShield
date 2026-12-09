import React, { useState } from "react";
import { Check, Copy } from "lucide-react";

interface DiffCodeBlockProps {
  beforeCode: string;
  afterCode: string;
  beforeLabel?: string;
  afterLabel?: string;
}

export const DiffCodeBlock: React.FC<DiffCodeBlockProps> = ({
  beforeCode,
  afterCode,
  beforeLabel = "迁移前（量子脆弱实现）",
  afterLabel = "迁移后（抗量子推荐实现）",
}) => {
  const [copied, setCopied] = useState(false);

  const handleCopyAfter = async () => {
    try {
      await navigator.clipboard.writeText(afterCode);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="qs-col">
      <div className="qs-diff-grid">
        <div className="qs-diff-pane del">
          <div className="qs-diff-pane-head">{beforeLabel}</div>
          <pre className="qs-diff-pre">{beforeCode}</pre>
        </div>
        <div className="qs-diff-pane add">
          <div className="qs-diff-pane-head qs-between">
            <span>{afterLabel}</span>
            <button
              type="button"
              className="qs-btn ghost sm"
              style={{ height: 20, padding: "0 6px" }}
              onClick={handleCopyAfter}
            >
              {copied ? <Check size={12} /> : <Copy size={12} />}
              {copied ? "已复制" : "复制修复代码"}
            </button>
          </div>
          <pre className="qs-diff-pre">{afterCode}</pre>
        </div>
      </div>
    </div>
  );
};

interface CopyCodeBlockProps {
  title?: string;
  code: string;
  maxHeight?: number;
}

export const CopyCodeBlock: React.FC<CopyCodeBlockProps> = ({
  title,
  code,
  maxHeight = 280,
}) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="qs-col" style={{ gap: 6 }}>
      {title && (
        <div className="qs-between">
          <span className="qs-label">{title}</span>
          <button type="button" className="qs-btn sm" onClick={handleCopy}>
            {copied ? <Check size={12} /> : <Copy size={12} />}
            {copied ? "已复制" : "复制"}
          </button>
        </div>
      )}
      <pre className="qs-code-block" style={{ maxHeight }}>
        {code}
      </pre>
    </div>
  );
};
