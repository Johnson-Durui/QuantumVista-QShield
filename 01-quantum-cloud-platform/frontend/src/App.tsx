import React, { Suspense, lazy } from "react";
import { WorkspaceProvider, useWorkspace } from "./store/WorkspaceContext";
import { Topbar } from "./components/layout/Topbar";
import { Sidebar } from "./components/layout/Sidebar";
import { CommandPalette } from "./components/layout/CommandPalette";
import { OverviewWorkspace } from "./features/overview/OverviewWorkspace";

const StudioWorkspace = lazy(() =>
  import("./features/studio/StudioWorkspace").then((m) => ({ default: m.StudioWorkspace }))
);
const RuntimeWorkspace = lazy(() =>
  import("./features/runtime/RuntimeWorkspace").then((m) => ({ default: m.RuntimeWorkspace }))
);
const QecWorkspace = lazy(() =>
  import("./features/qec/QecWorkspace").then((m) => ({ default: m.QecWorkspace }))
);
const SolversWorkspace = lazy(() =>
  import("./features/solvers/SolversWorkspace").then((m) => ({ default: m.SolversWorkspace }))
);
const SystemWorkspace = lazy(() =>
  import("./features/system/SystemWorkspace").then((m) => ({ default: m.SystemWorkspace }))
);
const QuantumCryptanalysisWorkspace = lazy(() =>
  import("./features/cryptanalysis/QuantumCryptanalysisWorkspace").then((m) => ({ default: m.QuantumCryptanalysisWorkspace }))
);

class WorkspaceErrorBoundary extends React.Component<
  { resetKey: string; children: React.ReactNode },
  { error: Error | null }
> {
  constructor(props: { resetKey: string; children: React.ReactNode }) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidUpdate(prevProps: { resetKey: string }) {
    if (prevProps.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }

  render() {
    if (this.state.error) {
      return (
        <div className="qv-card" style={{ padding: 24, gap: 10 }}>
          <div className="qv-card-title" style={{ color: "var(--rose)" }}>
            工作区渲染异常
          </div>
          <div className="qv-mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            {this.state.error.message}
          </div>
          <div>
            <button type="button" className="qv-btn primary" onClick={() => this.setState({ error: null })}>
              重试加载工作区
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

const WorkspaceStage: React.FC = () => {
  const { activeWorkspace } = useWorkspace();

  return (
    <div className="qv-shell">
      <Topbar />
      <div className="qv-body">
        <Sidebar />
        <main className="qv-main">
          <WorkspaceErrorBoundary resetKey={activeWorkspace}>
            <Suspense
              fallback={
                <div className="qv-card" style={{ padding: 28, textAlign: "center", color: "var(--text-muted)" }}>
                  正在加载工作区模块...
                </div>
              }
            >
              {activeWorkspace === "overview" && <OverviewWorkspace />}
              {activeWorkspace === "studio" && <StudioWorkspace />}
              {activeWorkspace === "runtime" && <RuntimeWorkspace />}
              {activeWorkspace === "qec" && <QecWorkspace />}
              {activeWorkspace === "solvers" && <SolversWorkspace />}
              {activeWorkspace === "cryptanalysis" && <QuantumCryptanalysisWorkspace />}
              {activeWorkspace === "system" && <SystemWorkspace />}
            </Suspense>
          </WorkspaceErrorBoundary>
        </main>
      </div>
      <CommandPalette />
    </div>
  );
};

export const App: React.FC = () => (
  <WorkspaceProvider>
    <WorkspaceStage />
  </WorkspaceProvider>
);
