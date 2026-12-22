import React, { useState } from "react";
import { Layers, ListChecks } from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { KpiCard } from "../../components/ui/Primitives";
import { BatchPubWorkbench } from "./BatchPubWorkbench";
import { WorkloadLedger } from "./WorkloadLedger";

export const RuntimeWorkspace: React.FC = () => {
  const { jobs, telemetry, activeBackend } = useWorkspace();
  const [subTab, setSubTab] = useState<"batch" | "ledger">("batch");

  return (
    <div className="qv-container">
      <div className="qv-page-head">
        <div>
          <h1 className="qv-page-title">Runtime V2 与作业中心</h1>
          <p className="qv-page-desc">
            兼容 Qiskit Runtime V2 的 Sampler / Estimator PUB 批处理引擎、SHA-256 编译去重缓存与持久化作业台账。
          </p>
        </div>

        <div className="qv-tabs" role="tablist">
          <button
            type="button"
            className={`qv-tab ${subTab === "batch" ? "active" : ""}`}
            onClick={() => setSubTab("batch")}
          >
            <Layers size={13} />
            <span>批处理原语 (PUBs)</span>
          </button>
          <button
            type="button"
            className={`qv-tab ${subTab === "ledger" ? "active" : ""}`}
            onClick={() => setSubTab("ledger")}
          >
            <ListChecks size={13} />
            <span>作业台账 ({jobs.length})</span>
          </button>
        </div>
      </div>

      <div className="qv-kpi-grid-4">
        <KpiCard label="当前仿真架构" value={activeBackend.title} sub={`${activeBackend.backend_id} · ${activeBackend.num_qubits}Q`} />
        <KpiCard label="累计记录作业数" value={telemetry?.storage.total_jobs ?? jobs.length} sub={telemetry?.storage.db_driver ?? "sqlite-wal"} />
        <KpiCard
          label="编译缓存命中率"
          value={`${((telemetry?.cache.cache_hit_rate ?? 0) * 100).toFixed(1)}%`}
          sub={`命中 ${telemetry?.cache.cache_hits ?? 0} / 未命中 ${telemetry?.cache.cache_misses ?? 0}`}
          tone="blue"
        />
        <KpiCard label="OpenQASM 3.0 动态运行" value={telemetry?.qasm3_dynamic_runs ?? 0} sub="中段测量与经典前馈" />
      </div>

      {subTab === "batch" ? <BatchPubWorkbench /> : <WorkloadLedger />}
    </div>
  );
};
