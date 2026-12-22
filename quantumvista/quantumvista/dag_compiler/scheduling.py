"""
QuantumVista — Nanosecond Hardware Scheduler, XY4 Dynamical Decoupling & Virtual-Z Pulse Lowering
=================================================================================================

真实超导测控编译器的最后两公里（大多数开源教程完全缺失的核心工业环节）：
1. 纳秒级物理时序排程与 XY4 动力学解耦 (Dynamical Decoupling, DD):
   当某颗比特在等待其他慢速双比特纠缠门完成时，处于空闲等待窗口 [t_idle_start, t_idle_end]，
   极易受低频 1/f 磁通噪声导致 T2 退相位！本调度器自动在长空闲窗口对称插入 `X - Y - X - Y` 自旋回波脉冲序列
   （逻辑乘积 X*Y*X*Y = +I 恒等操作，但能使环境低频相位误差正负抵消！）。
2. Virtual-Z 零耗时相位帧追踪与 AWG 微波脉冲下沉 (Pulse Lowering):
   超导芯片上的 `Rz(theta)` 门**不发射任何物理微波脉冲，耗时严格为 0 ns**！
   控制系统仅需在 FPGA 本振寄存器中累加相位偏置 `frame_phase[q] -= theta`，
   并将后续所有 `SX / X` 驱动脉冲的 I/Q 混频相位旋转该角度即可！
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Dict, List, Tuple

from ..hardware.backends import VirtualQPU
from ..statevector import GateOp, QuantumCircuit


@dataclass
class ScheduledInstruction:
    """带精确纳秒起止时间戳的物理门指令."""

    gate: str
    qubits: Tuple[int, ...]
    params: Tuple[float, ...]
    start_ns: float
    end_ns: float
    duration_ns: float
    is_dd_echo: bool = False
    is_virtual_z: bool = False


@dataclass
class AwgPulseInstruction:
    """下沉至测控硬件 AWG 通道的物理微波/耦合脉冲指令."""

    channel: str            # 'd0' (Drive Qubit 0) | 'u_0_1' (Coupler/CR 0->1)
    pulse_type: str         # 'DRAG_SX' | 'DRAG_X' | 'CR_ECHO_CX' | 'DD_XY4'
    target_qubits: Tuple[int, ...]
    start_ns: float
    duration_ns: float
    amplitude: float
    carrier_freq_ghz: float
    iq_phase_rad: float


def schedule_and_lower_to_pulses(
    native_circuit: QuantumCircuit,
    backend: VirtualQPU,
    enable_dynamical_decoupling: bool = True,
    dd_min_idle_ns: float = 160.0,
) -> Dict[str, object]:
    """
    将原生门量子线路排程到纳秒时间轴，可选自动注入 XY4 动力学解耦序列，并下沉为物理 AWG 脉冲表。
    """
    n = native_circuit.num_qubits
    qubit_free_ns = [0.0] * n
    qubit_last_active_ns = [0.0] * n
    qubit_ever_used = [False] * n

    timeline: List[ScheduledInstruction] = []
    dd_sequences_inserted = 0

    def maybe_insert_xy4_dd(q: int, window_start: float, window_end: float) -> None:
        nonlocal dd_sequences_inserted
        idle = window_end - window_start
        d1q = backend.qubits[q].gate_1q_ns
        # XY4 需要 4 个单比特脉冲 + 5 段对称自由演化间隙，至少需要 >= max(dd_min_idle_ns, 5 * d1q)
        if not enable_dynamical_decoupling or not qubit_ever_used[q]:
            return
        if idle < max(dd_min_idle_ns, 5.0 * d1q):
            return

        free_space = idle - 4.0 * d1q
        tau = free_space / 4.0
        # 对称分布时刻: start + tau/2, + tau + d1q, ...
        cursor = window_start + 0.5 * tau
        for dd_gate in ("x", "y", "x", "y"):
            timeline.append(
                ScheduledInstruction(
                    gate=dd_gate,
                    qubits=(q,),
                    params=(),
                    start_ns=round(cursor, 2),
                    end_ns=round(cursor + d1q, 2),
                    duration_ns=d1q,
                    is_dd_echo=True,
                )
            )
            cursor += d1q + tau
        dd_sequences_inserted += 1

    for op in native_circuit.ops:
        tag = (op.label or op.name).lower()
        qs = tuple(list(op.controls) + list(op.targets))

        if tag in ("rz", "p", "u1") and len(qs) == 1:
            q = qs[0]
            t_now = qubit_free_ns[q]
            timeline.append(
                ScheduledInstruction(
                    gate="rz",
                    qubits=(q,),
                    params=op.params,
                    start_ns=round(t_now, 2),
                    end_ns=round(t_now, 2),
                    duration_ns=0.0,
                    is_virtual_z=True,
                )
            )
            continue

        if len(qs) == 1:
            q = qs[0]
            dur = backend.qubits[q].gate_1q_ns
            t0 = qubit_free_ns[q]
            t1 = t0 + dur
            timeline.append(
                ScheduledInstruction(
                    gate=tag,
                    qubits=(q,),
                    params=op.params,
                    start_ns=round(t0, 2),
                    end_ns=round(t1, 2),
                    duration_ns=dur,
                )
            )
            qubit_free_ns[q] = t1
            qubit_last_active_ns[q] = t1
            qubit_ever_used[q] = True
        else:
            q_ctrl, q_targ = qs[0], qs[1]
            t_sync = max(qubit_free_ns[q_ctrl], qubit_free_ns[q_targ])
            # 检查等待对齐期间是否存在超长空闲窗口，自动填入 XY4 自旋回波保护！
            for q in (q_ctrl, q_targ):
                if t_sync > qubit_free_ns[q]:
                    maybe_insert_xy4_dd(q, qubit_free_ns[q], t_sync)
            dur = backend.gate_duration_ns(True, q_ctrl, q_targ)
            t_end = t_sync + dur
            timeline.append(
                ScheduledInstruction(
                    gate=tag,
                    qubits=(q_ctrl, q_targ),
                    params=op.params,
                    start_ns=round(t_sync, 2),
                    end_ns=round(t_end, 2),
                    duration_ns=dur,
                )
            )
            qubit_free_ns[q_ctrl] = t_end
            qubit_free_ns[q_targ] = t_end
            qubit_last_active_ns[q_ctrl] = t_end
            qubit_last_active_ns[q_targ] = t_end
            qubit_ever_used[q_ctrl] = True
            qubit_ever_used[q_targ] = True

    total_duration_ns = max(qubit_free_ns, default=0.0)
    # 对尾端提前结束但仍需等待全局统一读出触发的活跃比特同样检查 DD 保护
    for q in range(n):
        if qubit_ever_used[q] and total_duration_ns > qubit_free_ns[q]:
            maybe_insert_xy4_dd(q, qubit_free_ns[q], total_duration_ns)

    timeline.sort(key=lambda item: (item.start_ns, 0 if item.is_virtual_z else 1))

    # ---- Virtual-Z 帧追踪并生成底层 AWG 脉冲指令序列 ----
    frame_phase = [0.0] * n
    pulses: List[AwgPulseInstruction] = []
    virtual_z_count = 0

    for inst in timeline:
        if inst.is_virtual_z:
            q = inst.qubits[0]
            frame_phase[q] -= inst.params[0]
            virtual_z_count += 1
            continue

        if len(inst.qubits) == 1:
            q = inst.qubits[0]
            qcal = backend.qubits[q]
            g = inst.gate
            amp = qcal.pi_pulse_amp * (0.5 if g == "sx" else 1.0)
            extra_phase = (0.5 * math.pi) if g == "y" else 0.0
            pulses.append(
                AwgPulseInstruction(
                    channel=f"d{q}",
                    pulse_type="DD_XY4" if inst.is_dd_echo else f"DRAG_{g.upper()}",
                    target_qubits=(q,),
                    start_ns=inst.start_ns,
                    duration_ns=inst.duration_ns,
                    amplitude=round(amp, 5),
                    carrier_freq_ghz=qcal.freq_ghz,
                    iq_phase_rad=round(frame_phase[q] + extra_phase, 5),
                )
            )
        else:
            qc_id, qt_id = inst.qubits
            pulses.append(
                AwgPulseInstruction(
                    channel=f"u_{qc_id}_{qt_id}",
                    pulse_type="CR_ECHO_CX",
                    target_qubits=(qc_id, qt_id),
                    start_ns=inst.start_ns,
                    duration_ns=inst.duration_ns,
                    amplitude=0.28,
                    carrier_freq_ghz=backend.qubits[qt_id].freq_ghz,
                    iq_phase_rad=round(frame_phase[qc_id] - frame_phase[qt_id], 5),
                )
            )

    return {
        "total_duration_ns": round(total_duration_ns, 2),
        "virtual_z_zero_time_gates": virtual_z_count,
        "physical_awg_pulses": len(pulses),
        "xy4_dd_sequences_inserted": dd_sequences_inserted,
        "scheduled_instructions": [asdict(i) for i in timeline],
        "awg_pulses": [asdict(p) for p in pulses],
    }
