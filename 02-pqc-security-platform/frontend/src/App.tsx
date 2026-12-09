import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { connectAuditWebSocket, qshieldApi } from "./api/client";
import {
  CommandPalette,
  createNavigationCommands,
} from "./components/CommandPalette";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { ShellSidebar } from "./components/ShellSidebar";
import { ShellTopbar, type WorkbenchId } from "./components/ShellTopbar";
import type {
  AuditEventItem,
  OverviewSummary,
  SystemDoctorResponse,
} from "./types/qshield";

const OverviewWorkspace = React.lazy(() =>
  import("./workspaces/OverviewWorkspace").then((m) => ({
    default: m.OverviewWorkspace,
  }))
);
const ScannerWorkspace = React.lazy(() =>
  import("./workspaces/ScannerWorkspace").then((m) => ({
    default: m.ScannerWorkspace,
  }))
);
const KmsWorkspace = React.lazy(() =>
  import("./workspaces/KmsWorkspace").then((m) => ({
    default: m.KmsWorkspace,
  }))
);
const GatewayWorkspace = React.lazy(() =>
  import("./workspaces/GatewayWorkspace").then((m) => ({
    default: m.GatewayWorkspace,
  }))
);
const PkiWorkspace = React.lazy(() =>
  import("./workspaces/PkiWorkspace").then((m) => ({
    default: m.PkiWorkspace,
  }))
);
const DiagnosticsWorkspace = React.lazy(() =>
  import("./workspaces/DiagnosticsWorkspace").then((m) => ({
    default: m.DiagnosticsWorkspace,
  }))
);
const BitcoinQuantumWorkspace = React.lazy(() =>
  import("./workspaces/BitcoinQuantumWorkspace").then((m) => ({
    default: m.BitcoinQuantumWorkspace,
  }))
);

const THEME_STORAGE_KEY = "qshield_theme";

const VALID_WORKBENCHES: readonly WorkbenchId[] = [
  "overview",
  "scanner",
  "kms",
  "gateway",
  "pki",
  "diagnostics",
  "bitcoin",
];

function readUrlWorkbench(): WorkbenchId | null {
  try {
    const params = new URLSearchParams(window.location.search);
    const q = (
      params.get("workbench") ||
      params.get("tab") ||
      window.location.hash.replace(/^#\/?/, "")
    )
      .trim()
      .toLowerCase();
    if ((VALID_WORKBENCHES as readonly string[]).includes(q)) {
      return q as WorkbenchId;
    }
  } catch {
    // ignore URL parse errors
  }
  return null;
}

function readInitialWorkbench(): WorkbenchId {
  return readUrlWorkbench() ?? "overview";
}

function readInitialTheme(): "dark" | "light" {
  try {
    const params = new URLSearchParams(window.location.search);
    const qTheme = (params.get("theme") || "").toLowerCase();
    if (qTheme === "light" || qTheme === "dark") return qTheme;
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // ignore storage restrictions
  }
  return "dark";
}

function parseWsAuditEvent(raw: Record<string, unknown>): AuditEventItem | null {
  const payload =
    raw.event && typeof raw.event === "object"
      ? (raw.event as Record<string, unknown>)
      : raw.data && typeof raw.data === "object"
        ? (raw.data as Record<string, unknown>)
        : raw;

  if (!payload.action || !payload.detail_zh) return null;
  return {
    seq: Number(payload.seq || 0),
    id: String(payload.id || `ws-${Date.now()}`),
    timestamp: String(payload.timestamp || new Date().toISOString()),
    actor: String(payload.actor || "qshield"),
    action: String(payload.action),
    resource_type: String(payload.resource_type || "SYSTEM"),
    resource_id: String(payload.resource_id || "-"),
    detail_zh: String(payload.detail_zh),
    prev_hash: String(payload.prev_hash || ""),
    entry_hash: String(payload.entry_hash || `ws-${Date.now()}`),
  };
}

export const App: React.FC = () => {
  const [activeWorkbench, setActiveWorkbench] =
    useState<WorkbenchId>(readInitialWorkbench);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">(readInitialTheme);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);

  const [overview, setOverview] = useState<OverviewSummary | null>(null);
  const [doctor, setDoctor] = useState<SystemDoctorResponse | null>(null);
  const [liveEvents, setLiveEvents] = useState<AuditEventItem[]>([]);
  const [loadingGlobal, setLoadingGlobal] = useState(false);

  useEffect(() => {
    const onHashChange = () => {
      const next = readUrlWorkbench();
      if (next) setActiveWorkbench(next);
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // ignore
    }
  }, [theme]);

  const refreshGlobal = useCallback(async () => {
    setLoadingGlobal(true);
    try {
      const [ov, doc] = await Promise.all([
        qshieldApi.getOverviewSummary(),
        qshieldApi.getSystemDoctor(),
      ]);
      setOverview(ov);
      setDoctor(doc);
    } catch {
      // keep existing state when server is restarting
    } finally {
      setLoadingGlobal(false);
    }
  }, []);

  useEffect(() => {
    refreshGlobal();
  }, [refreshGlobal]);

  useEffect(() => {
    const disconnect = connectAuditWebSocket(
      (msg) => {
        const parsed = parseWsAuditEvent(msg);
        if (parsed) {
          setLiveEvents((prev) => [parsed, ...prev].slice(0, 25));
        }
      },
      (connected) => setWsConnected(connected)
    );
    return disconnect;
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((t) => (t === "dark" ? "light" : "dark"));
  }, []);

  const commands = useMemo(
    () =>
      createNavigationCommands(
        (id) => setActiveWorkbench(id),
        toggleTheme,
        refreshGlobal
      ),
    [toggleTheme, refreshGlobal]
  );

  const enginesReady =
    doctor?.native_core?.engines_ready ??
    overview?.native_core?.engines_ready ??
    7;
  const enginesTotal =
    doctor?.native_core?.engines_total ??
    overview?.native_core?.engines_total ??
    7;
  const auditChainValid =
    overview?.audit_chain?.valid ?? doctor?.audit_chain?.valid ?? true;

  return (
    <div className="qs-shell">
      <ShellTopbar
        activeWorkbench={activeWorkbench}
        theme={theme}
        wsConnected={wsConnected}
        onSelectOverview={() => setActiveWorkbench("overview")}
        onToggleTheme={toggleTheme}
        onOpenCommandPalette={() => setCmdOpen(true)}
      />

      <div className="qs-body">
        <ShellSidebar
          activeWorkbench={activeWorkbench}
          collapsed={sidebarCollapsed}
          engineLoadedCount={enginesReady}
          engineTotalCount={enginesTotal}
          auditChainValid={auditChainValid}
          onSelect={setActiveWorkbench}
          onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        />

        <main className="qs-main">
          <ErrorBoundary key={activeWorkbench}>
            <Suspense
              fallback={
                <div className="qs-card" style={{ maxWidth: 420 }}>
                  <span style={{ color: "var(--text-secondary)" }}>
                    正在加载安全工作台模块...
                  </span>
                </div>
              }
            >
              {activeWorkbench === "overview" && (
                <OverviewWorkspace
                  overview={overview}
                  liveEvents={liveEvents}
                  loading={loadingGlobal}
                  onRefresh={refreshGlobal}
                  onNavigate={setActiveWorkbench}
                />
              )}
              {activeWorkbench === "scanner" && (
                <ScannerWorkspace onDataMutated={refreshGlobal} />
              )}
              {activeWorkbench === "kms" && (
                <KmsWorkspace onDataMutated={refreshGlobal} />
              )}
              {activeWorkbench === "gateway" && (
                <GatewayWorkspace onDataMutated={refreshGlobal} />
              )}
              {activeWorkbench === "pki" && (
                <PkiWorkspace onDataMutated={refreshGlobal} />
              )}
              {activeWorkbench === "diagnostics" && (
                <DiagnosticsWorkspace
                  doctor={doctor}
                  onRefreshDoctor={refreshGlobal}
                />
              )}
              {activeWorkbench === "bitcoin" && (
                <BitcoinQuantumWorkspace onDataMutated={refreshGlobal} />
              )}
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>

      <CommandPalette
        open={cmdOpen}
        commands={commands}
        onClose={() => setCmdOpen(false)}
      />
    </div>
  );
};

export default App;
