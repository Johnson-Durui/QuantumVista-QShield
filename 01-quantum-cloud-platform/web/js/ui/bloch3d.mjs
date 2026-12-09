/**
 * QuantumVista — Interactive 3D Bloch Sphere Renderer (支持鼠标拖拽旋转与脉冲演化尾迹)
 */

export class BlochSphere3D {
  constructor(canvas, options = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.yaw = options.yaw ?? -0.65;
    this.pitch = options.pitch ?? 0.38;
    this.vector = { x: 0, y: 0, z: 1, purity: 1 };
    this.trail = [];
    this.title = options.title || "Qubit q[0]";
    this._dragging = false;
    this._lastX = 0;
    this._lastY = 0;

    this._bindEvents();
    this.render();
  }

  _bindEvents() {
    const start = (x, y) => {
      this._dragging = true;
      this._lastX = x;
      this._lastY = y;
    };
    const move = (x, y) => {
      if (!this._dragging) return;
      const dx = x - this._lastX;
      const dy = y - this._lastY;
      this._lastX = x;
      this._lastY = y;
      this.yaw += dx * 0.012;
      this.pitch = Math.max(-1.35, Math.min(1.35, this.pitch + dy * 0.012));
      this.render();
    };
    const end = () => { this._dragging = false; };

    this.canvas.addEventListener("mousedown", (e) => start(e.clientX, e.clientY));
    window.addEventListener("mousemove", (e) => move(e.clientX, e.clientY));
    window.addEventListener("mouseup", end);

    this.canvas.addEventListener("touchstart", (e) => {
      if (e.touches.length === 1) start(e.touches[0].clientX, e.touches[0].clientY);
    }, { passive: true });
    this.canvas.addEventListener("touchmove", (e) => {
      if (e.touches.length === 1) move(e.touches[0].clientX, e.touches[0].clientY);
    }, { passive: true });
    this.canvas.addEventListener("touchend", end);
  }

  setState(vec, trail = []) {
    this.vector = {
      x: vec.x ?? 0,
      y: vec.y ?? 0,
      z: vec.z ?? 1,
      purity: vec.purity ?? 1,
    };
    this.trail = trail;
    this.render();
  }

  _project(bx, by, bz, cx, cy, radius) {
    // 物理坐标: +Z 向上(北极 |0>), +X 向右前, +Y 向右后
    // 转换为屏幕 3D 观察坐标
    const cosY = Math.cos(this.yaw), sinY = Math.sin(this.yaw);
    const cosP = Math.cos(this.pitch), sinP = Math.sin(this.pitch);

    const x1 = bx * sinY + by * cosY;
    const z1 = bx * cosY - by * sinY;
    const y1 = bz;

    const y2 = y1 * cosP - z1 * sinP;
    const depth = y1 * sinP + z1 * cosP;

    return {
      sx: cx + x1 * radius,
      sy: cy - y2 * radius,
      depth,
    };
  }

  render() {
    const dpr = window.devicePixelRatio || 1;
    const cssW = this.canvas.clientWidth || 300;
    const cssH = this.canvas.clientHeight || 300;
    if (this.canvas.width !== Math.round(cssW * dpr) || this.canvas.height !== Math.round(cssH * dpr)) {
      this.canvas.width = Math.round(cssW * dpr);
      this.canvas.height = Math.round(cssH * dpr);
    }

    const ctx = this.ctx;
    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, cssW, cssH);

    const cx = cssW * 0.5;
    const cy = cssH * 0.51;
    const radius = Math.min(cssW, cssH) * 0.35;

    // 1. 球体深空光晕底色
    const grad = ctx.createRadialGradient(cx - radius * 0.28, cy - radius * 0.3, radius * 0.08, cx, cy, radius);
    grad.addColorStop(0, "rgba(56, 189, 248, 0.16)");
    grad.addColorStop(0.65, "rgba(15, 23, 42, 0.55)");
    grad.addColorStop(1, "rgba(56, 189, 248, 0.06)");
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.lineWidth = 1.3;
    ctx.strokeStyle = "rgba(148, 163, 184, 0.32)";
    ctx.stroke();

    // 2. 绘制赤道环与两条正交经线
    const drawGreatCircle = (pointFn, color, dash = []) => {
      ctx.save();
      ctx.setLineDash(dash);
      ctx.beginPath();
      const segs = 64;
      for (let i = 0; i <= segs; i++) {
        const ang = (i / segs) * Math.PI * 2;
        const [px, py, pz] = pointFn(ang);
        const pr = this._project(px, py, pz, cx, cy, radius);
        if (i === 0) ctx.moveTo(pr.sx, pr.sy);
        else ctx.lineTo(pr.sx, pr.sy);
      }
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.1;
      ctx.stroke();
      ctx.restore();
    };

    drawGreatCircle((a) => [Math.cos(a), Math.sin(a), 0], "rgba(56, 189, 248, 0.38)");
    drawGreatCircle((a) => [Math.cos(a), 0, Math.sin(a)], "rgba(148, 163, 184, 0.2)", [3, 3]);
    drawGreatCircle((a) => [0, Math.cos(a), Math.sin(a)], "rgba(148, 163, 184, 0.2)", [3, 3]);

    // 3. 坐标轴与量子基态标签
    const axes = [
      { p1: [0, 0, -1], p2: [0, 0, 1], labelPos: "|0⟩ 北极", labelNeg: "|1⟩ 南极", color: "#94a3b8" },
      { p1: [-1, 0, 0], p2: [1, 0, 0], labelPos: "|+⟩ (+X)", labelNeg: "|-⟩", color: "#38bdf8" },
      { p1: [0, -1, 0], p2: [0, 1, 0], labelPos: "|+i⟩ (+Y)", labelNeg: "|-i⟩", color: "#a855f7" },
    ];

    ctx.font = "600 11px 'Segoe UI', system-ui, sans-serif";
    for (const ax of axes) {
      const a = this._project(...ax.p1, cx, cy, radius);
      const b = this._project(...ax.p2, cx, cy, radius);
      ctx.beginPath();
      ctx.moveTo(a.sx, a.sy);
      ctx.lineTo(b.sx, b.sy);
      ctx.strokeStyle = "rgba(148, 163, 184, 0.28)";
      ctx.lineWidth = 1;
      ctx.stroke();

      const lp = this._project(ax.p2[0] * 1.18, ax.p2[1] * 1.18, ax.p2[2] * 1.16, cx, cy, radius);
      const ln = this._project(ax.p1[0] * 1.18, ax.p1[1] * 1.18, ax.p1[2] * 1.16, cx, cy, radius);
      ctx.fillStyle = ax.color;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(ax.labelPos, lp.sx, lp.sy);
      ctx.fillStyle = "rgba(148, 163, 184, 0.68)";
      ctx.fillText(ax.labelNeg, ln.sx, ln.sy);
    }

    // 4. 脉冲演化历史轨迹 (若存在)
    if (this.trail && this.trail.length > 1) {
      ctx.beginPath();
      this.trail.forEach((pt, idx) => {
        const pr = this._project(pt.x, pt.y, pt.z, cx, cy, radius);
        if (idx === 0) ctx.moveTo(pr.sx, pr.sy);
        else ctx.lineTo(pr.sx, pr.sy);
      });
      ctx.strokeStyle = "rgba(251, 191, 36, 0.85)";
      ctx.lineWidth = 2;
      ctx.stroke();
    }

    // 5. 当前布洛赫状态矢量与赤道投影辅助线
    const { x, y, z, purity } = this.vector;
    const len = Math.hypot(x, y, z);
    const origin = this._project(0, 0, 0, cx, cy, radius);
    const tip = this._project(x, y, z, cx, cy, radius);
    const eqProj = this._project(x, y, 0, cx, cy, radius);

    if (len > 0.04) {
      // 投影辅助虚线
      ctx.save();
      ctx.setLineDash([3, 3]);
      ctx.strokeStyle = "rgba(56, 189, 248, 0.45)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(origin.sx, origin.sy);
      ctx.lineTo(eqProj.sx, eqProj.sy);
      ctx.lineTo(tip.sx, tip.sy);
      ctx.stroke();
      ctx.restore();

      // 主矢量发光箭杆
      ctx.save();
      ctx.shadowColor = "#22d3ee";
      ctx.shadowBlur = 12;
      ctx.beginPath();
      ctx.moveTo(origin.sx, origin.sy);
      ctx.lineTo(tip.sx, tip.sy);
      ctx.strokeStyle = "#22d3ee";
      ctx.lineWidth = 3.2;
      ctx.stroke();

      // 矢量端点光球
      ctx.beginPath();
      ctx.arc(tip.sx, tip.sy, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = "#38bdf8";
      ctx.fill();
      ctx.lineWidth = 1.8;
      ctx.strokeStyle = "#ffffff";
      ctx.stroke();
      ctx.restore();
    } else {
      // 最大纠缠态或完全退相干混态：球心发光核
      ctx.save();
      ctx.shadowColor = "#f43f5e";
      ctx.shadowBlur = 14;
      ctx.beginPath();
      ctx.arc(origin.sx, origin.sy, 7, 0, Math.PI * 2);
      ctx.fillStyle = "#f43f5e";
      ctx.fill();
      ctx.restore();
    }

    // 顶部标题与底部纯度读数
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "700 12px 'Segoe UI', system-ui, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(this.title, 10, 18);

    ctx.font = "11px 'Consolas', monospace";
    ctx.fillStyle = len < 0.15 ? "#fda4af" : "#7dd3fc";
    ctx.textAlign = "right";
    ctx.fillText(`|r|=${len.toFixed(2)}  纯度=${purity.toFixed(2)}`, cssW - 10, 18);

    ctx.fillStyle = "rgba(148, 163, 184, 0.72)";
    ctx.textAlign = "center";
    ctx.fillText(`(${x.toFixed(2)}, ${y.toFixed(2)}, ${z.toFixed(2)}) · 拖拽球体可 360° 旋转`, cssW / 2, cssH - 10);

    ctx.restore();
  }
}
