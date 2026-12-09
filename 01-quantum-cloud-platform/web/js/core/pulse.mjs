/**
 * QuantumVista Browser Core — Microwave Pulse Control, Rabi/Ramsey & IQ Readout
 * 旋转波近似 (RWA) 下的含噪光学布洛赫主方程四阶龙格-库塔 (RK4) 实时积分器。
 */

export function pulseEnvelope(spec, tNs) {
  const dur = spec.durationNs ?? 40;
  if (tNs < 0 || tNs > dur || dur <= 0) return [0, 0];
  const amp = spec.amplitude ?? (Math.PI / 40);
  const phase = spec.phase ?? 0;
  const shape = (spec.shape || "gaussian").toLowerCase();

  let envI = 0, envQ = 0;
  if (shape === "square") {
    envI = amp;
  } else {
    const mu = 0.5 * dur;
    const sigma = dur / 5.0;
    const g0 = Math.exp(-0.5 * (mu / sigma) ** 2);
    const g = Math.exp(-0.5 * ((tNs - mu) / sigma) ** 2);
    envI = amp * Math.max(0, (g - g0) / (1 - g0));
    if (shape === "drag") {
      const beta = spec.dragBeta ?? 0.5;
      const dgDt = -((tNs - mu) / (sigma * sigma)) * g / (1 - g0);
      envQ = beta * amp * sigma * dgDt;
    }
  }

  const cp = Math.cos(phase), sp = Math.sin(phase);
  return [envI * cp - envQ * sp, envI * sp + envQ * cp];
}

function blochRhs(bx, by, bz, wi, wq, detuning, gamma1, gamma2) {
  return [
    (wq * bz - detuning * by) - gamma2 * bx,
    (detuning * bx - wi * bz) - gamma2 * by,
    (wi * by - wq * bx) - gamma1 * (bz - 1.0),
  ];
}

export function simulateMicrowavePulse(spec, steps = 150) {
  const dur = Math.max(1, spec.durationNs ?? 40);
  const detuning = spec.detuning ?? 0;
  const gamma1 = spec.t1Ns > 0 ? 1.0 / spec.t1Ns : 0;
  const gamma2 = spec.t2Ns > 0 ? 1.0 / spec.t2Ns : 0.5 * gamma1;
  const dt = dur / steps;

  let bx = 0, by = 0, bz = 1;
  const times = [];
  const omegaI = [];
  const omegaQ = [];
  const path = [];
  const p1 = [];

  for (let s = 0; s <= steps; s++) {
    const t = s * dt;
    const [wi, wq] = pulseEnvelope(spec, t);
    times.push(t);
    omegaI.push(wi);
    omegaQ.push(wq);
    path.push({ x: bx, y: by, z: bz });
    p1.push(Math.max(0, Math.min(1, 0.5 * (1 - bz))));

    if (s < steps) {
      const [wi2, wq2] = pulseEnvelope(spec, t + 0.5 * dt);
      const [wi4, wq4] = pulseEnvelope(spec, t + dt);

      const [k1x, k1y, k1z] = blochRhs(bx, by, bz, wi, wq, detuning, gamma1, gamma2);
      const [k2x, k2y, k2z] = blochRhs(bx + 0.5 * dt * k1x, by + 0.5 * dt * k1y, bz + 0.5 * dt * k1z, wi2, wq2, detuning, gamma1, gamma2);
      const [k3x, k3y, k3z] = blochRhs(bx + 0.5 * dt * k2x, by + 0.5 * dt * k2y, bz + 0.5 * dt * k2z, wi2, wq2, detuning, gamma1, gamma2);
      const [k4x, k4y, k4z] = blochRhs(bx + dt * k3x, by + dt * k3y, bz + dt * k3z, wi4, wq4, detuning, gamma1, gamma2);

      bx += (dt / 6) * (k1x + 2 * k2x + 2 * k3x + k4x);
      by += (dt / 6) * (k1y + 2 * k2y + 2 * k3y + k4y);
      bz += (dt / 6) * (k1z + 2 * k2z + 2 * k3z + k4z);
    }
  }

  return { times, omegaI, omegaQ, path, p1 };
}

export function computeRabiSweep(spec, maxDuration = 120, points = 60) {
  const xs = [];
  const ys = [];
  for (let i = 0; i < points; i++) {
    const d = (maxDuration * i) / (points - 1);
    xs.push(d);
    if (d < 0.2) {
      ys.push(0);
      continue;
    }
    const traj = simulateMicrowavePulse({ ...spec, durationNs: d }, 45);
    ys.push(traj.p1[traj.p1.length - 1]);
  }
  return { xs, ys };
}

export function computeRamseySweep(detuning = 0.14, t2Ns = 120, maxDelay = 160, points = 70) {
  const xs = [];
  const ys = [];
  for (let i = 0; i < points; i++) {
    const tau = (maxDelay * i) / (points - 1);
    xs.push(tau);
    const decay = t2Ns > 0 ? Math.exp(-tau / t2Ns) : 1;
    ys.push(0.5 * (1 + decay * Math.cos(detuning * tau)));
  }
  return { xs, ys };
}

export function sampleIqReadoutCloud(probOne, shots = 180, snr = 3.2) {
  const sigma = 1.0 / Math.max(0.4, snr);
  const randGauss = () => {
    const u1 = Math.max(1e-9, Math.random());
    const u2 = Math.random();
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
  };
  const cluster0 = [];
  const cluster1 = [];
  for (let i = 0; i < shots; i++) {
    const isOne = Math.random() < probOne;
    const cx = isOne ? 1.0 : -1.0;
    const cy = isOne ? 0.42 : -0.42;
    const pt = { i: cx + sigma * randGauss(), q: cy + sigma * randGauss() };
    if (isOne) cluster1.push(pt);
    else cluster0.push(pt);
  }
  return { cluster0, cluster1 };
}
