import React, { useEffect, useState } from "react";
import {
  Code2,
  FileKey2,
  FileSearch,
  FolderSearch,
  ShieldAlert,
} from "lucide-react";
import { qshieldApi } from "../api/client";
import type {
  CertInspectResult,
  ScanFinding,
  ScanReport,
  ScannerPresetCert,
  ScannerPresetSnippet,
} from "../types/qshield";
import { ScannerCertPanel } from "./ScannerCertPanel";
import { ScannerFindingsTable } from "./ScannerFindingsTable";
import {
  FALLBACK_CERT_PRESETS,
  FALLBACK_SNIPPET_PRESETS,
} from "./scannerPresets";

type ScannerMode = "workspace" | "snippet" | "cert";

interface ScannerWorkspaceProps {
  onDataMutated: () => void;
}

export const ScannerWorkspace: React.FC<ScannerWorkspaceProps> = ({
  onDataMutated,
}) => {
  const [mode, setMode] = useState<ScannerMode>("snippet");
  const [snippets, setSnippets] = useState<ScannerPresetSnippet[]>(
    FALLBACK_SNIPPET_PRESETS
  );
  const [certs, setCerts] = useState<ScannerPresetCert[]>(FALLBACK_CERT_PRESETS);

  const [targetSubdir, setTargetSubdir] = useState("qshield");
  const [maxFiles, setMaxFiles] = useState(120);

  const [filename, setFilename] = useState(FALLBACK_SNIPPET_PRESETS[0].filename);
  const [language, setLanguage] = useState(FALLBACK_SNIPPET_PRESETS[0].language);
  const [codeContent, setCodeContent] = useState(
    FALLBACK_SNIPPET_PRESETS[0].content
  );

  const [pemText, setPemText] = useState(FALLBACK_CERT_PRESETS[0].pem_text);
  const [certResult, setCertResult] = useState<CertInspectResult | null>(null);

  const [report, setReport] = useState<ScanReport | null>(null);
  const [history, setHistory] = useState<ScanReport[]>([]);
  const [severityFilter, setSeverityFilter] = useState<string>("ALL");
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [presetsRes, scansRes] = await Promise.all([
          qshieldApi.getScannerPresets(),
          qshieldApi.listScans(),
        ]);
        if (!active) return;
        if (presetsRes.snippets?.length) {
          setSnippets(presetsRes.snippets);
          setFilename(presetsRes.snippets[0].filename);
          setLanguage(presetsRes.snippets[0].language);
          setCodeContent(presetsRes.snippets[0].content);
        }
        if (presetsRes.certs?.length) {
          setCerts(presetsRes.certs);
          setPemText(presetsRes.certs[0].pem_text);
        }
        if (scansRes.items?.length) {
          setHistory(scansRes.items);
          try {
            const full = await qshieldApi.getScan(scansRes.items[0].scan_id);
            if (active) setReport(full);
          } catch {
            // Leave report null until user runs a scan
          }
        }
      } catch {
        // Fallback presets active
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const refreshHistory = async () => {
    try {
      const res = await qshieldApi.listScans();
      setHistory(res.items || []);
    } catch {
      // ignore
    }
  };

  const handleSelectHistory = async (scanId: string) => {
    setBusy(true);
    setError(null);
    try {
      const full = await qshieldApi.getScan(scanId);
      setReport(full);
      const first = full.findings?.[0];
      setExpandedIds(first ? { [first.id]: true } : {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载历史审计详情失败");
    } finally {
      setBusy(false);
    }
  };

  const handleWorkspaceScan = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await qshieldApi.scanWorkspace({
        target_subdir: targetSubdir.trim() || undefined,
        max_files: maxFiles,
        persist: true,
      });
      setReport(res);
      const first = res.findings?.[0];
      setExpandedIds(first ? { [first.id]: true } : {});
      await refreshHistory();
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "代码库扫描失败");
    } finally {
      setBusy(false);
    }
  };

  const handleSnippetScan = async () => {
    if (!codeContent.trim()) {
      setError("请输入待审计的代码或 TLS/Nginx 配置内容");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await qshieldApi.scanSnippet({
        filename: filename.trim() || "snippet.conf",
        language: language.trim() || undefined,
        content: codeContent,
        persist: true,
      });
      setReport(res);
      const first = res.findings?.[0];
      setExpandedIds(first ? { [first.id]: true } : {});
      await refreshHistory();
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "配置片段扫描失败");
    } finally {
      setBusy(false);
    }
  };

  const handleCertInspect = async () => {
    if (!pemText.trim()) {
      setError("请粘贴 PEM 证书文本");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await qshieldApi.inspectCert(pemText);
      setCertResult(res);
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "PEM 证书解析失败");
    } finally {
      setBusy(false);
    }
  };

  const toggleFinding = (f: ScanFinding) => {
    setExpandedIds((prev) => ({ ...prev, [f.id]: !prev[f.id] }));
  };

  return (
    <div className="qs-container">
      <div className="qs-page-head">
        <div>
          <h1 className="qs-page-title">CBOM 资产扫描与代码迁移</h1>
          <p className="qs-page-desc">
            自动化识别代码库、Nginx/TLS 配置与 PEM 证书中的量子脆弱算法，生成迁移 Diff 与 CycloneDX 1.6 CBOM
          </p>
        </div>

        <div className="qs-tabs" role="tablist">
          <button
            type="button"
            className={`qs-tab ${mode === "workspace" ? "active" : ""}`}
            onClick={() => setMode("workspace")}
          >
            <FolderSearch size={13} />
            扫描本地代码库
          </button>
          <button
            type="button"
            className={`qs-tab ${mode === "snippet" ? "active" : ""}`}
            onClick={() => setMode("snippet")}
          >
            <Code2 size={13} />
            粘贴代码 / Nginx / TLS 审计
          </button>
          <button
            type="button"
            className={`qs-tab ${mode === "cert" ? "active" : ""}`}
            onClick={() => setMode("cert")}
          >
            <FileKey2 size={13} />
            PEM 证书解析
          </button>
        </div>
      </div>

      {error && (
        <div className="qs-banner critical">
          <ShieldAlert size={15} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{error}</span>
        </div>
      )}

      {mode === "workspace" && (
        <section className="qs-card">
          <div className="qs-card-head">
            <span className="qs-card-title">
              <FolderSearch size={15} style={{ color: "var(--accent)" }} />
              工程代码库 CBOM 深度扫描
            </span>
            <span className="qs-card-subtitle">
              仅限受控工作区相对子目录，内置路径穿越安全隔离
            </span>
          </div>
          <div className="qs-row">
            <label className="qs-field" style={{ flex: 1, minWidth: 220 }}>
              <span className="qs-label">目标相对子目录（留空扫描当前工程根目录）</span>
              <input
                className="qs-input qs-mono"
                value={targetSubdir}
                onChange={(e) => setTargetSubdir(e.target.value)}
                placeholder="例如: qshield 或 examples"
              />
            </label>
            <label className="qs-field" style={{ width: 140 }}>
              <span className="qs-label">最大扫描文件数</span>
              <input
                type="number"
                className="qs-input qs-mono"
                min={10}
                max={500}
                value={maxFiles}
                onChange={(e) => setMaxFiles(Number(e.target.value) || 120)}
              />
            </label>
            <div style={{ alignSelf: "flex-end" }}>
              <button
                type="button"
                className="qs-btn primary"
                onClick={handleWorkspaceScan}
                disabled={busy}
              >
                <FileSearch size={13} />
                {busy ? "扫描中..." : "执行代码库扫描"}
              </button>
            </div>
          </div>
          {history.length > 0 && (
            <div className="qs-row">
              <span className="qs-label">近期审计记录:</span>
              {history.slice(0, 4).map((item) => (
                <button
                  key={item.scan_id}
                  type="button"
                  className={`qs-btn sm ${report?.scan_id === item.scan_id ? "primary" : ""}`}
                  onClick={() => handleSelectHistory(item.scan_id)}
                >
                  <span className="qs-mono">{item.target}</span> ({item.summary?.total ?? 0})
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {mode === "snippet" && (
        <section className="qs-card">
          <div className="qs-card-head">
            <span className="qs-card-title">
              <Code2 size={15} style={{ color: "var(--accent)" }} />
              源码与 Nginx / TLS 配置实时密码学审计
            </span>
            <div className="qs-row">
              {snippets.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  className="qs-btn sm"
                  onClick={() => {
                    setFilename(preset.filename);
                    setLanguage(preset.language);
                    setCodeContent(preset.content);
                  }}
                >
                  {preset.title}
                </button>
              ))}
            </div>
          </div>

          <div className="qs-row">
            <label className="qs-field" style={{ width: 240 }}>
              <span className="qs-label">文件名</span>
              <input
                className="qs-input qs-mono"
                value={filename}
                onChange={(e) => setFilename(e.target.value)}
              />
            </label>
            <label className="qs-field" style={{ width: 150 }}>
              <span className="qs-label">语法类型</span>
              <select
                className="qs-select qs-mono"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
              >
                <option value="nginx">nginx</option>
                <option value="python">python</option>
                <option value="ini">openssl / ini</option>
                <option value="go">go</option>
                <option value="java">java</option>
                <option value="typescript">typescript</option>
                <option value="cpp">cpp</option>
              </select>
            </label>
            <div style={{ alignSelf: "flex-end", marginLeft: "auto" }}>
              <button
                type="button"
                className="qs-btn primary"
                onClick={handleSnippetScan}
                disabled={busy}
              >
                <FileSearch size={13} />
                {busy ? "审计分析中..." : "开始密码资产审计"}
              </button>
            </div>
          </div>

          <textarea
            className="qs-textarea"
            rows={8}
            value={codeContent}
            onChange={(e) => setCodeContent(e.target.value)}
            placeholder="粘贴任意 Nginx TLS 配置、Python/Go/Java/C++ 密码调用代码或 OpenSSL 配置..."
          />
        </section>
      )}

      {mode === "cert" && (
        <ScannerCertPanel
          certs={certs}
          pemText={pemText}
          certResult={certResult}
          busy={busy}
          onChangePem={setPemText}
          onInspect={handleCertInspect}
        />
      )}

      {mode !== "cert" && report && (
        <ScannerFindingsTable
          report={report}
          severityFilter={severityFilter}
          expandedIds={expandedIds}
          onChangeFilter={setSeverityFilter}
          onToggleFinding={toggleFinding}
        />
      )}
    </div>
  );
};
