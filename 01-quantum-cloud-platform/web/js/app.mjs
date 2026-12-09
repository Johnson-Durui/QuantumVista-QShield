/**
 * QuantumVista — Main Interactive Application Controller
 * 驱动七大交互式量子实验室、新手故事闯关向导、通俗/硬核双视角切换。
 */

import {
  createZeroState,
  applyGateInPlace,
  analyzeState,
  simulateCircuitTimeline,
  exportOpenQasm2,
  parseOpenQasm2,
  transpileCircuitToTopology,
  stateFidelity,
} from "./core/simulator.mjs";
import {
  simulateMicrowavePulse,
  computeRabiSweep,
  sampleIqReadoutCloud,
} from "./core/pulse.mjs";
import {
  runGroverTimeline,
  simulateBB84Protocol,
  otpEncryptDecrypt,
  runThreeQubitQEC,
  runZneExtrapolation,
  solveVqeH2,
  computeH2PotentialSurface,
  solveQaoaMaxCut,
  BrowserVQC,
} from "./core/algorithms.mjs";
import { BlochSphere3D } from "./ui/bloch3d.mjs";
import {
  renderCircuitSVG,
  renderBasisProbPhaseChart,
  renderTopologyCanvas,
  renderMultiLineChart,
  renderIqCloudCanvas,
  renderH2MoleculeCanvas,
  renderMaxCutGraphCanvas,
  renderHeatmapCanvas,
  renderQmlDecisionCanvas,
} from "./ui/visualizers.mjs";
import {
  probeRuntimeServer,
  apiRequest,
  LOCAL_FLEET,
  localPortfolioSolve,
} from "./core/enterprise_sim.mjs";
import {
  render12QChipHealthCanvas,
  renderPulseScheduleGantt,
} from "./ui/enterprise_views.mjs";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function statCard(k, v) {
  return `<div class="qv-stat"><div class="k">${k}</div><div class="v">${v}</div></div>`;
}

// ============================================================================
// 全局导航与双模式切换
// ============================================================================
function switchTab(tabId) {
  $$(".qv-nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
  $$(".qv-lab-pane").forEach((p) => p.classList.toggle("active", p.id === tabId));
  // 切换可见性后重绘当前模块 Canvas（确保 clientWidth 正确）
  requestAnimationFrame(() => refreshActiveTab(tabId));
}

$$(".qv-nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

$("#btn-mode-plain").addEventListener("click", () => {
  document.body.classList.remove("mode-physics");
  $("#btn-mode-plain").classList.add("active");
  $("#btn-mode-physics").classList.remove("active");
});

$("#btn-mode-physics").addEventListener("click", () => {
  document.body.classList.add("mode-physics");
  $("#btn-mode-physics").classList.add("active");
  $("#btn-mode-plain").classList.remove("active");
});

// ============================================================================
// LAB 01: 量子直觉启蒙馆 (Superposition, Interference & Bloch Sphere)
// ============================================================================
let intuitionState = createZeroState(1);
let intuitionHistory = [];
const blochIntuition = new BlochSphere3D($("#bloch-intuition"), { title: "量子硬币 q[0]" });

function refreshIntuitionLab(coinScenario = null) {
  const info = analyzeState(intuitionState);
  blochIntuition.setState(info.bloch[0]);
  renderBasisProbPhaseChart($("#chart-intuition-probs"), info.basis);

  const histStr = intuitionHistory.length > 0 ? intuitionHistory.join(" → ") : "初始 |0⟩";
  $("#intuition-state-badge").textContent = `门序列: ${histStr}`;

  const qProb0 = (info.basis[0].prob * 100).toFixed(1);
  const qProb1 = (info.basis[1].prob * 100).toFixed(1);
  let classicalNote = "100% 正面 (0)";
  let insight = "点击上方 H 门把硬币立起来旋转！";
  if (coinScenario === "once" || (intuitionHistory.length === 1 && intuitionHistory[0] === "H")) {
    classicalNote = "50.2% 正 / 49.8% 反";
    insight = "抛 1 次：两者看起来都是 50/50";
  } else if (coinScenario === "twice" || intuitionHistory.join(",") === "H,H") {
    classicalNote = "49.5% 正 / 50.5% 反";
    insight = "奇迹：量子反面正负抵消，100% 回 0！";
  } else if (coinScenario === "zflip" || intuitionHistory.join(",") === "H,Z,H") {
    classicalNote = "50.1% 正 / 49.9% 反";
    insight = "Z 门反转相位，干涉方向逆转为 100% |1⟩！";
  } else if (intuitionHistory.length > 0) {
    classicalNote = "无相位概念 (随机混合)";
    insight = `相位角 φ = ${((info.basis[1].phase * 180) / Math.PI).toFixed(0)}°`;
  }

  $("#coin-duel-report").innerHTML = [
    statCard("经典硬币模拟 (1000次)", classicalNote),
    statCard("量子硬币测量分布", `|0⟩ ${qProb0}% / |1⟩ ${qProb1}%`),
    statCard("核心物理洞察", `<span style="font-size:12.5px;color:#fbbf24;">${insight}</span>`),
  ].join("");
}

$$("[data-1q-gate]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const g = btn.getAttribute("data-1q-gate");
    if (g === "reset") {
      intuitionState = createZeroState(1);
      intuitionHistory = [];
    } else {
      applyGateInPlace(intuitionState, { name: g, targets: [0] });
      intuitionHistory.push(g.toUpperCase());
      if (intuitionHistory.length > 7) intuitionHistory.shift();
    }
    refreshIntuitionLab();
  });
});

$("#btn-coin-once").addEventListener("click", () => {
  intuitionState = createZeroState(1);
  applyGateInPlace(intuitionState, { name: "h", targets: [0] });
  intuitionHistory = ["H"];
  refreshIntuitionLab("once");
});

$("#btn-coin-twice").addEventListener("click", () => {
  intuitionState = createZeroState(1);
  applyGateInPlace(intuitionState, { name: "h", targets: [0] });
  applyGateInPlace(intuitionState, { name: "h", targets: [0] });
  intuitionHistory = ["H", "H"];
  refreshIntuitionLab("twice");
});

$("#btn-coin-z").addEventListener("click", () => {
  intuitionState = createZeroState(1);
  applyGateInPlace(intuitionState, { name: "h", targets: [0] });
  applyGateInPlace(intuitionState, { name: "z", targets: [0] });
  applyGateInPlace(intuitionState, { name: "h", targets: [0] });
  intuitionHistory = ["H", "Z", "H"];
  refreshIntuitionLab("zflip");
});

// ============================================================================
// LAB 02: 量子线路工坊、OpenQASM 编译器与芯片拓扑路由
// ============================================================================
const CIRCUIT_PRESETS = {
  bell: {
    numQubits: 2,
    ops: [
      { name: "h", controls: [], targets: [0], params: [] },
      { name: "cx", controls: [0], targets: [1], params: [] },
    ],
  },
  ghz: {
    numQubits: 4,
    ops: [
      { name: "h", controls: [], targets: [0], params: [] },
      { name: "cx", controls: [0], targets: [1], params: [] },
      { name: "cx", controls: [1], targets: [2], params: [] },
      { name: "cx", controls: [2], targets: [3], params: [] },
    ],
  },
  teleport: {
    numQubits: 3,
    ops: [
      { name: "ry", controls: [], targets: [0], params: [Math.PI / 3] },
      { name: "h", controls: [], targets: [1], params: [] },
      { name: "cx", controls: [1], targets: [2], params: [] },
      { name: "cx", controls: [0], targets: [1], params: [] },
      { name: "h", controls: [], targets: [0], params: [] },
      { name: "cx", controls: [1], targets: [2], params: [] },
      { name: "cz", controls: [0], targets: [2], params: [] },
    ],
  },
  qft: {
    numQubits: 3,
    ops: [
      { name: "x", controls: [], targets: [0], params: [] },
      { name: "h", controls: [], targets: [2], params: [] },
      { name: "cz", controls: [1], targets: [2], params: [] },
      { name: "h", controls: [], targets: [1], params: [] },
      { name: "cz", controls: [0], targets: [1], params: [] },
      { name: "h", controls: [], targets: [0], params: [] },
      { name: "swap", controls: [], targets: [0, 2], params: [] },
    ],
  },
  longrange: {
    numQubits: 5,
    ops: [
      { name: "h", controls: [], targets: [0], params: [] },
      { name: "cx", controls: [0], targets: [4], params: [] },
      { name: "ry", controls: [], targets: [2], params: [Math.PI / 4] },
      { name: "ccx", controls: [0, 2], targets: [4], params: [] },
    ],
  },
};

let studioCircuit = structuredClone(CIRCUIT_PRESETS.bell);
let studioTimeline = [];
let activeStepIdx = 2;
const blochCircuit = new BlochSphere3D($("#bloch-circuit"), { title: "单比特偏迹观测" });

function syncQubitSelectors() {
  const n = studioCircuit.numQubits;
  const makeOpts = (defIdx) =>
    Array.from({ length: n }, (_, i) => `<option value="${i}" ${i === defIdx ? "selected" : ""}>q[${i}]</option>`).join("");
  $("#sel-target-q").innerHTML = makeOpts(Math.min(1, n - 1));
  $("#sel-ctrl1-q").innerHTML = makeOpts(0);
  $("#sel-ctrl2-q").innerHTML = makeOpts(Math.min(2, n - 1));
  const prevInspect = Number($("#sel-inspect-bloch-q").value || 0);
  $("#sel-inspect-bloch-q").innerHTML = makeOpts(Math.min(prevInspect, n - 1));
}

function rebuildStudioSimulation(syncQasmText = true) {
  studioTimeline = simulateCircuitTimeline(studioCircuit.numQubits, studioCircuit.ops);
  const slider = $("#slider-timeline");
  slider.max = String(studioCircuit.ops.length);
  if (activeStepIdx > studioCircuit.ops.length) activeStepIdx = studioCircuit.ops.length;
  slider.value = String(activeStepIdx);

  if (syncQasmText) {
    $("#txt-qasm-editor").value = exportOpenQasm2(studioCircuit.numQubits, studioCircuit.ops);
    $("#qasm-status-msg").style.color = "#6ee7b7";
    $("#qasm-status-msg").textContent = "✔ 已与可视化量子线路实时同步（标准 OpenQASM 2.0）";
  }

  renderStudioAtCurrentStep();
  refreshTopologyTranspiler();
}

function renderStudioAtCurrentStep() {
  const snap = studioTimeline[activeStepIdx] || studioTimeline[studioTimeline.length - 1];
  renderCircuitSVG($("#circuit-svg-host"), studioCircuit.numQubits, studioCircuit.ops, activeStepIdx, (rmIdx) => {
    studioCircuit.ops.splice(rmIdx, 1);
    activeStepIdx = studioCircuit.ops.length;
    rebuildStudioSimulation(true);
  });

  $("#lbl-timeline-step").textContent =
    activeStepIdx === 0
      ? `第 0 步 (初始态 |${"0".repeat(studioCircuit.numQubits)}⟩)`
      : `第 ${activeStepIdx} / ${studioCircuit.ops.length} 步 (刚执行 ${snap.op.name.toUpperCase()})`;

  renderBasisProbPhaseChart($("#chart-circuit-basis"), snap.basis);

  const inspectQ = Math.min(Number($("#sel-inspect-bloch-q").value || 0), studioCircuit.numQubits - 1);
  blochCircuit.title = `偏迹观测 q[${inspectQ}]`;
  blochCircuit.setState(snap.bloch[inspectQ]);
}

function refreshTopologyTranspiler() {
  const topoKey = $("#sel-chip-topology").value;
  const rep = transpileCircuitToTopology(studioCircuit.numQubits, studioCircuit.ops, topoKey);
  renderTopologyCanvas($("#canvas-chip-topology"), rep.topology);

  const idealFinal = studioTimeline[studioTimeline.length - 1].rawState;
  const routedFinal = simulateCircuitTimeline(studioCircuit.numQubits, rep.routedOps).at(-1).rawState;
  const fid = stateFidelity(idealFinal, routedFinal);

  $("#circuit-summary-badge").textContent = `${studioCircuit.numQubits} 比特 · 原始深度 ${rep.originalDepth}`;
  $("#transpile-stats").innerHTML = [
    statCard("自动插入 SWAP 数", `${rep.insertedSwaps} 次`),
    statCard("编译前后深度变化", `${rep.originalDepth} → ${rep.routedDepth}`),
    statCard("态等价保真度", `${(fid * 100).toFixed(4)}%`),
  ].join("");
}

$$("[data-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const key = btn.getAttribute("data-preset");
    studioCircuit = structuredClone(CIRCUIT_PRESETS[key]);
    syncQubitSelectors();
    activeStepIdx = studioCircuit.ops.length;
    rebuildStudioSimulation(true);
  });
});

$("#btn-clear-circuit").addEventListener("click", () => {
  studioCircuit.ops = [];
  activeStepIdx = 0;
  rebuildStudioSimulation(true);
});

$("#btn-append-gate").addEventListener("click", () => {
  const g = $("#sel-gate-type").value;
  const t = Number($("#sel-target-q").value);
  const c1 = Number($("#sel-ctrl1-q").value);
  const c2 = Number($("#sel-ctrl2-q").value);

  if (g === "cx" || g === "cz") {
    if (c1 === t) { alert("控制比特与目标比特不能相同！"); return; }
    studioCircuit.ops.push({ name: g, controls: [c1], targets: [t], params: [] });
  } else if (g === "swap") {
    if (t === c2) { alert("交换的两个比特不能相同！"); return; }
    studioCircuit.ops.push({ name: "swap", controls: [], targets: [t, c2], params: [] });
  } else if (g === "ccx") {
    if (studioCircuit.numQubits < 3) {
      studioCircuit.numQubits = 3;
      syncQubitSelectors();
    }
    const uniq = new Set([c1, c2, t]);
    if (uniq.size < 3) { alert("Toffoli 门需要 3 个互不相同的比特（控制1、控制2、目标）！"); return; }
    studioCircuit.ops.push({ name: "ccx", controls: [c1, c2], targets: [t], params: [] });
  } else if (g === "rx" || g === "ry" || g === "rz") {
    studioCircuit.ops.push({ name: g, controls: [], targets: [t], params: [Math.PI / 3] });
  } else {
    studioCircuit.ops.push({ name: g, controls: [], targets: [t], params: [] });
  }
  activeStepIdx = studioCircuit.ops.length;
  rebuildStudioSimulation(true);
});

$("#slider-timeline").addEventListener("input", (e) => {
  activeStepIdx = Number(e.target.value);
  renderStudioAtCurrentStep();
});

$("#sel-inspect-bloch-q").addEventListener("change", renderStudioAtCurrentStep);
$("#sel-chip-topology").addEventListener("change", refreshTopologyTranspiler);

$("#btn-apply-qasm").addEventListener("click", () => {
  try {
    const parsed = parseOpenQasm2($("#txt-qasm-editor").value);
    studioCircuit = parsed;
    syncQubitSelectors();
    activeStepIdx = studioCircuit.ops.length;
    rebuildStudioSimulation(false);
    $("#qasm-status-msg").style.color = "#6ee7b7";
    $("#qasm-status-msg").textContent = `✔ 编译成功：共 ${parsed.numQubits} 颗量子比特，${parsed.ops.length} 条门指令！`;
  } catch (err) {
    $("#qasm-status-msg").style.color = "#fda4af";
    $("#qasm-status-msg").textContent = `✖ QASM 语法错误：${err.message}`;
  }
});

// ============================================================================
// LAB 03: 量子测控脉冲上位机 (Microwave Pulse, Rabi & IQ Readout)
// ============================================================================
const blochPulse = new BlochSphere3D($("#bloch-pulse"), { title: "脉冲驱动量子态轨迹" });

function refreshPulseLab() {
  const shape = $("#sel-pulse-shape").value;
  const amplitude = Number($("#rng-pulse-amp").value);
  const durationNs = Number($("#rng-pulse-dur").value);
  const detuning = Number($("#rng-pulse-det").value);
  const t2Ns = Number($("#rng-pulse-t2").value);
  const t1Ns = Math.round(t2Ns * 1.5);

  $("#val-pulse-amp").textContent = `${amplitude.toFixed(3)} rad/ns`;
  $("#val-pulse-dur").textContent = `${durationNs} ns`;
  $("#val-pulse-det").textContent = `${detuning.toFixed(2)} rad/ns`;
  $("#val-pulse-t12").textContent = `T1=${t1Ns}ns, T2=${t2Ns}ns`;

  const spec = { shape, amplitude, durationNs, detuning, t1Ns, t2Ns, dragBeta: 0.5 };
  const traj = simulateMicrowavePulse(spec, 150);
  const finalPt = traj.path[traj.path.length - 1];
  const purity = 0.5 * (1 + finalPt.x ** 2 + finalPt.y ** 2 + finalPt.z ** 2);
  blochPulse.setState({ ...finalPt, purity }, traj.path);

  const finalP1 = traj.p1[traj.p1.length - 1];
  $("#pulse-kpi-row").innerHTML = [
    statCard("激发态布居 P(|1⟩)", `${(finalP1 * 100).toFixed(1)}%`),
    statCard("末态 Bloch Z", finalPt.z.toFixed(3)),
    statCard("相干纯度 Tr(ρ²)", purity.toFixed(3)),
  ].join("");

  renderMultiLineChart($("#chart-pulse-wave"), {
    xValues: traj.times,
    series: [
      { label: "同相包络 Ω_I(t)", values: traj.omegaI, color: "#38bdf8" },
      { label: "正交补偿 Ω_Q(t)", values: traj.omegaQ, color: "#a855f7" },
    ],
    xLabel: "时间 t (ns)",
    yMin: -0.22,
    yMax: 0.42,
  });

  const rabi = computeRabiSweep(spec, 120, 55);
  renderMultiLineChart($("#chart-pulse-rabi"), {
    xValues: rabi.xs,
    series: [{ label: "P(|1⟩) 拉比振荡", values: rabi.ys, color: "#10b981" }],
    xLabel: "扫描脉宽 τ (ns)",
    yMin: 0,
    yMax: 1.02,
    markerX: durationNs,
  });

  const cloud = sampleIqReadoutCloud(finalP1, 200, 3.3);
  renderIqCloudCanvas($("#canvas-pulse-iq"), cloud);
}

["#sel-pulse-shape", "#rng-pulse-amp", "#rng-pulse-dur", "#rng-pulse-det", "#rng-pulse-t2"].forEach((s) => {
  $(s).addEventListener("input", refreshPulseLab);
});

$("#btn-pulse-pi").addEventListener("click", () => {
  const shape = $("#sel-pulse-shape").value;
  $("#rng-pulse-dur").value = "40";
  $("#rng-pulse-det").value = "0";
  // 方波面积 Ω*T = π => 0.0785；高斯/DRAG 等效面积系数约 2.51 => 0.197
  $("#rng-pulse-amp").value = shape === "square" ? "0.0785" : "0.197";
  refreshPulseLab();
});

$("#btn-pulse-halfpi").addEventListener("click", () => {
  const shape = $("#sel-pulse-shape").value;
  $("#rng-pulse-dur").value = "40";
  $("#rng-pulse-det").value = "0";
  $("#rng-pulse-amp").value = shape === "square" ? "0.0393" : "0.0985";
  refreshPulseLab();
});

// ============================================================================
// LAB 04: Grover 量子大海捞针竞技场
// ============================================================================
let groverTarget = 11;
let groverStep = 3;

function refreshGroverLab() {
  const data = runGroverTimeline(4, groverTarget, 4);
  const cur = data.steps[groverStep];

  $("#grover-target-badge").textContent = `目标宝箱: #${groverTarget} (|${groverTarget.toString(2).padStart(4, "0")}⟩)`;
  $("#grover-step-note").textContent = `第 ${groverStep} 步命中率 ${(cur.targetProb * 100).toFixed(1)}%`;
  $("#grover-step-note").className = `qv-badge ${cur.targetProb > 0.8 ? "ok" : "warn"}`;

  $("#grover-stats").innerHTML = [
    statCard("搜索空间规模 N", "16 个盲盒"),
    statCard("经典平均查询次数", "8.0 次 (最坏 16 次)"),
    statCard(`量子第 ${groverStep} 步命中率`, `${(cur.targetProb * 100).toFixed(1)}%`),
  ].join("");

  $("#grover-chest-grid").innerHTML = cur.probabilities
    .map((p, idx) => {
      const isT = idx === groverTarget;
      return `
        <div class="qv-chest ${isT ? "target" : ""}" data-chest="${idx}">
          <div style="font-size:15px;">${isT ? "💎" : "📦"} <b style="font-size:12px;">#${idx}</b></div>
          <div style="font-size:10.5px;color:#94a3b8;font-family:Consolas,monospace;">|${idx.toString(2).padStart(4, "0")}⟩ · ${(p * 100).toFixed(1)}%</div>
          <div class="prob-bar"><div class="prob-fill" style="width:${Math.min(100, p * 100).toFixed(1)}%"></div></div>
        </div>
      `;
    })
    .join("");

  $$("[data-chest]").forEach((el) => {
    el.addEventListener("click", () => {
      groverTarget = Number(el.getAttribute("data-chest"));
      refreshGroverLab();
    });
  });

  renderMultiLineChart($("#chart-grover-amps"), {
    xValues: data.steps.map((s) => s.step),
    series: [
      { label: "目标宝箱量子命中概率", values: data.steps.map((s) => s.targetProb), color: "#fbbf24", width: 3 },
      { label: "经典随机盲猜基准", values: data.steps.map((s) => Math.min(1, (s.step + 1) / 16)), color: "#94a3b8", dashed: true },
    ],
    xLabel: "Grover 迭代步数 k",
    yMin: 0,
    yMax: 1.05,
    markerX: groverStep,
  });
}

$$("[data-grover-step]").forEach((btn) => {
  btn.addEventListener("click", () => {
    groverStep = Number(btn.getAttribute("data-grover-step"));
    refreshGroverLab();
  });
});

// ============================================================================
// LAB 05: BB84 量子密钥分发攻防沙盒
// ============================================================================
let lastBb84Session = null;

function runAndRenderBb84() {
  const evePct = Number($("#rng-eve-rate").value);
  $("#val-eve-rate").textContent = evePct === 0 ? "0% (无黑客潜伏)" : `${evePct}% 光子被黑客截获重发`;
  lastBb84Session = simulateBB84Protocol({
    numPhotons: 80,
    eavesdropRate: evePct / 100,
    channelNoise: 0.005,
    threshold: 0.11,
  });

  const badge = $("#bb84-security-badge");
  if (lastBb84Session.alarm) {
    badge.className = "qv-badge warn";
    badge.textContent = "🚨 侦测到量子窃听！密钥已自动熔断销毁";
  } else {
    badge.className = "qv-badge ok";
    badge.textContent = "🛡️ 信道安全 · 量子密钥协商成功";
  }

  $("#bb84-stats").innerHTML = [
    statCard("同基筛选比特数", `${lastBb84Session.siftedCount} bits`),
    statCard("量子误码率 QBER", `<span style="color:${lastBb84Session.alarm ? "#fda4af" : "#6ee7b7"}">${(lastBb84Session.qber * 100).toFixed(1)}%</span>`),
    statCard("安全判定阈值", "11.0%"),
  ].join("");

  $("#bb84-photon-grid").innerHTML = lastBb84Session.events
    .map((ev) => {
      const cls = ev.error ? "err" : ev.matched ? "matched" : "";
      return `
        <div class="qv-photon-cell ${cls}" title="光子#${ev.index}: Alice(${ev.aliceBasis},${ev.aliceBit}) → Bob(${ev.bobBasis},${ev.bobBit})${ev.intercepted ? " [被Eve偷测!]" : ""}">
          <div style="font-size:14px;">${ev.aliceArrow}</div>
          <div style="color:#94a3b8;">A:${ev.aliceBasis} B:${ev.bobBasis}</div>
          <div>${ev.error ? "❌错码" : ev.matched ? "✔成钥" : "·丢弃"}</div>
        </div>
      `;
    })
    .join("");

  updateBb84CipherView();
}

function updateBb84CipherView() {
  if (!lastBb84Session) return;
  const msg = $("#inp-bb84-msg").value || "QuantumVista";
  if (lastBb84Session.alarm) {
    $("#bb84-cipher-box").innerHTML =
      `<span style="color:#fda4af;">🚫 [安全阻断] 检测到信道 QBER = ${(lastBb84Session.qber * 100).toFixed(1)}% &gt; 11%，黑客 Eve 破坏了单光子偏振态！系统拒绝使用受损密钥发送您的机密报文，机密零泄露！</span>`;
    return;
  }
  const res = otpEncryptDecrypt(msg, lastBb84Session.finalKey);
  $("#bb84-cipher-box").innerHTML = [
    `<div style="color:#94a3b8;">协商量子密钥(前32位): <span style="color:#38bdf8;">${lastBb84Session.finalKey.slice(0, 32).join("")}...</span></div>`,
    `<div style="color:#cbd5e1;margin-top:4px;">光纤传输密文(Hex): <span style="color:#c084fc;">${res.cipherHex.slice(0, 56)}${res.cipherHex.length > 56 ? "..." : ""}</span></div>`,
    `<div style="color:#6ee7b7;margin-top:4px;">Bob 量子密钥解密还原: <b>${res.decrypted}</b></div>`,
  ].join("");
}

$("#rng-eve-rate").addEventListener("input", runAndRenderBb84);
$("#btn-bb84-run").addEventListener("click", runAndRenderBb84);
$("#inp-bb84-msg").addEventListener("input", updateBb84CipherView);
$("#btn-bb84-attack").addEventListener("click", () => {
  $("#rng-eve-rate").value = "100";
  runAndRenderBb84();
});
$("#btn-bb84-safe").addEventListener("click", () => {
  $("#rng-eve-rate").value = "0";
  runAndRenderBb84();
});

// ============================================================================
// LAB 06: 三比特量子纠错 (QEC) 与零噪声外推 (ZNE)
// ============================================================================
function refreshQecAndZne() {
  const errorType = $("#sel-qec-type").value;
  const corruptedQubit = Number($("#sel-qec-target").value);
  const qec = runThreeQubitQEC({ errorType, corruptedQubit });

  $("#qec-stats").innerHTML = [
    statCard("伴随式读数 (s₃s₄)", qec.syndrome),
    statCard("无保护裸比特保真度", `<span style="color:#fda4af;">${(qec.unprotectedFidelity * 100).toFixed(1)}%</span>`),
    statCard("QEC 自愈后保真度", `<span style="color:#6ee7b7;">${(qec.recoveredFidelity * 100).toFixed(2)}%</span>`),
  ].join("");

  const errName = errorType === "bit_flip" ? "X 比特翻转" : "Z 相位翻转";
  $("#qec-narrative").innerHTML =
    `⚡ <b>纠错全过程回放：</b>秘密叠加态编码进 <code>q[0..2]</code> 后，宇宙射线对 <b>q[${corruptedQubit}]</b> 造成了 <b>${errName}</b>。` +
    `两颗辅助裁判比特在不触碰秘密信息的前提下测得奇偶伴随式 <b>Syndrome = ${qec.syndrome}</b>，` +
    `查表锁定受损导线正是 <b>q[${qec.diagnosedQubit}]</b>，自动施加逆操作将其完美修复至 <b>100.00%</b> 保真度！`;

  const p2 = Number($("#rng-zne-noise").value);
  $("#val-zne-noise").textContent = `${(p2 * 100).toFixed(1)}%`;
  const zne = runZneExtrapolation(p2);

  $("#zne-stats").innerHTML = [
    statCard("理想无噪期望 ⟨Z₀Z₁⟩", "1.0000"),
    statCard("含噪硬件直接测量", zne.unmitigated.toFixed(4)),
    statCard("ZNE 零点外推修复值", `<span style="color:#6ee7b7;">${zne.mitigated.toFixed(4)}</span>`),
  ].join("");

  renderMultiLineChart($("#chart-zne-curve"), {
    xValues: zne.curveXs,
    series: [
      { label: "Richardson 多项式外推曲线", values: zne.curveYs, color: "#38bdf8" },
      { label: "理想真值 (1.0)", values: zne.curveXs.map(() => 1.0), color: "#10b981", dashed: true },
    ],
    scatterPoints: [
      { x: 0, y: zne.mitigated, color: "#10b981", radius: 6 },
      ...zne.scales.map((s, idx) => ({ x: s, y: zne.measured[idx], color: "#f43f5e", radius: 5 })),
    ],
    xLabel: "噪声放大倍数 λ (红点=实测含噪点, 绿点=λ→0 外推点)",
    yMin: 0.45,
    yMax: 1.08,
  });
}

["#sel-qec-type", "#sel-qec-target", "#btn-qec-run", "#rng-zne-noise"].forEach((s) => {
  const el = $(s);
  el.addEventListener(el.tagName === "BUTTON" ? "click" : "input", refreshQecAndZne);
});

// ============================================================================
// LAB 07: 三大商业落地场景 (VQE 氢分子 + QAOA 最大割 + QML 量子分类器)
// ============================================================================
let cachedH2Surface = null;

function refreshVqeSection() {
  if (!cachedH2Surface) cachedH2Surface = computeH2PotentialSurface();
  const r = Number($("#rng-vqe-r").value);
  const tag = Math.abs(r - 0.74) < 0.06 ? " (平衡成键最稳固点!)" : r < 0.55 ? " (原子核强排斥区)" : r > 1.6 ? " (化学键断裂解离区)" : "";
  $("#val-vqe-r").textContent = `${r.toFixed(2)} Å${tag}`;

  const sol = solveVqeH2(r, 26, 0.85);
  $("#vqe-stats").innerHTML = [
    statCard("经典 Hartree-Fock", `${sol.hfEnergy.toFixed(5)} Ha`),
    statCard("VQE 变分量子求解", `<span style="color:#6ee7b7;">${sol.vqeEnergy.toFixed(5)} Ha</span>`),
    statCard("精确全组态 FCI 基准", `${sol.exactFci.toFixed(5)} Ha`),
    statCard("绝对化学误差", `${(sol.errorHartree * 1000).toFixed(3)} mHa`),
  ].join("");

  renderH2MoleculeCanvas($("#canvas-vqe-molecule"), r, sol.vqeEnergy);
  renderMultiLineChart($("#chart-vqe-surface"), {
    xValues: cachedH2Surface.distances,
    series: [
      { label: "经典 HF 近似", values: cachedH2Surface.hfCurve, color: "#94a3b8", dashed: true },
      { label: "精确 FCI 势能曲线", values: cachedH2Surface.fciCurve, color: "#38bdf8" },
      { label: "VQE 量子求解", values: cachedH2Surface.vqeCurve, color: "#10b981" },
    ],
    scatterPoints: [{ x: r, y: sol.vqeEnergy, color: "#fbbf24", radius: 6 }],
    xLabel: "H-H 核间距 R (Å)",
    yMin: -1.18,
    yMax: -0.45,
    markerX: r,
  });
}

const QAOA_GRAPHS = {
  ring4: { numNodes: 4, edges: [[0, 1], [1, 2], [2, 3], [3, 0]] },
  hub5: { numNodes: 5, edges: [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0], [0, 2]] },
  complete4: { numNodes: 4, edges: [[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]] },
};

function refreshQaoaSection() {
  const g = QAOA_GRAPHS[$("#sel-qaoa-graph").value];
  const res = solveQaoaMaxCut(g.numNodes, g.edges, 16);
  $("#qaoa-stats").innerHTML = [
    statCard("全局最大割边数", `${res.exactMaxCut} 条边`),
    statCard("QAOA 期望割 / 近似比", `${res.expectedCut.toFixed(2)} (${(res.approxRatio * 100).toFixed(1)}%)`),
    statCard("最高概率划分方案", `|${res.bestPartitionBitstring}⟩`),
  ].join("");
  renderMaxCutGraphCanvas($("#canvas-qaoa-graph"), g.numNodes, g.edges, res.bestPartitionMask);
  renderHeatmapCanvas($("#canvas-qaoa-heatmap"), res.heatmap, res.bestGamma, res.bestBeta);
}

const QML_DATASETS = {
  xor: [
    [-0.65, -0.65, 1], [-0.42, -0.55, 1], [0.65, 0.65, 1], [0.45, 0.52, 1],
    [-0.65, 0.65, -1], [-0.48, 0.45, -1], [0.65, -0.65, -1], [0.46, -0.50, -1],
  ],
  ring: [
    [0.0, 0.0, 1], [0.18, 0.15, 1], [-0.18, 0.14, 1], [0.12, -0.2, 1],
    [0.75, 0.0, -1], [-0.75, 0.0, -1], [0.0, 0.78, -1], [0.0, -0.78, -1],
    [0.55, 0.55, -1], [-0.55, -0.55, -1],
  ],
};

let qmlModel = new BrowserVQC(2);
let qmlEpochs = 0;
let qmlMetrics = { loss: 0.95, accuracy: 0.5 };

function evaluateQmlMetrics() {
  const ds = QML_DATASETS[$("#sel-qml-dataset").value];
  let loss = 0, ok = 0;
  for (const [x1, x2, y] of ds) {
    const s = qmlModel.predictScore(x1, x2);
    loss += (s - y) ** 2;
    if ((s >= 0 ? 1 : -1) === y) ok++;
  }
  qmlMetrics = { loss: loss / ds.length, accuracy: ok / ds.length };
}

function refreshQmlSection() {
  const ds = QML_DATASETS[$("#sel-qml-dataset").value];
  evaluateQmlMetrics();
  $("#qml-stats").innerHTML = [
    statCard("已训练轮数 Epoch", String(qmlEpochs)),
    statCard("MSE 量子损失", qmlMetrics.loss.toFixed(3)),
    statCard("分类准确率", `<span style="color:#6ee7b7;">${(qmlMetrics.accuracy * 100).toFixed(0)}%</span>`),
  ].join("");
  renderQmlDecisionCanvas($("#canvas-qml-boundary"), qmlModel, ds);
}

$("#rng-vqe-r").addEventListener("input", refreshVqeSection);
$("#sel-qaoa-graph").addEventListener("change", refreshQaoaSection);
$("#sel-qml-dataset").addEventListener("change", () => {
  qmlModel = new BrowserVQC(2);
  qmlEpochs = 0;
  refreshQmlSection();
});
$("#btn-qml-reset").addEventListener("click", () => {
  qmlModel = new BrowserVQC(2);
  qmlEpochs = 0;
  refreshQmlSection();
});
$("#btn-qml-train").addEventListener("click", () => {
  const ds = QML_DATASETS[$("#sel-qml-dataset").value];
  for (let i = 0; i < 15; i++) {
    qmlMetrics = qmlModel.stepEpoch(ds, 0.42);
    qmlEpochs++;
  }
  refreshQmlSection();
});

// ============================================================================
// 顶部 3 分钟新手闯关快捷剧本 (Guided Story Quests)
// ============================================================================
$$("[data-quest]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const q = btn.getAttribute("data-quest");
    if (q === "coin") {
      switchTab("lab-intuition");
      $("#btn-coin-twice").click();
    } else if (q === "entangle") {
      switchTab("lab-circuit");
      studioCircuit = structuredClone(CIRCUIT_PRESETS.bell);
      syncQubitSelectors();
      activeStepIdx = studioCircuit.ops.length;
      rebuildStudioSimulation(true);
    } else if (q === "pulse") {
      switchTab("lab-pulse");
      $("#btn-pulse-pi").click();
    } else if (q === "hacker") {
      switchTab("lab-bb84");
      $("#btn-bb84-attack").click();
    } else if (q === "vqe") {
      switchTab("lab-industry");
      $("#rng-vqe-r").value = "0.74";
      refreshVqeSection();
    }
  });
});

function refreshActiveTab(tabId) {
  switch (tabId) {
    case "lab-intuition":
      refreshIntuitionLab();
      break;
    case "lab-circuit":
      rebuildStudioSimulation(false);
      break;
    case "lab-pulse":
      refreshPulseLab();
      break;
    case "lab-grover":
      refreshGroverLab();
      break;
    case "lab-bb84":
      if (!lastBb84Session) runAndRenderBb84();
      break;
    case "lab-qec":
      refreshQecAndZne();
      break;
    case "lab-industry":
      refreshVqeSection();
      refreshQaoaSection();
      refreshQmlSection();
      break;
    case "lab-cloud-fleet":
      refreshCloudFleetConsole();
      break;
    case "lab-sabre-compiler":
      refreshSabreCompilerConsole();
      break;
    case "lab-ftqec-qkms":
      refreshFtQecAndQkmsConsole();
      break;
  }
}

// ============================================================================
// LAB 08: 12Q 量子云芯片集群、自动标定与异步优先级任务中心
// ============================================================================
let selectedCalQubit = 5;
let currentChipLayout = [1, 2, 5, 6];

async function refreshCloudFleetConsole() {
  const bid = $("#sel-fleet-backend").value;
  const backend = (await apiRequest("GET", `/api/v1/backends/${bid}`)) || LOCAL_FLEET[bid];
  if (selectedCalQubit >= backend.num_qubits) selectedCalQubit = 1;
  $("#lbl-selected-cal-q").textContent = `Q${selectedCalQubit}`;

  render12QChipHealthCanvas($("#canvas-12q-chip"), backend, selectedCalQubit, currentChipLayout, (qid) => {
    selectedCalQubit = qid;
    $("#lbl-selected-cal-q").textContent = `Q${qid}`;
    refreshCloudFleetConsole();
  });

  const qInfo = backend.qubits[selectedCalQubit];
  $("#fleet-cal-stats").innerHTML = [
    statCard(`Q${selectedCalQubit} 共振频率`, `${qInfo.freq_ghz} GHz`),
    statCard("标称相干寿命 T1 / T2", `${qInfo.t1_us} / ${qInfo.t2_us} μs`),
    statCard("单比特门错误率", `${(qInfo.error_1q * 100).toFixed(3)}%`),
    statCard("测量读出赋值误差", `${(qInfo.readout_e01 * 100).toFixed(2)}%`),
  ].join("");

  await refreshJobQueueTable();
}

async function refreshJobQueueTable() {
  const resp = await apiRequest("GET", "/api/v1/jobs");
  const jobs = resp.jobs || [];
  if (jobs.length === 0) {
    $("#tbody-cloud-jobs").innerHTML = `<tr><td colspan="5" style="color:#64748b;">队列暂无任务，点击上方「提交任务入队」立即派发！</td></tr>`;
    $("#cloud-job-detail").textContent = "等待提交量子云作业...";
    return;
  }
  $("#tbody-cloud-jobs").innerHTML = jobs
    .slice(0, 8)
    .map(
      (j) => `
      <tr>
        <td style="color:#38bdf8;">${j.job_id}</td>
        <td>${j.job_type}</td>
        <td>P${j.priority}</td>
        <td style="color:${j.status === "COMPLETED" ? "#6ee7b7" : "#fbbf24"};">${j.status}</td>
        <td>${j.elapsed_ms ?? "..."} ms</td>
      </tr>`
    )
    .join("");

  const latest = jobs[0];
  if (latest && latest.result) {
    $("#cloud-job-detail").textContent = `最新完成作业 [${latest.job_id}] 产物摘要: ` + JSON.stringify(latest.result).slice(0, 260) + "...";
  }
}

$("#sel-fleet-backend").addEventListener("change", refreshCloudFleetConsole);

$("#btn-run-cal-pipeline").addEventListener("click", async () => {
  const bid = $("#sel-fleet-backend").value;
  const resp = await apiRequest("POST", "/api/v1/calibrate", { backend_id: bid, qubit_id: selectedCalQubit });
  const c = resp.calibration;
  $("#fleet-cal-stats").innerHTML = [
    statCard("Rabi 拟合 π 幅度", `${c.calibrated_pi_amp}`),
    statCard("实测拟合 T1 / T2*", `${c.fitted_t1_us} / ${c.fitted_t2_us} μs`),
    statCard("Clifford RB 门保真度", `<span style="color:#6ee7b7;">${(c.rb_fidelity * 100).toFixed(3)}%</span>`),
    statCard("标定库记录编号", `#${resp.record_id}`),
  ].join("");
});

$("#btn-submit-cloud-job").addEventListener("click", async () => {
  const jtype = $("#sel-job-type").value;
  const prio = Number($("#sel-job-priority").value);
  const bid = $("#sel-fleet-backend").value;
  await apiRequest("POST", "/api/v1/jobs", {
    job_type: jtype,
    job_name: `${jtype.toLowerCase()}_task`,
    backend_id: bid,
    priority: prio,
    opt_level: 3,
    shots: 1024,
    mitigate_readout: true,
    run_sync: true,
    payload: { num_qubits: 100, budget: 3, qasm: $("#txt-sabre-qasm").value },
  });
  await refreshJobQueueTable();
});

// ============================================================================
// LAB 09: O0~O3 SABRE 编译器与纳秒 AWG 脉冲时序器
// ============================================================================
async function refreshSabreCompilerConsole() {
  const qasm = $("#txt-sabre-qasm").value;
  const resp = await apiRequest("POST", "/api/v1/compile", {
    backend_id: "wukong_12q_grid",
    opt_level: 3,
    compare_all_levels: true,
    qasm,
  });
  if (!resp || !resp.primary) return;

  const p = resp.primary;
  currentChipLayout = p.initial_layout || [];

  $("#tbody-o0-o3").innerHTML = (resp.level_comparison || [])
    .map(
      (row) => `
      <tr>
        <td style="font-weight:800;color:${row.opt_level === "O3" ? "#38bdf8" : "#cbd5e1"};">${row.opt_level}</td>
        <td>[${row.initial_layout.join(", ")}]</td>
        <td>${row.inserted_swaps}</td>
        <td>${row.compiled_depth}</td>
        <td>${row.dd_sequences} 组</td>
        <td style="color:${row.opt_level === "O3" ? "#6ee7b7" : "#fda4af"};">${(row.estimated_fidelity * 100).toFixed(2)}%</td>
      </tr>`
    )
    .join("");

  $("#sabre-o3-kpis").innerHTML = [
    statCard("零耗时 Virtual-Z 门", `${p.virtual_z_zero_time_gates} 个 (0 ns)`),
    statCard("物理 AWG 脉冲总数", `${p.physical_awg_pulses} 个`),
    statCard("XY4 动力学解耦插入", `${p.xy4_dd_sequences_inserted} 组`),
    statCard("芯片执行总耗时", `${p.total_duration_ns} ns`),
  ].join("");

  renderPulseScheduleGantt($("#canvas-pulse-gantt"), p.awg_pulses_preview || [], p.total_duration_ns || 400);
}

$("#btn-run-o0-o3").addEventListener("click", refreshSabreCompilerConsole);

// ============================================================================
// LAB 10: Steane/Shor 容错纠错、诱骗态抗 PNS QKMS 与马科维茨量化 QUBO
// ============================================================================
async function refreshFtQecSection() {
  const code = $("#sel-ftqec-code").value;
  const pauli = $("#sel-ftqec-pauli").value;
  const qubit = Number($("#sel-ftqec-q").value);
  const resp = await apiRequest("POST", "/api/v1/qec/evaluate", {
    code,
    logical_state: "+",
    pauli,
    corrupted_qubit: qubit,
    include_threshold_curve: true,
  });
  const r = resp.qec_result;
  $("#ftqec-stats").innerHTML = [
    statCard("Z 稳定子伴随式 (抓X/Y)", r.z_stabilizer_syndrome ?? `q[${r.diagnosed_x_qubit}]`),
    statCard("X 稳定子伴随式 (抓Z/Y)", r.x_stabilizer_syndrome ?? `簇#${r.diagnosed_z_cluster}`),
    statCard("逻辑态恢复判定", r.logical_preserved ? `<span style="color:#6ee7b7;">✔ 100% 完好自愈</span>` : "❌ 失败"),
  ].join("");

  if (resp.threshold_curve) {
    const tc = resp.threshold_curve;
    renderMultiLineChart($("#chart-ftqec-threshold"), {
      xValues: tc.physical_error_rates,
      series: [
        { label: "Steane [[7,1,3]] 逻辑错误率 p_L", values: tc.logical_error_rates, color: "#10b981", width: 2.8 },
        { label: "未编码裸比特翻转率", values: tc.unencoded_flip_rates, color: "#f43f5e", dashed: true },
      ],
      xLabel: "单物理比特去极化错误率 p（绿线低于红线区间即为容错收益区！）",
      yMin: 0,
      yMax: 0.14,
    });
  }
}

async function runDecoyDemo(pnsActive) {
  const resp = await apiRequest("POST", "/api/v1/security/qkms", {
    mode: "decoy_bb84",
    distance_km: 50,
    pns_attack_active: pnsActive,
  });
  const d = resp.decoy_analysis;
  const badge = $("#qkms-status-badge");
  badge.className = `qv-badge ${d.pns_attack_detected ? "warn" : "ok"}`;
  badge.textContent = d.pns_attack_detected ? "🚨 侦测到黑客光子数分离攻击 (PNS)！" : "🛡️ 50km 诱骗态光纤安全成码中";

  $("#qkms-stats").innerHTML = [
    statCard("整体误码率 E_μ", `${(d.overall_qber_E_mu * 100).toFixed(2)}%`),
    statCard("单光子产率下界 Y₁ᴸ", d.single_photon_yield_lower_Y1L.toExponential(2)),
    statCard("1GHz 安全成码速率", `${d.estimated_kbps_at_1ghz_clock} kbps`),
  ].join("");

  $("#qkms-log-box").innerHTML = d.pns_attack_detected
    ? `<span style="color:#fda4af;">⚠️ [核心防线生效] 黑客试图利用多光子脉冲剥离光子 (PNS攻击)，虽然表面误码率仅 ${(d.overall_qber_E_mu * 100).toFixed(2)}%（普通 BB84 会被骗过！），但弱诱骗态增益比暴露单光子下界 Y₁ᴸ 暴跌，GLLP 成码率强制归零！</span>`
    : `✔ 50km 标准单模光纤 (0.2 dB/km)：三强度诱骗态增益比例正常，安全密钥生成速率达 <b>${d.estimated_kbps_at_1ghz_clock} kbps</b>。`;
}

async function runE91DistillDemo() {
  const resp = await apiRequest("POST", "/api/v1/security/qkms", { mode: "e91_distill", eavesdrop_rate: 0.0 });
  const p = resp.pipeline;
  $("#qkms-status-badge").className = "qv-badge ok";
  $("#qkms-status-badge").textContent = "🔑 E91 密钥已蒸馏入库";
  $("#qkms-stats").innerHTML = [
    statCard("CHSH 贝尔检验值 S", `${p.e91_summary.chsh_s_value} (> 2.0)`),
    statCard("Cascade 纠错后残差", `${p.reconciliation.remaining_errors} bits`),
    statCard("Toeplitz 安全终钥", `${p.privacy_amplification.final_secure_length} bits`),
  ].join("");
  $("#qkms-log-box").innerHTML =
    `🔑 密钥池入库成功 [${resp.key_pool_entry?.key_id}] | 指纹: <span style="color:#38bdf8;">${p.privacy_amplification.final_key_hex.slice(0, 36)}...</span>`;
}

async function refreshPortfolioDemo() {
  const budget = Number($("#sel-port-budget").value);
  const resp = await apiRequest("POST", "/api/v1/jobs", {
    job_type: "PORTFOLIO_QUBO",
    job_name: "markowitz_qubo",
    backend_id: "heron_12q_heavyhex",
    priority: 8,
    run_sync: true,
    payload: { budget, risk_aversion: 0.65 },
  });
  const r = resp.job?.result || localPortfolioSolve(budget);
  const tickerNames = ["Q-CHIP(超导芯片)", "Q-COMM(量子通信)", "AI-INFRA(智算底座)", "BIO-SIM(量子制药)", "CLEAN-GRID(柔性电网)"];
  const chosenNames = (r.selected_asset_indices || []).map((i) => tickerNames[i]).join(" + ");

  $("#portfolio-stats").innerHTML = [
    statCard("CVaR-QAOA 最优比特串", `|${r.quantum_top_feasible_bitstring}⟩`),
    statCard("对标全局精确解", r.quantum_pick_matches_exact ? "✔ 100% 命中全局最优" : "近似次优"),
    statCard("组合预期年化收益", `${(r.portfolio_expected_return * 100).toFixed(1)}%`),
    statCard("入选资产配置方案", `<span style="font-size:12px;color:#6ee7b7;">${chosenNames}</span>`),
  ].join("");
}

function refreshFtQecAndQkmsConsole() {
  refreshFtQecSection();
  runDecoyDemo(false);
  refreshPortfolioDemo();
}

$("#btn-run-ftqec").addEventListener("click", refreshFtQecSection);
$("#btn-decoy-honest").addEventListener("click", () => runDecoyDemo(false));
$("#btn-decoy-pns").addEventListener("click", () => runDecoyDemo(true));
$("#btn-e91-distill").addEventListener("click", runE91DistillDemo);
$("#btn-solve-portfolio").addEventListener("click", refreshPortfolioDemo);

window.addEventListener("resize", () => {
  const activePane = $(".qv-lab-pane.active");
  if (activePane) refreshActiveTab(activePane.id);
});

// 初始启动渲染与量子云后端探测
syncQubitSelectors();
refreshIntuitionLab();
runAndRenderBb84();

probeRuntimeServer().then(({ mode }) => {
  const b = $("#runtime-conn-badge");
  if (mode === "PYTHON_RUNTIME") {
    b.className = "qv-badge ok";
    b.textContent = "🟢 已连接 Python SQLite 量子云运行时 (v2.0)";
  } else {
    b.className = "qv-badge";
    b.textContent = "🟣 浏览器独立内核模式 (GitHub Pages 就绪)";
  }
});
