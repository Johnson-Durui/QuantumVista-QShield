import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  CloudJobRecord,
  CloudTelemetrySnapshot,
  QpuBackendProfile,
  SavedCircuit,
  SolverCatalogItem,
  SystemDoctorReport,
  ThemeMode,
  WORKSPACE_IDS,
  WorkspaceId,
} from "../types/cloud";
import {
  checkBackendConnection,
  DEFAULT_SAVED_CIRCUITS,
  FALLBACK_FLEET,
  fetchCloudMetrics,
  fetchFleetTopologies,
  fetchSolversCatalog,
  fetchSystemDoctor,
  listCloudJobs,
  listSavedCircuits,
} from "../engine/apiClient";
import { BUILTIN_SOLVER_CATALOG } from "../engine/solverCatalogData";

interface WorkspaceState {
  theme: ThemeMode;
  toggleTheme: () => void;
  activeWorkspace: WorkspaceId;
  setActiveWorkspace: (ws: WorkspaceId) => void;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  activeBackendId: string;
  setActiveBackendId: (id: string) => void;
  fleet: Record<string, QpuBackendProfile>;
  activeBackend: QpuBackendProfile;
  backendOnline: boolean;
  wsConnected: boolean;
  savedCircuits: SavedCircuit[];
  activeCircuitId: string;
  activeCircuitName: string;
  activeQasm: string;
  setActiveCircuit: (circuit: { id?: string; name: string; qasm: string; backend_id?: string }) => void;
  setActiveQasm: (qasm: string) => void;
  jobs: CloudJobRecord[];
  telemetry: CloudTelemetrySnapshot | null;
  doctor: SystemDoctorReport | null;
  solverCatalog: SolverCatalogItem[];
  selectedSolverMode: string;
  setSelectedSolverMode: (mode: string) => void;
  solverJumpSeq: number;
  commandOpen: boolean;
  setCommandOpen: (open: boolean) => void;
  refreshAll: () => Promise<void>;
  refreshCircuits: () => Promise<void>;
  refreshJobs: () => Promise<void>;
  openInStudio: (qasm: string, name: string, id?: string) => void;
  jumpToSolver: (mode: string) => void;
}

const WorkspaceContext = createContext<WorkspaceState | null>(null);

const THEME_STORAGE_KEY = "quantumvista_theme_v9";

function getInitialTheme(): ThemeMode {
  try {
    const fromQuery = new URLSearchParams(window.location.search).get("theme");
    if (fromQuery === "light" || fromQuery === "dark") return fromQuery;
  } catch {
    // ignore malformed URL
  }
  try {
    const saved =
      localStorage.getItem(THEME_STORAGE_KEY) ??
      localStorage.getItem("quantumvista_theme_v8") ??
      localStorage.getItem("quantumvista_theme_v7");
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // ignore storage restrictions
  }
  return "dark";
}

/** Deep-link support: `#cryptanalysis`, `#/qec`, `?workspace=studio`. */
function parseWorkspaceFromLocation(): WorkspaceId | null {
  try {
    const hash = window.location.hash.replace(/^#\/?/, "").trim().toLowerCase();
    const query = new URLSearchParams(window.location.search).get("workspace")?.toLowerCase() ?? "";
    const cand = (hash || query) as WorkspaceId;
    return WORKSPACE_IDS.includes(cand) ? cand : null;
  } catch {
    return null;
  }
}

export const WorkspaceProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);
  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceId>(() => parseWorkspaceFromLocation() ?? "overview");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [fleet, setFleet] = useState<Record<string, QpuBackendProfile>>(FALLBACK_FLEET);
  const [activeBackendId, setActiveBackendId] = useState<string>("wukong_12q_grid");
  const [backendOnline, setBackendOnline] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);

  const [savedCircuits, setSavedCircuits] = useState<SavedCircuit[]>(DEFAULT_SAVED_CIRCUITS);
  const [activeCircuitId, setActiveCircuitId] = useState<string>(DEFAULT_SAVED_CIRCUITS[0].id);
  const [activeCircuitName, setActiveCircuitName] = useState<string>(DEFAULT_SAVED_CIRCUITS[0].name);
  const [activeQasm, setActiveQasm] = useState<string>(DEFAULT_SAVED_CIRCUITS[0].qasm);

  const [jobs, setJobs] = useState<CloudJobRecord[]>([]);
  const [telemetry, setTelemetry] = useState<CloudTelemetrySnapshot | null>(null);
  const [doctor, setDoctor] = useState<SystemDoctorReport | null>(null);
  const [solverCatalog, setSolverCatalog] = useState<SolverCatalogItem[]>(BUILTIN_SOLVER_CATALOG);
  const [selectedSolverMode, setSelectedSolverMode] = useState<string>("lih_8q_uccsd_pes");
  const [solverJumpSeq, setSolverJumpSeq] = useState<number>(0);
  const [commandOpen, setCommandOpen] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // ignore
    }
  }, [theme]);

  // Global Ctrl+K / Cmd+K shortcut
  useEffect(() => {
    const target = `#${activeWorkspace}`;
    if (window.location.hash !== target) {
      try {
        window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}${target}`);
      } catch {
        // ignore history restrictions (file:// etc.)
      }
    }
  }, [activeWorkspace]);

  useEffect(() => {
    const onHash = () => {
      const ws = parseWorkspaceFromLocation();
      if (ws) setActiveWorkspace(ws);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Global Ctrl+K / Cmd+K shortcut
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setCommandOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const refreshCircuits = useCallback(async () => {
    const list = await listSavedCircuits();
    setSavedCircuits(list);
  }, []);

  const refreshJobs = useCallback(async () => {
    const [jList, metrics] = await Promise.all([listCloudJobs(40), fetchCloudMetrics()]);
    setJobs(jList);
    setTelemetry(metrics);
  }, []);

  const refreshAll = useCallback(async () => {
    const status = await checkBackendConnection();
    setBackendOnline(status === "ONLINE");
    const [fleetData, circuits, jList, metrics, doc, catalog] = await Promise.all([
      fetchFleetTopologies(),
      listSavedCircuits(),
      listCloudJobs(40),
      fetchCloudMetrics(),
      fetchSystemDoctor(),
      fetchSolversCatalog(),
    ]);
    setFleet(fleetData);
    setSavedCircuits(circuits);
    if (circuits.length > 0 && !circuits.some((c) => c.id === activeCircuitId)) {
      setActiveCircuitId(circuits[0].id);
      setActiveCircuitName(circuits[0].name);
      setActiveQasm(circuits[0].qasm);
    }
    setJobs(jList);
    setTelemetry(metrics);
    setDoctor(doc);
    setSolverCatalog(catalog);
  }, [activeCircuitId]);

  useEffect(() => {
    refreshAll();
  }, []);

  // Live /ws/jobs stream
  useEffect(() => {
    let ws: WebSocket | null = null;
    try {
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${window.location.host}/ws/jobs`);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onerror = () => setWsConnected(false);
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.event === "snapshot" && Array.isArray(msg.jobs)) {
            setJobs(msg.jobs);
          } else if (msg.event === "job_updated") {
            refreshJobs();
          }
        } catch {
          // ignore malformed ws payload
        }
      };
    } catch {
      setWsConnected(false);
    }
    return () => ws?.close();
  }, [refreshJobs]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  const toggleSidebar = useCallback(() => {
    setSidebarCollapsed((prev) => !prev);
  }, []);

  const setActiveCircuit = useCallback(
    (circuit: { id?: string; name: string; qasm: string; backend_id?: string }) => {
      if (circuit.id !== undefined) setActiveCircuitId(circuit.id);
      setActiveCircuitName(circuit.name);
      setActiveQasm(circuit.qasm);
      if (circuit.backend_id && fleet[circuit.backend_id]) {
        setActiveBackendId(circuit.backend_id);
      }
    },
    [fleet]
  );

  const openInStudio = useCallback(
    (qasm: string, name: string, id?: string) => {
      if (id) setActiveCircuitId(id);
      setActiveCircuitName(name);
      setActiveQasm(qasm);
      setActiveWorkspace("studio");
    },
    []
  );

  const jumpToSolver = useCallback((mode: string) => {
    setSelectedSolverMode(mode);
    setSolverJumpSeq((n) => n + 1);
    setActiveWorkspace("solvers");
  }, []);

  const activeBackend = fleet[activeBackendId] ?? Object.values(fleet)[0] ?? FALLBACK_FLEET.wukong_12q_grid;

  return (
    <WorkspaceContext.Provider
      value={{
        theme,
        toggleTheme,
        activeWorkspace,
        setActiveWorkspace,
        sidebarCollapsed,
        toggleSidebar,
        activeBackendId,
        setActiveBackendId,
        fleet,
        activeBackend,
        backendOnline,
        wsConnected,
        savedCircuits,
        activeCircuitId,
        activeCircuitName,
        activeQasm,
        setActiveCircuit,
        setActiveQasm,
        jobs,
        telemetry,
        doctor,
        solverCatalog,
        selectedSolverMode,
        setSelectedSolverMode,
        solverJumpSeq,
        commandOpen,
        setCommandOpen,
        refreshAll,
        refreshCircuits,
        refreshJobs,
        openInStudio,
        jumpToSolver,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
};

export function useWorkspace(): WorkspaceState {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace must be used within WorkspaceProvider");
  return ctx;
}
