"""
QuantumVista - Microwave Pulse Control & Lindblad Master Equation Solver (量子测控与微波脉冲仿真)
=================================================================================================

量子测控系统（上位机 + AWG 任意波形发生器 + IQ 混频器 + 数字化仪）是连接宏观电子学与微观量子芯片的桥梁。
在超导量子计算或核磁/NV色心体系中，逻辑门（如 X 门、H 门）在物理底层是一段纳秒级的微波脉冲！

物理模型（旋转波近似 RWA 下的 Lindblad 主方程）:
  H_rot(t) / hbar = (Delta / 2) * sigma_z + (Omega_I(t) / 2) * sigma_x + (Omega_Q(t) / 2) * sigma_y
  d(rho)/dt = -i [H_rot(t), rho] + gamma_1 D[sigma_-](rho) + (gamma_phi / 2) D[sigma_z](rho)

其中:
- Delta = omega_qubit - omega_drive 为微波失谐量 (Detuning, rad/ns)
- Omega_I(t), Omega_Q(t) 为同相 (In-phase) 与正交 (Quadrature) 微波包络驱动强度
- Square / Gaussian / DRAG (Derivative Removal by Adiabatic Gate，抑制向高能级 |2> 泄漏的核心工业技术)
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class PulseSpec:
    """单通道微波控制脉冲参数定义."""

    shape: str = "gaussian"        # 'square' | 'gaussian' | 'drag'
    amplitude: float = math.pi / 20.0  # 峰值拉比角频率 Omega_0 (rad/ns)，例如 20ns 方波 pi 脉冲对应 pi/20
    duration_ns: float = 40.0      # 脉冲总宽度 (ns)
    detuning: float = 0.0          # 频率失谐量 Delta (rad/ns)
    phase: float = 0.0             # 微波初相位 phi (rad): 0 对应 X 轴旋转，pi/2 对应 Y 轴旋转
    drag_beta: float = 0.5         # DRAG 正交导数补偿系数


def pulse_envelope(spec: PulseSpec, t_ns: float) -> Tuple[float, float]:
    """计算 t 时刻的 (Omega_I, Omega_Q) 微波包络幅值."""
    if t_ns < 0.0 or t_ns > spec.duration_ns or spec.duration_ns <= 0.0:
        return (0.0, 0.0)

    shape = spec.shape.lower()
    if shape == "square":
        env_i = spec.amplitude
        env_q = 0.0
    elif shape in ("gaussian", "drag"):
        mu = 0.5 * spec.duration_ns
        sigma = spec.duration_ns / 5.0
        g0 = math.exp(-0.5 * (mu / sigma) ** 2)
        g = math.exp(-0.5 * ((t_ns - mu) / sigma) ** 2)
        # 减去边缘截断基线使起止点平滑归零
        env_i = spec.amplitude * max(0.0, (g - g0) / (1.0 - g0))
        if shape == "drag":
            # DRAG 在正交 Q 通道叠加高斯导数波形，消除非谐振子 |1>->|2> 跃迁频谱分量
            dg_dt = -((t_ns - mu) / (sigma * sigma)) * g / (1.0 - g0)
            env_q = spec.drag_beta * spec.amplitude * sigma * dg_dt
        else:
            env_q = 0.0
    else:
        raise ValueError(f"Unsupported pulse shape: {spec.shape}")

    cos_p = math.cos(spec.phase)
    sin_p = math.sin(spec.phase)
    omega_i = env_i * cos_p - env_q * sin_p
    omega_q = env_i * sin_p + env_q * cos_p
    return (omega_i, omega_q)


def _bloch_rhs(
    bx: float,
    by: float,
    bz: float,
    omega_i: float,
    omega_q: float,
    detuning: float,
    t1_ns: Optional[float],
    t2_ns: Optional[float],
) -> Tuple[float, float, float]:
    """
    光学布洛赫方程 (Optical Bloch Equations) —— 单比特 Lindblad 主方程在布洛赫矢量空间的精确等价形式:
      dr/dt = Omega_vec x r - [bx / T2, by / T2, (bz - 1) / T1]
    其中北极 |0> 对应 bz = +1，南极 |1> 对应 bz = -1，Omega_vec = (Omega_I, Omega_Q, Delta) ？（注：验证符号！）
    符号推导验证:
      H = (Delta/2) Z + (Omega_I/2) X + (Omega_Q/2) Y = (1/2) vec(W) . vec(sigma)
      由海森堡方程 d<vec(sigma)>/dt = vec(W) x <vec(sigma)>:
      若 Omega_I > 0, Omega_Q = 0, Delta = 0 (即 Rx(Omega_I * t)):
      W = (Omega_I, 0, 0), r(0) = (0, 0, 1) (|0> 态)
      W x r = (0, -Omega_I, 0) => by 变为负值！
      检查 Rx(theta)|0> = cos(theta/2)|0> - i sin(theta/2)|1>:
      rho_01 = i sin(theta/2) cos(theta/2) => y = -2 Im(rho_01) = -sin(theta) < 0！完全一致！
    """
    gamma1 = (1.0 / t1_ns) if (t1_ns and t1_ns > 0.0) else 0.0
    if t2_ns and t2_ns > 0.0:
        gamma2 = 1.0 / t2_ns
    else:
        gamma2 = 0.5 * gamma1

    # W x r = (Wy*rz - Wz*ry, Wz*rx - Wx*rz, Wx*ry - Wy*rx)
    wx, wy, wz = omega_i, omega_q, detuning
    dx = (wy * bz - wz * by) - gamma2 * bx
    dy = (wz * bx - wx * bz) - gamma2 * by
    dz = (wx * by - wy * bx) - gamma1 * (bz - 1.0)
    return (dx, dy, dz)


@dataclass
class PulseTrajectory:
    """脉冲动力学时间演化轨迹数据（供 3D 布洛赫球与示波器绘制）."""

    times_ns: List[float]
    omega_i: List[float]
    omega_q: List[float]
    bloch_x: List[float]
    bloch_y: List[float]
    bloch_z: List[float]
    p1: List[float]


def simulate_pulse(
    spec: PulseSpec,
    t1_ns: Optional[float] = 2000.0,
    t2_ns: Optional[float] = 1500.0,
    steps: int = 160,
    initial_bloch: Tuple[float, float, float] = (0.0, 0.0, 1.0),
) -> PulseTrajectory:
    """使用四阶龙格-库塔法 (RK4) 求解含退相干的微波脉冲布洛赫主方程."""
    dt = spec.duration_ns / max(1, steps)
    bx, by, bz = initial_bloch

    times: List[float] = []
    wi_list: List[float] = []
    wq_list: List[float] = []
    xs: List[float] = []
    ys: List[float] = []
    zs: List[float] = []
    p1s: List[float] = []

    for step in range(steps + 1):
        t = step * dt
        wi, wq = pulse_envelope(spec, t)
        times.append(t)
        wi_list.append(wi)
        wq_list.append(wq)
        xs.append(bx)
        ys.append(by)
        zs.append(bz)
        p1s.append(max(0.0, min(1.0, 0.5 * (1.0 - bz))))

        if step < steps:
            wi1, wq1 = wi, wq
            wi2, wq2 = pulse_envelope(spec, t + 0.5 * dt)
            wi4, wq4 = pulse_envelope(spec, t + dt)

            k1x, k1y, k1z = _bloch_rhs(bx, by, bz, wi1, wq1, spec.detuning, t1_ns, t2_ns)
            k2x, k2y, k2z = _bloch_rhs(
                bx + 0.5 * dt * k1x,
                by + 0.5 * dt * k1y,
                bz + 0.5 * dt * k1z,
                wi2,
                wq2,
                spec.detuning,
                t1_ns,
                t2_ns,
            )
            k3x, k3y, k3z = _bloch_rhs(
                bx + 0.5 * dt * k2x,
                by + 0.5 * dt * k2y,
                bz + 0.5 * dt * k2z,
                wi2,
                wq2,
                spec.detuning,
                t1_ns,
                t2_ns,
            )
            k4x, k4y, k4z = _bloch_rhs(
                bx + dt * k3x,
                by + dt * k3y,
                bz + dt * k3z,
                wi4,
                wq4,
                spec.detuning,
                t1_ns,
                t2_ns,
            )
            bx += (dt / 6.0) * (k1x + 2.0 * k2x + 2.0 * k3x + k4x)
            by += (dt / 6.0) * (k1y + 2.0 * k2y + 2.0 * k3y + k4y)
            bz += (dt / 6.0) * (k1z + 2.0 * k2z + 2.0 * k3z + k4z)

    return PulseTrajectory(times, wi_list, wq_list, xs, ys, zs, p1s)


def rabi_sweep(
    amplitude: float = 0.12,
    max_duration_ns: float = 120.0,
    detuning: float = 0.0,
    t1_ns: Optional[float] = 3000.0,
    t2_ns: Optional[float] = 2000.0,
    points: int = 50,
) -> Dict[str, List[float]]:
    """
    拉比振荡扫描实验 (Time-Rabi Experiment):
    固定驱动振幅，扫描微波脉冲宽度 tau，观测激发态布居 P(|1>) 的阻尼正弦振荡，用以标定硬件 X(pi) 门与 X(pi/2) 门时长！
    """
    durations: List[float] = []
    excited_probs: List[float] = []
    for i in range(points):
        dur = max_duration_ns * i / max(1, points - 1)
        durations.append(dur)
        if dur == 0.0:
            excited_probs.append(0.0)
            continue
        spec = PulseSpec(shape="square", amplitude=amplitude, duration_ns=dur, detuning=detuning)
        traj = simulate_pulse(spec, t1_ns=t1_ns, t2_ns=t2_ns, steps=60)
        excited_probs.append(traj.p1[-1])
    return {"durations_ns": durations, "p1": excited_probs}


def ramsey_sweep(
    detuning: float = 0.15,
    max_delay_ns: float = 160.0,
    t2_ns: float = 120.0,
    points: int = 60,
) -> Dict[str, List[float]]:
    """
    拉姆齐干涉条纹实验 (Ramsey Interferometry / T2* Measurement):
    脉冲序列: X(pi/2) -> 自由演化等待 tau -> X(pi/2)，用于高精度标定量子比特共振频率偏移与相干寿命 T2*。
    """
    delays: List[float] = []
    p1_vals: List[float] = []
    for i in range(points):
        tau = max_delay_ns * i / max(1, points - 1)
        delays.append(tau)
        # 解析等价演化: X(pi/2)|0> -> (0, -1, 0)，自由进动衰减 exp(-tau/T2) 后再接 X(pi/2)
        decay = math.exp(-tau / t2_ns) if t2_ns > 0 else 1.0
        # 进动后 by = -cos(Delta*tau)*decay，再绕 +X 旋转 pi/2 后 bz = by = -cos(Delta*tau)*decay
        # P(|1>) = (1 - bz)/2 = 0.5 * (1 + exp(-tau/T2) * cos(Delta * tau))
        p1 = 0.5 * (1.0 + decay * math.cos(detuning * tau))
        p1_vals.append(p1)
    return {"delays_ns": delays, "p1": p1_vals}


def simulate_iq_readout_shots(
    prob_one: float,
    shots: int = 200,
    snr: float = 3.2,
    seed: Optional[int] = 42,
) -> Dict[str, object]:
    """
    模拟超导色散读出谐振腔的单发 I/Q 混频解调散点云 (Single-Shot Dispersive Readout IQ Cloud).
    |0> 态与 |1> 态使读出腔产生色散频移 chi，反映为复平面 I-Q 上两个分离的高斯云团。
    """
    rng = random.Random(seed)
    sigma = 1.0 / max(0.3, snr)
    center0 = (-1.0, -0.4)
    center1 = (1.0, 0.4)
    points_0: List[Tuple[float, float]] = []
    points_1: List[Tuple[float, float]] = []

    for _ in range(shots):
        is_one = rng.random() < prob_one
        cx, cy = center1 if is_one else center0
        iq_point = (rng.gauss(cx, sigma), rng.gauss(cy, sigma))
        if is_one:
            points_1.append(iq_point)
        else:
            points_0.append(iq_point)

    return {
        "prob_one": prob_one,
        "snr": snr,
        "cluster_0": points_0,
        "cluster_1": points_1,
    }
