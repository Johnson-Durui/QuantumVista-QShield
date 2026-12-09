/**
 * QuantumVista — Scientific Canvas & SVG Visualizers (量子线路图、振幅罗盘、脉冲示波器、分子势能与决策边界)
 */

import { GATE_META } from "../core/simulator.mjs";

function setupHiDPICanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth || 500;
  const h = canvas.clientHeight || 240;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return { ctx, w, h };
}

export function phaseToHsl(phaseRad) {
  const deg = (((phaseRad * 180) / Math.PI) % 360 + 360) % 360;
  return `hsl(${deg.toFixed(0)}, 86%, 60%)`;
}

// ============================================================================
// 1. 交互式 SVG 量子线路渲染器 (支持点击删门、时间步聚光灯高亮)
// ============================================================================
export function renderCircuitSVG(container, numQubits, ops, activeStep = ops.length, onRemoveOp = null) {
  const colWidth = 62;
  const rowHeight = 50;
  const leftPad = 76;
  const rightPad = 46;
  const topPad = 32;
  const totalCols = Math.max(6, ops.length + 1);
  const width = leftPad + totalCols * colWidth + rightPad;
  const height = topPad + numQubits * rowHeight + 24;

  const parts = [
    `<svg viewBox="0 0 ${width} ${height}" width="100%" height="${height}" class="qv-circuit-svg" xmlns="http://www.w3.org/2000/svg">`,
  ];

  // 高亮当前时间显微镜所在的列
  if (activeStep > 0 && activeStep <= ops.length) {
    const gx = leftPad + (activeStep - 1) * colWidth + 6;
    parts.push(
      `<rect x="${gx}" y="8" width="${colWidth - 12}" height="${height - 16}" rx="8" fill="rgba(56,189,248,0.13)" stroke="rgba(56,189,248,0.5)" stroke-dasharray="4 3"/>`
    );
  }

  // 绘制量子导线与左端初始态 |0⟩
  for (let q = 0; q < numQubits; q++) {
    const y = topPad + q * rowHeight + rowHeight / 2;
    parts.push(
      `<text x="14" y="${y + 4}" fill="#94a3b8" font-size="13" font-family="Consolas, monospace" font-weight="700">q[${q}] |0⟩</text>`,
      `<line x1="${leftPad}" y1="${y}" x2="${width - rightPad + 12}" y2="${y}" stroke="rgba(148,163,184,0.38)" stroke-width="2"/>`
    );
  }

  // 逐列绘制量子门
  ops.forEach((op, idx) => {
    const cx = leftPad + idx * colWidth + colWidth / 2;
    const gKey = op.name.toLowerCase();
    const meta = GATE_META[gKey] || { label: op.name.toUpperCase(), color: "#38bdf8" };
    const opacity = idx < activeStep ? "1" : "0.34";
    const ctrls = op.controls || [];
    const allQs = [...ctrls, ...op.targets];
    const minQ = Math.min(...allQs);
    const maxQ = Math.max(...allQs);

    parts.push(`<g class="qv-gate-node" data-op-index="${idx}" opacity="${opacity}" style="cursor:pointer">`);
    parts.push(`<title>第 ${idx + 1} 步: ${meta.title || op.name}（点击可移除该门）</title>`);

    if (allQs.length > 1) {
      const y1 = topPad + minQ * rowHeight + rowHeight / 2;
      const y2 = topPad + maxQ * rowHeight + rowHeight / 2;
      parts.push(`<line x1="${cx}" y1="${y1}" x2="${cx}" y2="${y2}" stroke="${meta.color}" stroke-width="2.6"/>`);
    }

    for (const c of ctrls) {
      const cy = topPad + c * rowHeight + rowHeight / 2;
      parts.push(`<circle cx="${cx}" cy="${cy}" r="6" fill="${meta.color}" stroke="#0f172a" stroke-width="1.5"/>`);
    }

    if (gKey === "swap") {
      for (const t of op.targets) {
        const ty = topPad + t * rowHeight + rowHeight / 2;
        parts.push(
          `<line x1="${cx - 7}" y1="${ty - 7}" x2="${cx + 7}" y2="${ty + 7}" stroke="${meta.color}" stroke-width="2.6"/>`,
          `<line x1="${cx - 7}" y1="${ty + 7}" x2="${cx + 7}" y2="${ty - 7}" stroke="${meta.color}" stroke-width="2.6"/>`
        );
      }
    } else if (gKey === "cx" || gKey === "ccx") {
      const ty = topPad + op.targets[0] * rowHeight + rowHeight / 2;
      parts.push(
        `<circle cx="${cx}" cy="${ty}" r="13" fill="#0f172a" stroke="${meta.color}" stroke-width="2.5"/>`,
        `<line x1="${cx - 8}" y1="${ty}" x2="${cx + 8}" y2="${ty}" stroke="${meta.color}" stroke-width="2.2"/>`,
        `<line x1="${cx}" y1="${ty - 8}" x2="${cx}" y2="${ty + 8}" stroke="${meta.color}" stroke-width="2.2"/>`
      );
    } else {
      const ty = topPad + op.targets[0] * rowHeight + rowHeight / 2;
      const paramText = op.params && op.params.length > 0 ? `${(op.params[0] / Math.PI).toFixed(2)}π` : "";
      parts.push(
        `<rect x="${cx - 19}" y="${ty - 17}" width="38" height="34" rx="7" fill="rgba(15,23,42,0.92)" stroke="${meta.color}" stroke-width="2"/>`,
        `<text x="${cx}" y="${paramText ? ty - 2 : ty + 4}" text-anchor="middle" fill="#f8fafc" font-size="12" font-weight="700" font-family="Segoe UI, sans-serif">${meta.label}</text>`
      );
      if (paramText) {
        parts.push(
          `<text x="${cx}" y="${ty + 11}" text-anchor="middle" fill="${meta.color}" font-size="9.5" font-family="Consolas, monospace">${paramText}</text>`
        );
      }
    }
    parts.push(`</g>`);
  });

  parts.push(`</svg>`);
  container.innerHTML = parts.join("");

  if (onRemoveOp) {
    container.querySelectorAll(".qv-gate-node").forEach((el) => {
      el.addEventListener("click", () => {
        const idx = Number(el.getAttribute("data-op-index"));
        onRemoveOp(idx);
      });
    });
  }
}

// ============================================================================
// 2. 概率柱状图 + 量子相位罗盘针 (Amplitude & Phase Compass Histogram)
// ============================================================================
export function renderBasisProbPhaseChart(canvas, basisList) {
  const { ctx, w, h } = setupHiDPICanvas(canvas);
  const padL = 38, padR = 14, padT = 26, padB = 46;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  ctx.strokeStyle = "rgba(148,163,184,0.18)";
  ctx.lineWidth = 1;
  for (const frac of [0, 0.25, 0.5, 0.75, 1.0]) {
    const y = padT + plotH * (1 - frac);
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(w - padR, y);
    ctx.stroke();
    ctx.fillStyle = "#64748b";
    ctx.font = "10px Consolas, monospace";
    ctx.textAlign = "right";
    ctx.fillText(`${Math.round(frac * 100)}%`, padL - 6, y + 3);
  }

  const n = basisList.length;
  const slotW = plotW / n;
  const barW = Math.min(36, Math.max(8, slotW * 0.62));

  basisList.forEach((item, i) => {
    const cx = padL + slotW * (i + 0.5);
    const barH = Math.max(1, item.prob * plotH);
    const yTop = padT + plotH - barH;
    const color = item.prob > 1e-4 ? phaseToHsl(item.phase) : "rgba(100,116,139,0.3)";

    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.roundRect(cx - barW / 2, yTop, barW, barH, [5, 5, 0, 0]);
    ctx.fill();

    // 若概率显著，在柱顶绘制数值与微型相位罗盘
    if (item.prob > 0.015) {
      ctx.fillStyle = "#e2e8f0";
      ctx.font = "600 10px Consolas, monospace";
      ctx.textAlign = "center";
      ctx.fillText(`${(item.prob * 100).toFixed(0)}%`, cx, yTop - 6);
    }

    // 底部相位小罗盘 + 基态标签
    if (n <= 16) {
      const compY = h - 28;
      ctx.beginPath();
      ctx.arc(cx, compY, 7, 0, Math.PI * 2);
      ctx.strokeStyle = item.prob > 1e-4 ? color : "rgba(100,116,139,0.28)";
      ctx.lineWidth = 1.3;
      ctx.stroke();
      if (item.prob > 1e-4) {
        ctx.beginPath();
        ctx.moveTo(cx, compY);
        ctx.lineTo(cx + 6.5 * Math.cos(item.phase), compY - 6.5 * Math.sin(item.phase));
        ctx.strokeStyle = "#f8fafc";
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
      ctx.fillStyle = "#94a3b8";
      ctx.font = n <= 8 ? "11px Consolas, monospace" : "9.5px Consolas, monospace";
      ctx.textAlign = "center";
      ctx.fillText(`|${item.bitstring}⟩`, cx, h - 7);
    }
  });
}

// ============================================================================
// 3. 量子芯片物理耦合拓扑图渲染 (Chip Topology Graph)
// ============================================================================
export function renderTopologyCanvas(canvas, topology) {
  const { ctx, w, h } = setupHiDPICanvas(canvas);
  const pad = 28;
  const pts = topology.coords.map(([nx, ny]) => ({
    x: pad + nx * (w - 2 * pad),
    y: pad + ny * (h - 2 * pad),
  }));

  // 耦合谐振腔连线
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 3;
  for (const [u, v] of topology.edges) {
    ctx.beginPath();
    ctx.moveTo(pts[u].x, pts[u].y);
    ctx.lineTo(pts[v].x, pts[v].y);
    ctx.stroke();
  }

  // 物理量子比特节点
  pts.forEach((p, idx) => {
    ctx.beginPath();
    ctx.arc(p.x, p.y, 16, 0, Math.PI * 2);
    ctx.fillStyle = "#0f172a";
    ctx.fill();
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = "#22d3ee";
    ctx.stroke();

    ctx.fillStyle = "#f8fafc";
    ctx.font = "700 12px Consolas, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(`Q${idx}`, p.x, p.y);
  });
}

// ============================================================================
// 4. 通用多曲线科学示波器图表 (Pulse Envelope / Rabi / Ramsey / VQE / ZNE)
// ============================================================================
export function renderMultiLineChart(canvas, {
  xValues,
  series,
  xLabel = "",
  yLabel = "",
  yMin = null,
  yMax = null,
  markerX = null,
  scatterPoints = [],
}) {
  const { ctx, w, h } = setupHiDPICanvas(canvas);
  const padL = 52, padR = 18, padT = 22, padB = 34;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const allY = [];
  for (const s of series) allY.push(...s.values);
  for (const sp of scatterPoints) allY.push(sp.y);
  const minX = Math.min(...xValues);
  const maxX = Math.max(...xValues);
  const loY = yMin !== null ? yMin : Math.min(...allY) - 0.05;
  const hiY = yMax !== null ? yMax : Math.max(...allY) + 0.05;
  const spanY = Math.max(1e-6, hiY - loY);
  const spanX = Math.max(1e-6, maxX - minX);

  const toX = (xv) => padL + ((xv - minX) / spanX) * plotW;
  const toY = (yv) => padT + (1 - (yv - loY) / spanY) * plotH;

  // 网格
  ctx.strokeStyle = "rgba(148,163,184,0.16)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const yv = loY + (spanY * i) / 4;
    const py = toY(yv);
    ctx.beginPath();
    ctx.moveTo(padL, py);
    ctx.lineTo(w - padR, py);
    ctx.stroke();
    ctx.fillStyle = "#64748b";
    ctx.font = "10px Consolas, monospace";
    ctx.textAlign = "right";
    ctx.fillText(yv.toFixed(2), padL - 6, py + 3);
  }

  if (markerX !== null && markerX >= minX && markerX <= maxX) {
    const mx = toX(markerX);
    ctx.save();
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = "#fbbf24";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(mx, padT);
    ctx.lineTo(mx, padT + plotH);
    ctx.stroke();
    ctx.restore();
  }

  // 曲线
  series.forEach((s) => {
    ctx.save();
    if (s.dashed) ctx.setLineDash([5, 4]);
    ctx.beginPath();
    s.values.forEach((yv, idx) => {
      const px = toX(xValues[idx]);
      const py = toY(yv);
      if (idx === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    });
    ctx.strokeStyle = s.color;
    ctx.lineWidth = s.width || 2.3;
    ctx.stroke();
    ctx.restore();
  });

  // 散点标记
  scatterPoints.forEach((sp) => {
    const px = toX(sp.x), py = toY(sp.y);
    ctx.beginPath();
    ctx.arc(px, py, sp.radius || 5, 0, Math.PI * 2);
    ctx.fillStyle = sp.color || "#fbbf24";
    ctx.fill();
    ctx.strokeStyle = "#0f172a";
    ctx.lineWidth = 1.5;
    ctx.stroke();
  });

  // 图例与坐标轴说明
  let lx = padL + 6;
  ctx.font = "600 11px 'Segoe UI', sans-serif";
  ctx.textAlign = "left";
  series.forEach((s) => {
    ctx.fillStyle = s.color;
    ctx.fillRect(lx, 7, 12, 3);
    ctx.fillStyle = "#cbd5e1";
    ctx.fillText(s.label, lx + 16, 12);
    lx += ctx.measureText(s.label).width + 32;
  });

  ctx.fillStyle = "#94a3b8";
  ctx.font = "11px 'Segoe UI', sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(xLabel, padL + plotW / 2, h - 7);
  if (yLabel) {
    ctx.save();
    ctx.translate(13, padT + plotH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillText(yLabel, 0, 0);
    ctx.restore();
  }
}

// ============================================================================
// 5. 超导单发色散读出 I/Q 混频星座图 (IQ Plane Readout Cloud)
// ============================================================================
export function renderIqCloudCanvas(canvas, cloud) {
  const { ctx, w, h } = setupHiDPICanvas(canvas);
  const cx = w / 2, cy = h / 2;
  const scale = Math.min(w, h) * 0.24;

  ctx.strokeStyle = "rgba(148,163,184,0.24)";
  ctx.beginPath();
  ctx.moveTo(16, cy); ctx.lineTo(w - 16, cy);
  ctx.moveTo(cx, 16); ctx.lineTo(cx, h - 16);
  ctx.stroke();

  // 判决分界线
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = "rgba(251,191,36,0.55)";
  ctx.beginPath();
  ctx.moveTo(cx - scale * 0.6, cy + scale * 1.4);
  ctx.lineTo(cx + scale * 0.6, cy - scale * 1.4);
  ctx.stroke();
  ctx.restore();

  const drawPts = (pts, color) => {
    ctx.fillStyle = color;
    for (const p of pts) {
      ctx.beginPath();
      ctx.arc(cx + p.i * scale, cy - p.q * scale, 2.8, 0, Math.PI * 2);
      ctx.fill();
    }
  };
  drawPts(cloud.cluster0, "rgba(56, 189, 248, 0.72)");
  drawPts(cloud.cluster1, "rgba(244, 63, 94, 0.78)");

  ctx.font = "600 11px 'Segoe UI', sans-serif";
  ctx.fillStyle = "#38bdf8";
  ctx.fillText(`|0⟩ 读出簇 (${cloud.cluster0.length})`, 14, 18);
  ctx.fillStyle = "#fb7185";
  ctx.fillText(`|1⟩ 读出簇 (${cloud.cluster1.length})`, 14, 34);
  ctx.fillStyle = "#94a3b8";
  ctx.textAlign = "right";
  ctx.fillText("I/Q 混频解调平面", w - 12, h - 10);
}

// ============================================================================
// 6. H2 氢分子双原子电子云化学键可视化
// ============================================================================
export function renderH2MoleculeCanvas(canvas, bondAngstrom, energyHa) {
  const { ctx, w, h } = setupHiDPICanvas(canvas);
  const cy = h * 0.52;
  const cx = w * 0.5;
  const sepPx = Math.min(w * 0.68, Math.max(36, ((bondAngstrom - 0.2) / 2.3) * (w * 0.65)));
  const x1 = cx - sepPx / 2;
  const x2 = cx + sepPx / 2;

  // 电子云成键交叠辉光
  const overlapStrength = Math.exp(-Math.abs(bondAngstrom - 0.74) * 1.3);
  for (const ax of [x1, x2]) {
    const g = ctx.createRadialGradient(ax, cy, 4, ax, cy, 56);
    g.addColorStop(0, `rgba(56, 189, 248, ${0.42 + 0.25 * overlapStrength})`);
    g.addColorStop(1, "rgba(56, 189, 248, 0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(ax, cy, 56, 0, Math.PI * 2);
    ctx.fill();
  }

  if (bondAngstrom < 1.65) {
    const midG = ctx.createRadialGradient(cx, cy, 4, cx, cy, sepPx * 0.55);
    midG.addColorStop(0, `rgba(16, 185, 129, ${0.42 * overlapStrength})`);
    midG.addColorStop(1, "rgba(16, 185, 129, 0)");
    ctx.fillStyle = midG;
    ctx.beginPath();
    ctx.ellipse(cx, cy, sepPx * 0.55, 34, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // 核间距标尺
  ctx.strokeStyle = "rgba(226,232,240,0.5)";
  ctx.setLineDash([3, 3]);
  ctx.beginPath();
  ctx.moveTo(x1, cy + 36);
  ctx.lineTo(x2, cy + 36);
  ctx.stroke();
  ctx.setLineDash([]);

  // 两颗氢原子质子核
  for (const [ax, label] of [[x1, "H₁"], [x2, "H₂"]]) {
    ctx.beginPath();
    ctx.arc(ax, cy, 13, 0, Math.PI * 2);
    ctx.fillStyle = "#f8fafc";
    ctx.fill();
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = "#38bdf8";
    ctx.stroke();
    ctx.fillStyle = "#0f172a";
    ctx.font = "700 11px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, ax, cy);
  }

  ctx.fillStyle = "#fbbf24";
  ctx.font = "600 12px Consolas, monospace";
  ctx.fillText(`核间距 R = ${bondAngstrom.toFixed(2)} Å`, cx, cy + 50);
  ctx.fillStyle = "#cbd5e1";
  ctx.fillText(`当前基态能量 E = ${energyHa.toFixed(5)} Ha`, cx, 20);
}

// ============================================================================
// 7. QAOA 最大割网络图 + 能量景观热力图 & 8. QML 量子分类决策边界
// ============================================================================
export function renderMaxCutGraphCanvas(canvas, numNodes, edges, partitionMask) {
  const { ctx, w, h } = setupHiDPICanvas(canvas);
  const cx = w / 2, cy = h / 2;
  const r = Math.min(w, h) * 0.34;
  const nodes = Array.from({ length: numNodes }, (_, i) => {
    const ang = -Math.PI / 2 + (2 * Math.PI * i) / numNodes;
    return { x: cx + r * Math.cos(ang), y: cy + r * Math.sin(ang), side: (partitionMask >> i) & 1 };
  });

  edges.forEach(([u, v]) => {
    const isCut = nodes[u].side !== nodes[v].side;
    ctx.beginPath();
    ctx.moveTo(nodes[u].x, nodes[u].y);
    ctx.lineTo(nodes[v].x, nodes[v].y);
    ctx.strokeStyle = isCut ? "#10b981" : "rgba(148,163,184,0.35)";
    ctx.lineWidth = isCut ? 3.2 : 1.8;
    ctx.stroke();
  });

  nodes.forEach((n, idx) => {
    ctx.beginPath();
    ctx.arc(n.x, n.y, 17, 0, Math.PI * 2);
    ctx.fillStyle = n.side === 1 ? "#f43f5e" : "#0284c7";
    ctx.fill();
    ctx.lineWidth = 2.2;
    ctx.strokeStyle = "#f8fafc";
    ctx.stroke();
    ctx.fillStyle = "#ffffff";
    ctx.font = "700 12px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(`节点${idx}`, n.x, n.y);
  });

  ctx.fillStyle = "#10b981";
  ctx.font = "600 11px Segoe UI, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText("绿色高亮边 = 被成功切开的跨阵营边 (Cut Edge)", 12, h - 10);
}

export function renderHeatmapCanvas(canvas, heatmap, bestGamma, bestBeta) {
  const { ctx, w, h } = setupHiDPICanvas(canvas);
  const padL = 42, padR = 14, padT = 22, padB = 30;
  const pw = w - padL - padR, ph = h - padT - padB;
  const rows = heatmap.length, cols = heatmap[0].length;
  let minV = Infinity, maxV = -Infinity;
  heatmap.forEach((r) => r.forEach((v) => { if (v < minV) minV = v; if (v > maxV) maxV = v; }));
  const span = Math.max(1e-6, maxV - minV);

  const cw = pw / rows, ch = ph / cols;
  for (let gi = 0; gi < rows; gi++) {
    for (let bi = 0; bi < cols; bi++) {
      const norm = (heatmap[gi][bi] - minV) / span;
      const hue = 225 - norm * 175; // 蓝 -> 青 -> 绿 -> 黄
      ctx.fillStyle = `hsl(${hue}, 82%, ${26 + norm * 36}%)`;
      ctx.fillRect(padL + gi * cw, padT + (cols - 1 - bi) * ch, cw + 0.8, ch + 0.8);
    }
  }

  // 标注最优 (gamma*, beta*) 星标
  const bx = padL + (bestGamma / Math.PI) * pw;
  const by = padT + (1 - bestBeta / (0.5 * Math.PI)) * ph;
  ctx.beginPath();
  ctx.arc(bx, by, 6, 0, Math.PI * 2);
  ctx.fillStyle = "#ffffff";
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = "#0f172a";
  ctx.stroke();

  ctx.fillStyle = "#cbd5e1";
  ctx.font = "600 11px Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("QAOA 能量景观热力图 (横轴 γ ∈ [0, π], 纵轴 β ∈ [0, π/2])", padL + pw / 2, 14);
  ctx.fillStyle = "#94a3b8";
  ctx.fillText("白色圆点 = 量子优化器锁定的最高期望割集参数点", padL + pw / 2, h - 8);
}

export function renderQmlDecisionCanvas(canvas, vqc, dataset) {
  const { ctx, w, h } = setupHiDPICanvas(canvas);
  const pad = 24;
  const pw = w - 2 * pad, ph = h - 2 * pad;
  const grid = 26;
  const cw = pw / grid, ch = ph / grid;

  for (let gx = 0; gx < grid; gx++) {
    const x1 = -1 + ((gx + 0.5) / grid) * 2;
    for (let gy = 0; gy < grid; gy++) {
      const x2 = 1 - ((gy + 0.5) / grid) * 2;
      const score = vqc.predictScore(x1, x2);
      const mag = Math.min(1, Math.abs(score));
      ctx.fillStyle = score >= 0
        ? `rgba(16, 185, 129, ${0.14 + 0.42 * mag})`
        : `rgba(244, 63, 94, ${0.14 + 0.42 * mag})`;
      ctx.fillRect(pad + gx * cw, pad + gy * ch, cw + 0.8, ch + 0.8);
    }
  }

  // 绘制样本点
  for (const [x1, x2, y] of dataset) {
    const sx = pad + ((x1 + 1) / 2) * pw;
    const sy = pad + ((1 - x2) / 2) * ph;
    ctx.beginPath();
    ctx.arc(sx, sy, 6.5, 0, Math.PI * 2);
    ctx.fillStyle = y === 1 ? "#10b981" : "#f43f5e";
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#ffffff";
    ctx.stroke();
  }

  ctx.strokeStyle = "rgba(255,255,255,0.22)";
  ctx.strokeRect(pad, pad, pw, ph);
}
