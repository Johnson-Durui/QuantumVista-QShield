import React from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error?.message || "安全控制台渲染出现未预期异常",
    };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="qs-card" style={{ margin: "24px auto", maxWidth: 640 }}>
          <div className="qs-card-head">
            <span className="qs-card-title" style={{ color: "var(--risk-critical)" }}>
              <AlertTriangle size={16} />
              控制台工作台渲染异常
            </span>
          </div>
          <pre className="qs-code-block">{this.state.message}</pre>
          <div className="qs-row">
            <button
              type="button"
              className="qs-btn primary"
              onClick={() => this.setState({ hasError: false, message: "" })}
            >
              <RotateCcw size={14} />
              恢复当前工作台
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
