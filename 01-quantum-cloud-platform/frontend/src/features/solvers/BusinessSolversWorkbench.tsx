import React, { useEffect, useRef, useState } from "react";
import { Download, FileSpreadsheet, Network, Play, RotateCcw, TrendingUp, Truck, Upload } from "lucide-react";
import {
  BusinessMaxCutResponse,
  BusinessPortfolioResponse,
  BusinessRoutingResponse,
} from "../../types/cloud";
import {
  solveBusinessMaxCut,
  solveBusinessPortfolio,
  solveBusinessRouting,
} from "../../engine/apiClient";
import { KpiCard, StatusPill, triggerDownload } from "../../components/ui/Primitives";
import { BarHistogramSvg } from "../../components/charts/ScientificSvgCharts";
import { EfficientFrontierSvg, MaxCutGraphSvg, VrpRouteMapSvg } from "./BusinessChartsSvg";
import {
  SAMPLE_MAXCUT_CSV,
  SAMPLE_MAXCUT_JSON,
  SAMPLE_PORTFOLIO_CSV,
  SAMPLE_PORTFOLIO_JSON,
  SAMPLE_VRP_CSV,
  SAMPLE_VRP_JSON,
} from "./businessPresets";

type BizMode = "portfolio" | "routing" | "maxcut";
type InputFormat = "csv" | "json";

export const BusinessSolversWorkbench: React.FC = () => {
  const [bizMode, setBizMode] = useState<BizMode>("portfolio");
  const [inputFmt, setInputFmt] = useState<InputFormat>("csv");
  const fileRef = useRef<HTMLInputElement | null>(null);

  // Portfolio state
  const [portCsv, setPortCsv] = useState(SAMPLE_PORTFOLIO_CSV);
  const [portJson, setPortJson] = useState(SAMPLE_PORTFOLIO_JSON);
  const [budgetK, setBudgetK] = useState(3);
  const [riskAversion, setRiskAversion] = useState(0.5);
  const [qaoaLayers, setQaoaLayers] = useState(2);
  const [portRes, setPortRes] = useState<BusinessPortfolioResponse | null>(null);

  // VRP state
  const [vrpCsv, setVrpCsv] = useState(SAMPLE_VRP_CSV);
  const [vrpJson, setVrpJson] = useState(SAMPLE_VRP_JSON);
  const [numVehicles, setNumVehicles] = useState(2);
  const [cvarAlpha, setCvarAlpha] = useState(0.25);
  const [vrpRes, setVrpRes] = useState<BusinessRoutingResponse | null>(null);

  // MaxCut state
  const [cutCsv, setCutCsv] = useState(SAMPLE_MAXCUT_CSV);
  const [cutJson, setCutJson] = useState(SAMPLE_MAXCUT_JSON);
  const [cutMaxDepth, setCutMaxDepth] = useState(2);
  const [cutRes, setCutRes] = useState<BusinessMaxCutResponse | null>(null);

  const [running, setRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const currentText =
    bizMode === "portfolio"
      ? inputFmt === "csv" ? portCsv : portJson
      : bizMode === "routing"
      ? inputFmt === "csv" ? vrpCsv : vrpJson
      : inputFmt === "csv" ? cutCsv : cutJson;

  const setCurrentText = (val: string) => {
    if (bizMode === "portfolio") inputFmt === "csv" ? setPortCsv(val) : setPortJson(val);
    else if (bizMode === "routing") inputFmt === "csv" ? setVrpCsv(val) : setVrpJson(val);
    else inputFmt === "csv" ? setCutCsv(val) : setCutJson(val);
  };

  const resetSample = () => {
    setErrorMsg("");
    if (bizMode === "portfolio") {
      setPortCsv(SAMPLE_PORTFOLIO_CSV);
      setPortJson(SAMPLE_PORTFOLIO_JSON);
    } else if (bizMode === "routing") {
      setVrpCsv(SAMPLE_VRP_CSV);
      setVrpJson(SAMPLE_VRP_JSON);
    } else {
      setCutCsv(SAMPLE_MAXCUT_CSV);
      setCutJson(SAMPLE_MAXCUT_JSON);
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const content = String(reader.result ?? "");
      if (file.name.toLowerCase().endsWith(".json")) {
        setInputFmt("json");
        if (bizMode === "portfolio") setPortJson(content);
        else if (bizMode === "routing") setVrpJson(content);
        else setCutJson(content);
      } else {
        setInputFmt("csv");
        if (bizMode === "portfolio") setPortCsv(content);
        else if (bizMode === "routing") setVrpCsv(content);
        else setCutCsv(content);
      }
      setErrorMsg("");
    };
    reader.readAsText(file);
    e.target.value = "";
  };

  const handleSolve = async (modeOverride?: BizMode) => {
    const active = modeOverride ?? bizMode;
    setRunning(true);
    setErrorMsg("");
    try {
      if (active === "portfolio") {
        const payload =
          inputFmt === "csv"
            ? { csv_text: portCsv, budget_k: budgetK, risk_aversion: riskAversion, qaoa_layers: qaoaLayers }
            : { assets: JSON.parse(portJson), budget_k: budgetK, risk_aversion: riskAversion, qaoa_layers: qaoaLayers };
        setPortRes(await solveBusinessPortfolio(payload));
      } else if (active === "routing") {
        const payload =
          inputFmt === "csv"
            ? { csv_text: vrpCsv, num_vehicles: numVehicles, cvar_alpha: cvarAlpha }
            : { stops: JSON.parse(vrpJson), num_vehicles: numVehicles, cvar_alpha: cvarAlpha };
        setVrpRes(await solveBusinessRouting(payload));
      } else {
        const depths = cutMaxDepth === 3 ? [1, 2, 3] : [1, 2];
        const payload =
          inputFmt === "csv"
            ? { csv_text: cutCsv, depths, seed: 2026 }
            : { edges: JSON.parse(cutJson), depths, seed: 2026 };
        setCutRes(await solveBusinessMaxCut(payload));
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "数据格式解析或求解失败");
    } finally {
      setRunning(false);
    }
  };

  useEffect(() => {
    handleSolve("portfolio");
  }, []);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* 3 业务场景切换 */}
      <div className="qv-row" style={{ justifyContent: "space-between" }}>
        <div className="qv-tabs" role="tablist" aria-label="真实业务数据优化场景">
          <button
            type="button"
            className={`qv-tab ${bizMode === "portfolio" ? "active" : ""}`}
            onClick={() => {
              setBizMode("portfolio");
              setErrorMsg("");
            }}
          >
            <TrendingUp size={13} />
            <span>投资组合优化 (CSV/JSON)</span>
          </button>
          <button
            type="button"
            className={`qv-tab ${bizMode === "routing" ? "active" : ""}`}
            onClick={() => {
              setBizMode("routing");
              setErrorMsg("");
              if (!vrpRes) handleSolve("routing");
            }}
          >
            <Truck size={13} />
            <span>物流路径 VRP (CSV/JSON)</span>
          </button>
          <button
            type="button"
            className={`qv-tab ${bizMode === "maxcut" ? "active" : ""}`}
            onClick={() => {
              setBizMode("maxcut");
              setErrorMsg("");
              if (!cutRes) handleSolve("maxcut");
            }}
          >
            <Network size={13} />
            <span>加权图 MaxCut (CSV/JSON)</span>
          </button>
        </div>

        <StatusPill label="支持粘贴 CSV / JSON 或上传本地数据文件" tone="emerald" dot />
      </div>

      {/* 左右分栏：数据导入与参数 + 可视化求解结果 */}
      <div className="qv-grid-side-main">
        {/* 左侧：业务数据导入编辑器 */}
        <aside className="qv-card" style={{ gap: 10 }}>
          <div className="qv-card-head">
            <div className="qv-card-title">
              <FileSpreadsheet size={14} color="var(--accent-bright)" />
              <span>
                {bizMode === "portfolio"
                  ? "资产收益与波动率数据"
                  : bizMode === "routing"
                  ? "仓库与配送节点坐标"
                  : "加权无向图边表数据"}
              </span>
            </div>

            <div className="qv-tabs">
              <button
                type="button"
                className={`qv-tab ${inputFmt === "csv" ? "active" : ""}`}
                style={{ height: 22, padding: "0 8px", fontSize: 11 }}
                onClick={() => setInputFmt("csv")}
              >
                CSV
              </button>
              <button
                type="button"
                className={`qv-tab ${inputFmt === "json" ? "active" : ""}`}
                style={{ height: 22, padding: "0 8px", fontSize: 11 }}
                onClick={() => setInputFmt("json")}
              >
                JSON
              </button>
            </div>
          </div>

          <div className="qv-row" style={{ gap: 6 }}>
            <input
              ref={fileRef}
              type="file"
              accept=".csv,.json,.txt"
              style={{ display: "none" }}
              onChange={handleFileUpload}
            />
            <button type="button" className="qv-btn sm" onClick={() => fileRef.current?.click()}>
              <Upload size={12} />
              <span>导入本地文件</span>
            </button>
            <button type="button" className="qv-btn sm ghost" onClick={resetSample}>
              <RotateCcw size={12} />
              <span>恢复示例</span>
            </button>
          </div>

          <textarea
            aria-label="业务数据输入文本框"
            className="qv-textarea"
            rows={10}
            style={{ minHeight: 200, fontSize: 11.5 }}
            value={currentText}
            onChange={(e) => setCurrentText(e.target.value)}
            spellCheck={false}
          />

          <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
            {bizMode === "portfolio"
              ? "CSV 表头: symbol,expected_return,volatility (支持 2-10 只资产)"
              : bizMode === "routing"
              ? "CSV 表头: id,x,y,demand (首行默认为中心仓库，支持 3-9 个点位)"
              : "CSV 表头: u,v,weight (支持 2-12 个顶点加权网络)"}
          </div>

          {/* 求解超参数区 */}
          <div className="qv-card-elevated" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {bizMode === "portfolio" && (
              <div className="qv-kpi-grid-3">
                <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                  <span>选股数 K</span>
                  <input
                    type="number"
                    className="qv-input qv-mono"
                    min={1}
                    max={8}
                    value={budgetK}
                    onChange={(e) => setBudgetK(Number(e.target.value))}
                  />
                </label>
                <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                  <span>风险厌恶 λ</span>
                  <input
                    type="number"
                    className="qv-input qv-mono"
                    min={0.1}
                    max={5.0}
                    step={0.1}
                    value={riskAversion}
                    onChange={(e) => setRiskAversion(Number(e.target.value))}
                  />
                </label>
                <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                  <span>QAOA 层数</span>
                  <input
                    type="number"
                    className="qv-input qv-mono"
                    min={1}
                    max={3}
                    value={qaoaLayers}
                    onChange={(e) => setQaoaLayers(Number(e.target.value))}
                  />
                </label>
              </div>
            )}

            {bizMode === "routing" && (
              <div className="qv-kpi-grid-2">
                <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                  <span>调度车辆数</span>
                  <input
                    type="number"
                    className="qv-input qv-mono"
                    min={1}
                    max={3}
                    value={numVehicles}
                    onChange={(e) => setNumVehicles(Number(e.target.value))}
                  />
                </label>
                <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                  <span>CVaR 尾部分位 α</span>
                  <input
                    type="number"
                    className="qv-input qv-mono"
                    min={0.05}
                    max={1.0}
                    step={0.05}
                    value={cvarAlpha}
                    onChange={(e) => setCvarAlpha(Number(e.target.value))}
                  />
                </label>
              </div>
            )}

            {bizMode === "maxcut" && (
              <label className="qv-row" style={{ justifyContent: "space-between", fontSize: 11.5, color: "var(--text-secondary)" }}>
                <span>QAOA 变分层深扫描</span>
                <select
                  className="qv-select qv-mono"
                  value={cutMaxDepth}
                  onChange={(e) => setCutMaxDepth(Number(e.target.value))}
                >
                  <option value={2}>p = 1, 2 (快速)</option>
                  <option value={3}>p = 1, 2, 3 (高精度)</option>
                </select>
              </label>
            )}

            <button type="button" className="qv-btn primary" disabled={running} onClick={() => handleSolve()}>
              <Play size={13} />
              <span>
                {running
                  ? "量子组合优化求解中..."
                  : bizMode === "portfolio"
                  ? "运行 QUBO / QAOA 组合优化"
                  : bizMode === "routing"
                  ? "运行 CVaR-QAOA 路径规划"
                  : "运行 QAOA 最大割求解"}
              </span>
            </button>
          </div>

          {errorMsg && (
            <div className="qv-card-elevated" style={{ borderColor: "rgba(239,68,68,0.45)", color: "var(--rose)", fontSize: 12 }}>
              {errorMsg}
            </div>
          )}
        </aside>

        {/* 右侧：专业业务结果图表与导出 */}
        <section style={{ display: "flex", flexDirection: "column", gap: 14, minWidth: 0 }}>
          {/* 1. 投资组合优化结果 */}
          {bizMode === "portfolio" && portRes && (
            <div className="qv-card">
              <div className="qv-card-head">
                <div>
                  <div className="qv-card-title">
                    <span>投资组合 QUBO / QAOA 优化结果</span>
                    <StatusPill
                      label={portRes.matches_exact_optimum ? "匹配全局精确最优" : "近似最优解"}
                      tone={portRes.matches_exact_optimum ? "emerald" : "blue"}
                      dot
                    />
                  </div>
                  <div className="qv-card-subtitle">
                    选中持仓: {portRes.selected_portfolio.symbols.join(" + ")} · 位串 {portRes.selected_portfolio.bitstring} · 耗时 {portRes.elapsed_ms.toFixed(2)} ms
                  </div>
                </div>
                <button
                  type="button"
                  className="qv-btn sm"
                  onClick={() => triggerDownload("quantumvista_portfolio_allocation.csv", portRes.csv_export, "text/csv;charset=utf-8")}
                >
                  <Download size={12} />
                  <span>导出配置 CSV</span>
                </button>
              </div>

              <div className="qv-kpi-grid-4">
                <KpiCard label="组合夏普比率" value={portRes.selected_portfolio.sharpe_ratio.toFixed(3)} sub={`精确最优 ${portRes.exact_optimum.sharpe_ratio.toFixed(3)}`} tone="emerald" inset />
                <KpiCard label="预期年化收益" value={`${(portRes.selected_portfolio.expected_return * 100).toFixed(2)}%`} tone="blue" inset />
                <KpiCard label="组合年化波动率" value={`${(portRes.selected_portfolio.portfolio_risk * 100).toFixed(2)}%`} inset />
                <KpiCard label="QAOA 采样命中率" value={`${(portRes.selected_portfolio.qaoa_probability * 100).toFixed(1)}%`} sub={`资产 ${portRes.num_assets} 选 ${portRes.budget_k}`} inset />
              </div>

              <div className="qv-grid-2">
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <div className="qv-card-title">资产配置权重分布</div>
                  <BarHistogramSvg
                    data={portRes.assets.map((a) => ({
                      label: a.symbol,
                      value: a.weight,
                      color: a.selected ? "var(--emerald)" : "var(--border-strong)",
                    }))}
                    height={215}
                  />
                </div>

                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <div className="qv-card-title">马科维茨风险-收益有效前沿</div>
                  <EfficientFrontierSvg points={portRes.efficient_frontier} height={215} />
                </div>
              </div>

              <div className="qv-table-wrap">
                <table className="qv-table compact">
                  <thead>
                    <tr>
                      <th>资产代码</th>
                      <th>预期年化收益</th>
                      <th>年化波动率</th>
                      <th>选中状态</th>
                      <th style={{ textAlign: "right" }}>目标权重</th>
                    </tr>
                  </thead>
                  <tbody>
                    {portRes.assets.map((a) => (
                      <tr key={a.symbol}>
                        <td className="qv-mono" style={{ fontWeight: 600 }}>{a.symbol}</td>
                        <td className="qv-mono">{(a.expected_return * 100).toFixed(2)}%</td>
                        <td className="qv-mono">{(a.volatility * 100).toFixed(2)}%</td>
                        <td>
                          <StatusPill label={a.selected ? "已入选" : "未入选"} tone={a.selected ? "emerald" : "default"} dot={a.selected} />
                        </td>
                        <td className="qv-mono" style={{ textAlign: "right", color: a.selected ? "var(--emerald)" : "var(--text-muted)" }}>
                          {(a.weight * 100).toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 2. 物流路径 VRP 结果 */}
          {bizMode === "routing" && vrpRes && (
            <div className="qv-card">
              <div className="qv-card-head">
                <div>
                  <div className="qv-card-title">
                    <span>物流车辆路径 VRP 最优调度方案</span>
                    <StatusPill
                      label={vrpRes.matches_exact_optimum ? "匹配全局最优里程" : "CVaR-QAOA 可行优解"}
                      tone="emerald"
                      dot
                    />
                  </div>
                  <div className="qv-card-subtitle">
                    中心仓 {vrpRes.depot.id} · {vrpRes.num_stops} 个点位 · {vrpRes.num_vehicles} 辆车 · 耗时 {vrpRes.elapsed_ms.toFixed(2)} ms
                  </div>
                </div>
                <button
                  type="button"
                  className="qv-btn sm"
                  onClick={() => triggerDownload("quantumvista_vrp_routes.json", JSON.stringify(vrpRes, null, 2), "application/json")}
                >
                  <Download size={12} />
                  <span>导出路径 JSON</span>
                </button>
              </div>

              <div className="qv-kpi-grid-4">
                <KpiCard label="QAOA 总配送里程" value={vrpRes.total_distance.toFixed(2)} sub={`精确最优 ${vrpRes.exact_optimal_distance.toFixed(2)}`} tone="blue" inset />
                <KpiCard label="贪心基线里程" value={vrpRes.greedy_baseline_distance.toFixed(2)} inset />
                <KpiCard
                  label="相对贪心节省率"
                  value={`${vrpRes.savings_pct >= 0 ? "+" : ""}${vrpRes.savings_pct.toFixed(2)}%`}
                  tone={vrpRes.savings_pct > 0 ? "emerald" : "default"}
                  inset
                />
                <KpiCard label="CVaR 采样概率" value={`${(vrpRes.cvar_qaoa_probability * 100).toFixed(1)}%`} inset />
              </div>

              <VrpRouteMapSvg data={vrpRes} height={290} />

              <div className="qv-table-wrap">
                <table className="qv-table compact">
                  <thead>
                    <tr>
                      <th>车辆编号</th>
                      <th>配送路径顺序</th>
                      <th style={{ textAlign: "right" }}>总载货需求</th>
                      <th style={{ textAlign: "right" }}>路线里程</th>
                    </tr>
                  </thead>
                  <tbody>
                    {vrpRes.routes.map((r) => (
                      <tr key={r.vehicle_id}>
                        <td className="qv-mono" style={{ fontWeight: 600 }}>车辆 #{r.vehicle_id}</td>
                        <td className="qv-mono">{r.stop_ids.join(" -> ")}</td>
                        <td className="qv-mono" style={{ textAlign: "right" }}>{r.total_demand}</td>
                        <td className="qv-mono" style={{ textAlign: "right", color: "var(--emerald)" }}>{r.distance.toFixed(3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 3. 加权图 MaxCut 结果 */}
          {bizMode === "maxcut" && cutRes && (
            <div className="qv-card">
              <div className="qv-card-head">
                <div>
                  <div className="qv-card-title">
                    <span>加权图 MaxCut 二分着色与 QAOA 结果</span>
                    <StatusPill label={`近似比 ${(cutRes.approximation_ratio * 100).toFixed(2)}%`} tone="emerald" dot />
                  </div>
                  <div className="qv-card-subtitle">
                    {cutRes.num_nodes} 顶点 · {cutRes.num_edges} 加权边 · 位串 {cutRes.cut_bitstring} · 耗时 {cutRes.elapsed_ms.toFixed(2)} ms
                  </div>
                </div>
                <button
                  type="button"
                  className="qv-btn sm"
                  onClick={() => triggerDownload("quantumvista_maxcut_partition.json", JSON.stringify(cutRes, null, 2), "application/json")}
                >
                  <Download size={12} />
                  <span>导出分区 JSON</span>
                </button>
              </div>

              <div className="qv-kpi-grid-4">
                <KpiCard label="QAOA 割值" value={cutRes.qaoa_cut_value.toFixed(2)} sub={`期望割值 ${cutRes.qaoa_expected_cut.toFixed(2)}`} tone="emerald" inset />
                <KpiCard label="精确最大割" value={cutRes.exact_max_cut.toFixed(2)} tone="blue" inset />
                <KpiCard label="近似比 (r)" value={cutRes.approximation_ratio.toFixed(4)} tone="emerald" inset />
                <KpiCard label="随机基线割值" value={cutRes.random_baseline_cut.toFixed(2)} inset />
              </div>

              <MaxCutGraphSvg data={cutRes} height={290} />

              <div className="qv-grid-2">
                <div className="qv-card-elevated" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <div className="qv-card-title">顶点二分集合</div>
                  <div style={{ fontSize: 12 }}>
                    <span style={{ color: "var(--accent-bright)", fontWeight: 600 }}>分区 A ({cutRes.set_a.length}): </span>
                    <span className="qv-mono">{cutRes.set_a.join(", ")}</span>
                  </div>
                  <div style={{ fontSize: 12 }}>
                    <span style={{ color: "var(--emerald)", fontWeight: 600 }}>分区 B ({cutRes.set_b.length}): </span>
                    <span className="qv-mono">{cutRes.set_b.join(", ")}</span>
                  </div>
                </div>

                <div className="qv-table-wrap">
                  <table className="qv-table compact">
                    <thead>
                      <tr>
                        <th>QAOA 层深 p</th>
                        <th>期望割值</th>
                        <th>近似比</th>
                        <th>最优解概率</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cutRes.depth_progression.map((dp) => (
                        <tr key={dp.depth_p}>
                          <td className="qv-mono">p = {dp.depth_p}</td>
                          <td className="qv-mono">{dp.expected_cut.toFixed(3)}</td>
                          <td className="qv-mono" style={{ color: "var(--emerald)" }}>{(dp.approximation_ratio * 100).toFixed(2)}%</td>
                          <td className="qv-mono">{(dp.optimal_prob * 100).toFixed(1)}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
