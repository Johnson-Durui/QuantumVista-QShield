/**
 * QuantumVista Enterprise UI Renderers
 * 1. 12-Qubit 物理芯片标定热力健康度拓扑图（支持点击选比特标定 & 叠加噪声感知布局高亮）
 * 2. 纳秒级硬件 AWG 驱动/耦合脉冲与 XY4 动力学解耦甘特时序图
 */

function prepCanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth || 520;
  const h = canvas.clientHeight || 250;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return { ctx, w, h };
}

export function render12QChipHealthCanvas(canvas, backend, selectedQubit = 5, highlightedLayout = [], onSelectQubit = null) {
  const { ctx, w, h } = prepCanvas(canvas);
  const padX = 36, padY = 30;
  const coords = backend.qubits.map((q) => ({
    x: padX + q.x_pos * (w - 2 * padX),
    y: padY + q.y_pos * (h - 2 * padY),
    q,
  }));

  // 耦合边按双比特门保真度着色
  for (const c of backend.couplers) {
    const p1 = coords[c.u], p2 = coords[c.v];
    const isGood = c.cx_fidelity >= 0.985;
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y);
    ctx.lineTo(p2.x, p2.y);
    ctx.strokeStyle = isGood ? "rgba(16, 185, 129, 0.65)" : "rgba(244, 63, 94, 0.8)";
    ctx.lineWidth = backend.couplers.length > 25 ? 1.2 : 4.0;
    ctx.stroke();
  }

  // 物理比特节点
  coords.forEach(({ x, y, q }) => {
    const isHotDefect = q.t2_us < 65 || q.readout_e01 > 0.025;
    const inLayoutIdx = highlightedLayout.indexOf(q.qubit_id);
    const isSelected = q.qubit_id === selectedQubit;

    if (inLayoutIdx >= 0) {
      ctx.beginPath();
      ctx.arc(x, y, 24, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(56, 189, 248, 0.22)";
      ctx.fill();
    }

    ctx.beginPath();
    ctx.arc(x, y, 17, 0, Math.PI * 2);
    ctx.fillStyle = isHotDefect ? "#4c0519" : "#0f172a";
    ctx.fill();
    ctx.lineWidth = isSelected ? 3.2 : 2.2;
    ctx.strokeStyle = isSelected ? "#fbbf24" : isHotDefect ? "#f43f5e" : "#10b981";
    ctx.stroke();

    ctx.fillStyle = "#f8fafc";
    ctx.font = "700 11.5px Consolas, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(`Q${q.qubit_id}`, x, y - 2);

    ctx.fillStyle = isHotDefect ? "#fda4af" : "#94a3b8";
    ctx.font = "9px Consolas, monospace";
    ctx.fillText(`${Math.round(q.t2_us > 999 ? 999 : q.t2_us)}μs`, x, y + 9);

    if (inLayoutIdx >= 0) {
      ctx.fillStyle = "#38bdf8";
      ctx.font = "700 10px Segoe UI, sans-serif";
      ctx.fillText(`←q[${inLayoutIdx}]`, x + 26, y - 12);
    }
  });

  ctx.fillStyle = "#94a3b8";
  ctx.font = "11px Segoe UI, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText("绿圈=高保真健康比特 · 红圈=边缘热缺陷比特 · 黄框=当前选中标定比特（点击芯片节点可切换）", 12, h - 8);

  if (onSelectQubit && !canvas._chipClickBound) {
    canvas._chipClickBound = true;
    canvas.addEventListener("click", (ev) => {
      const rect = canvas.getBoundingClientRect();
      const mx = ev.clientX - rect.left;
      const my = ev.clientY - rect.top;
      const curBackend = canvas._currentBackend;
      if (!curBackend) return;
      for (const q of curBackend.qubits) {
        const px = padX + q.x_pos * (rect.width - 2 * padX);
        const py = padY + q.y_pos * (rect.height - 2 * padY);
        if (Math.hypot(mx - px, my - py) <= 20) {
          canvas._onSelectCb(q.qubit_id);
          break;
        }
      }
    });
  }
  canvas._currentBackend = backend;
  canvas._onSelectCb = onSelectQubit;
}

export function renderPulseScheduleGantt(canvas, pulses, totalDurationNs) {
  const { ctx, w, h } = prepCanvas(canvas);
  const channels = [...new Set(pulses.map((p) => p.channel))];
  if (channels.length === 0) {
    ctx.fillStyle = "#94a3b8";
    ctx.fillText("暂无物理脉冲（仅含零耗时 Virtual-Z 门或空电路）", 20, h / 2);
    return;
  }

  const padL = 70, padR = 20, padT = 26, padB = 28;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const rowH = plotH / channels.length;
  const maxT = Math.max(100, totalDurationNs);

  const COLORS = {
    DRAG_SX: "#38bdf8",
    DRAG_X: "#f43f5e",
    CR_ECHO_CX: "#10b981",
    DD_XY4: "#fbbf24",
  };

  channels.forEach((ch, idx) => {
    const cy = padT + idx * rowH + rowH / 2;
    ctx.strokeStyle = "rgba(148, 163, 184, 0.22)";
    ctx.beginPath();
    ctx.moveTo(padL, cy);
    ctx.lineTo(w - padR, cy);
    ctx.stroke();

    ctx.fillStyle = ch.startsWith("u_") ? "#6ee7b7" : "#7dd3fc";
    ctx.font = "700 11px Consolas, monospace";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillText(ch, padL - 8, cy);
  });

  for (const p of pulses) {
    const rIdx = channels.indexOf(p.channel);
    const cy = padT + rIdx * rowH + rowH / 2;
    const x0 = padL + (p.start_ns / maxT) * plotW;
    const bw = Math.max(4, (p.duration_ns / maxT) * plotW);
    const bh = Math.min(20, rowH * 0.68);
    ctx.fillStyle = COLORS[p.pulse_type] || "#a855f7";
    ctx.beginPath();
    ctx.roundRect(x0, cy - bh / 2, bw, bh, 4);
    ctx.fill();
  }

  ctx.font = "600 11px Segoe UI, sans-serif";
  ctx.textAlign = "left";
  let lx = padL;
  for (const [k, col] of [["DRAG_SX(单比特)", "#38bdf8"], ["CR_ECHO_CX(双比特纠缠)", "#10b981"], ["DD_XY4(动力学解耦护盾)", "#fbbf24"]]) {
    ctx.fillStyle = col;
    ctx.fillRect(lx, 8, 11, 8);
    ctx.fillStyle = "#cbd5e1";
    ctx.fillText(k, lx + 15, 13);
    lx += ctx.measureText(k).width + 28;
  }

  ctx.fillStyle = "#94a3b8";
  ctx.textAlign = "center";
  ctx.fillText(`纳秒级测控脉冲时序总长: ${maxT.toFixed(0)} ns（所有 Rz 门均已通过 FPGA Virtual-Z 零耗时消除）`, padL + plotW / 2, h - 8);
}
