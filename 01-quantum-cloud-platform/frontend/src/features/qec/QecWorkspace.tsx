import React, { useState } from "react";
import { Activity, Grid3x3, Sparkles } from "lucide-react";
import { SurfaceLatticeTab } from "./SurfaceLatticeTab";
import { ThresholdTournamentTab } from "./ThresholdTournamentTab";
import { MagicBosonicTab } from "./MagicBosonicTab";

export const QecWorkspace: React.FC = () => {
  const [tab, setTab] = useState<"lattice" | "threshold" | "bosonic">("lattice");

  return (
    <div className="qv-container">
      <div className="qv-page-head">
        <div>
          <h1 className="qv-page-title">FTQC 容错与量子纠错工程中心</h1>
          <p className="qv-page-desc">
            旋转表面码与 XZZX 偏置噪声解码、线路级阈值穿越、IBM Gross qLDPC、15-to-1 魔术态蒸馏与玻色子相空间。
          </p>
        </div>

        <div className="qv-tabs" role="tablist">
          <button
            type="button"
            className={`qv-tab ${tab === "lattice" ? "active" : ""}`}
            onClick={() => setTab("lattice")}
          >
            <Grid3x3 size={13} />
            <span>表面码与 XZZX 晶格</span>
          </button>
          <button
            type="button"
            className={`qv-tab ${tab === "threshold" ? "active" : ""}`}
            onClick={() => setTab("threshold")}
          >
            <Activity size={13} />
            <span>阈值与解码器竞技场</span>
          </button>
          <button
            type="button"
            className={`qv-tab ${tab === "bosonic" ? "active" : ""}`}
            onClick={() => setTab("bosonic")}
          >
            <Sparkles size={13} />
            <span>魔术态与玻色子</span>
          </button>
        </div>
      </div>

      {tab === "lattice" && <SurfaceLatticeTab />}
      {tab === "threshold" && <ThresholdTournamentTab />}
      {tab === "bosonic" && <MagicBosonicTab />}
    </div>
  );
};
