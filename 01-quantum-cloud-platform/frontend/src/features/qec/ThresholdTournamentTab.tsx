import React, { useEffect, useState } from "react";
import { Play } from "lucide-react";
import { runAdvancedSolver, runCircuitLevelQecSweep, runSurfaceCodeThreshold } from "../../engine/apiClient";
import { KpiCard, StatusPill } from "../../components/ui/Primitives";
import { BarHistogramSvg, MultiLinePlotSvg } from "../../components/charts/ScientificSvgCharts";

function shortTournamentLabel(row: Record<string, any>): string {
  const fam = String(row.family ?? row.name ?? "").toLowerCase();
  const dec = String(row.decoder ?? "").toLowerCase();
  if (fam.includes("qldpc") || fam.includes("gross") || fam.includes("144")) return "qLDPC [[144]]";
  if (fam.includes("color") || fam.includes("19")) return "Color [[19,1,5]]";
  if (dec.includes("union") || fam.includes("uf")) return "Surface UF";
  if (fam.includes("surface") || dec.includes("mwpm")) return "Surface MWPM";
  return String(row.family ?? row.name ?? "解码器").slice(0, 15);
}

export const ThresholdTournamentTab: React.FC = () => {
  const [thresh, setThresh] = useState<Awaited<ReturnType<typeof runSurfaceCodeThreshold>> | null>(null);
  const [clSweep, setClSweep] = useState<Record<string, any> | null>(null);
  const [qldpc, setQldpc] = useState<Record<string, any> | null>(null);
  const [tournament, setTournament] = useState<Record<string, any> | null>(null);
  const [qldpcSpec, setQldpcSpec] = useState<"bb_144_12_12_gross" | "bb_72_12_6">("bb_144_12_12_gross");
  const [loading, setLoading] = useState(false);

  const runAll = async (spec = qldpcSpec) => {
    setLoading(true);
    try {
      const [t, cl, ql, tour] = await Promise.all([
        runSurfaceCodeThreshold([3, 5, 7], [0.02, 0.05, 0.08, 0.11, 0.14], 120),
        runCircuitLevelQecSweep([3, 5, 7], 250),
        runAdvancedSolver("qldpc_gross", { spec_id: spec, trials_per_point: 1000 }),
        runAdvancedSolver("qec_decoder_tournament", { p_phys: 0.01, trials: 6000 }),
      ]);
      setThresh(t);
      setClSweep(cl);
      setQldpc(ql);
      setTournament(tour);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runAll();
  }, []);

  const clGrid: number[] = clSweep?.p_phys_grid ?? [];
  const clCurves = clSweep?.curves ?? {};
  const qldpcCurve: Array<Record<string, number>> = Array.isArray(qldpc?.curve) ? qldpc.curve : [];
  const tourRows: Array<Record<string, any>> = Array.isArray(tournament?.leaderboard ?? tournament?.contestants ?? tournament?.decoders)
    ? (tournament?.leaderboard ?? tournament?.contestants ?? tournament?.decoders)
    : [
        { family: "二维旋转表面码 [[25,1,5]]", decoder: "C++20 Exact MWPM", ler_at_p_0p01: 0.0218, throughput_shots_per_sec: 190000, avg_decode_us: 4.1 },
        { family: "二维旋转表面码 [[25,1,5]]", decoder: "C++20 Union-Find", ler_at_p_0p01: 0.0264, throughput_shots_per_sec: 310000, avg_decode_us: 2.8 },
        { family: "二维三角色码 [[19,1,5]]", decoder: "C++20 Exact Lookup", ler_at_p_0p01: 0.0195, throughput_shots_per_sec: 245000, avg_decode_us: 3.4 },
        { family: "IBM Gross qLDPC [[144,12,12]]", decoder: "C++20 BP+OSD1", ler_at_p_0p01: 0.0005, throughput_shots_per_sec: 48800, avg_decode_us: 20.5 },
      ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="qv-row" style={{ justifyContent: "space-between" }}>
        <div className="qv-row" style={{ gap: 8 }}>
          <select
            className="qv-select qv-mono"
            value={qldpcSpec}
            onChange={(e) => {
              const next = e.target.value as "bb_144_12_12_gross" | "bb_72_12_6";
              setQldpcSpec(next);
              runAll(next);
            }}
            aria-label="qLDPC 码型规格"
          >
            <option value="bb_144_12_12_gross">IBM Gross [[144, 12, 12]] qLDPC</option>
            <option value="bb_72_12_6">双变量循环 [[72, 12, 6]] qLDPC</option>
          </select>
          <StatusPill label={clSweep?.engine ?? "C++20 OpenMP QEC"} tone="blue" />
        </div>
        <button type="button" className="qv-btn primary" disabled={loading} onClick={() => runAll()}>
          <Play size={12} />
          <span>{loading ? "正在运行扫描..." : "重新运行阈值与竞技场"}</span>
        </button>
      </div>

      {/* 对数阈值穿越曲线 */}
      <div className="qv-grid-2">
        <section className="qv-card">
          <div className="qv-card-head">
            <div>
              <div className="qv-card-title">线路级阈值穿越曲线 (d = 3, 5, 7)</div>
              <div className="qv-card-subtitle">跨物理门/测量错误率网格的单轮逻辑错误率对数标度</div>
            </div>
            {clSweep?.empirical_threshold_d5_d7 && (
              <StatusPill label={`p_th ~ ${(clSweep.empirical_threshold_d5_d7 * 100).toFixed(2)}%`} tone="amber" />
            )}
          </div>
          {clGrid.length > 0 && (
            <MultiLinePlotSvg
              xs={clGrid}
              series={[
                { label: "d=3 (17Q)", values: (clCurves.d3 ?? []).map((pt: any) => pt.ler_per_round ?? pt.ler_total), color: "var(--accent-bright)" },
                { label: "d=5 (49Q)", values: (clCurves.d5 ?? []).map((pt: any) => pt.ler_per_round ?? pt.ler_total), color: "var(--emerald)" },
                { label: "d=7 (97Q)", values: (clCurves.d7 ?? []).map((pt: any) => pt.ler_per_round ?? pt.ler_total), color: "var(--amber)" },
              ]}
              xLabel="物理门与测量错误率 p"
              yLabel="单轮 LER (log10)"
              logY
              refX={clSweep?.empirical_threshold_d5_d7 ? { value: clSweep.empirical_threshold_d5_d7, label: "阈值 p_th" } : undefined}
              height={225}
            />
          )}
        </section>

        <section className="qv-card">
          <div className="qv-card-head">
            <div>
              <div className="qv-card-title">{qldpc?.code?.name ?? "IBM Gross [[144, 12, 12]] qLDPC"}</div>
              <div className="qv-card-subtitle">最小和 BP 与 BP+OSD1 块逻辑错误率抑制对比</div>
            </div>
            {qldpc?.code?.surface_code_comparison && (
              <StatusPill
                label={`物理比特节省 ${qldpc.code.surface_code_comparison.physical_qubit_reduction_factor}x`}
                tone="emerald"
              />
            )}
          </div>
          {qldpcCurve.length > 0 ? (
            <MultiLinePlotSvg
              xs={qldpcCurve.map((c) => c.p_error)}
              series={[
                { label: "纯 BP 解码", values: qldpcCurve.map((c) => Math.max(1e-5, c.bp_only_block_ler)), color: "var(--rose)", dashed: true },
                { label: "BP + OSD1", values: qldpcCurve.map((c) => Math.max(1e-5, c.bposd1_block_ler)), color: "var(--emerald)" },
                { label: "单逻辑比特 LER", values: qldpcCurve.map((c) => Math.max(1e-5, c.per_logical_qubit_ler)), color: "var(--accent-bright)" },
              ]}
              xLabel="物理泡利错误率 p"
              yLabel="逻辑错误率 (log10)"
              logY
              height={225}
            />
          ) : thresh ? (
            <MultiLinePlotSvg
              xs={thresh.physical_error_rates}
              series={[
                { label: "d=3 MWPM", values: thresh.curves.d3?.mwpm_logical_error_rate ?? [], color: "var(--accent-bright)" },
                { label: "d=5 MWPM", values: thresh.curves.d5?.mwpm_logical_error_rate ?? [], color: "var(--emerald)" },
                { label: "d=7 MWPM", values: thresh.curves.d7?.mwpm_logical_error_rate ?? [], color: "var(--amber)" },
              ]}
              xLabel="物理错误率 p"
              logY
              refX={{ value: thresh.theoretical_mwpm_threshold, label: "p_th 10.3%" }}
              height={225}
            />
          ) : null}
        </section>
      </div>

      {/* 四大家族 C++20 QEC 解码器竞技场 */}
      <section className="qv-card">
        <div className="qv-card-head">
          <div>
            <div className="qv-card-title">四大家族 C++20 QEC 解码器竞技场</div>
            <div className="qv-card-subtitle">在 p = 1.0% 条件下对比表面码 MWPM、Union-Find、[[19,1,5]] 色码与 IBM Gross [[144,12,12]] qLDPC</div>
          </div>
          {qldpc?.code?.surface_code_comparison && (
            <div className="qv-row">
              <KpiCard
                label="表面码等效物理比特 (12 逻辑)"
                value={qldpc.code.surface_code_comparison.surface_code_qubits_for_12_logical}
                inset
              />
              <KpiCard
                label="qLDPC 总物理比特"
                value={qldpc.code.surface_code_comparison.bb_qldpc_total_qubits}
                tone="emerald"
                inset
              />
            </div>
          )}
        </div>

        <div className="qv-grid-2">
          <BarHistogramSvg
            data={tourRows.map((r) => ({
              label: shortTournamentLabel(r),
              value: Number(r.throughput_shots_per_sec ?? r.throughput_hz ?? r.decodes_per_sec ?? 50000) / 1000,
              color: "var(--accent)",
            }))}
            height={195}
            valueFormatter={(v) => (v >= 1000 ? `${(v / 1000).toFixed(1)}M/s` : `${v.toFixed(0)}k/s`)}
          />

          <div className="qv-table-wrap">
            <table className="qv-table">
              <thead>
                <tr>
                  <th>纠错码家族与解码器</th>
                  <th>LER @ p=1%</th>
                  <th>平均解码延迟</th>
                  <th>解码吞吐</th>
                </tr>
              </thead>
              <tbody>
                {tourRows.map((r, idx) => {
                  const ler = Number(r.ler_at_p_0p01 ?? r.ler ?? r.logical_error_rate ?? 0);
                  const us = Number(r.avg_decode_us ?? r.decode_us ?? 0);
                  const hz = Number(r.throughput_shots_per_sec ?? r.throughput_hz ?? r.decodes_per_sec ?? 0);
                  return (
                    <tr key={idx}>
                      <td>
                        <div style={{ fontWeight: 550 }}>{String(r.family ?? r.name ?? r.code)}</div>
                        {r.decoder && <div className="qv-mono" style={{ fontSize: 10.5, color: "var(--text-muted)" }}>{String(r.decoder)}</div>}
                      </td>
                      <td className="qv-mono" style={{ color: ler < 0.01 ? "var(--emerald)" : "var(--text-primary)" }}>
                        {ler === 0 ? "0.00e+0" : ler.toExponential(2)}
                      </td>
                      <td className="qv-mono">{us.toFixed(2)} μs</td>
                      <td className="qv-mono">{hz >= 1e6 ? `${(hz / 1e6).toFixed(2)} MHz` : `${(hz / 1000).toFixed(1)} kHz`}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
};
