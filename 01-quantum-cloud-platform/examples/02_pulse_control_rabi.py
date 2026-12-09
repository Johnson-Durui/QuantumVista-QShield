"""
示例 02：量子测控上位机脉冲仿真 —— 拉比振荡标定与 DRAG 微波脉冲演化
运行: python examples/02_pulse_control_rabi.py
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from quantumvista import PulseSpec, rabi_sweep, simulate_iq_readout_shots, simulate_pulse


def main() -> None:
    # 1. 执行拉比时间扫描 (Time-Rabi Sweep) 寻找 pi 脉冲宽度
    amp = math.pi / 40.0  # 目标: 40ns 实现完整 |0> -> |1> 翻转
    sweep = rabi_sweep(amplitude=amp, max_duration_ns=80.0, t1_ns=2000.0, t2_ns=1500.0, points=9)
    print("1. 拉比振荡标定扫描 (Time-Rabi Calibration):")
    for t_ns, p1 in zip(sweep["durations_ns"], sweep["p1"]):
        bar = "#" * int(round(p1 * 30))
        print(f"   tau = {t_ns:5.1f} ns | P(|1>) = {p1:6.2%} | {bar}")

    # 2. 使用工业级 DRAG 脉冲抑制高能级泄漏并做单发 IQ 混频解调读出
    drag_pi = PulseSpec(shape="drag", amplitude=0.198, duration_ns=40.0, drag_beta=0.5)
    traj = simulate_pulse(drag_pi, t1_ns=2000.0, t2_ns=1500.0)
    iq = simulate_iq_readout_shots(traj.p1[-1], shots=500, snr=3.5)
    print(f"\n2. 40ns DRAG 脉冲末态 P(|1>) = {traj.p1[-1]:.2%}")
    print(f"   500 次单发色散读出: 判为 |0> 共 {len(iq['cluster_0'])} 次, 判为 |1> 共 {len(iq['cluster_1'])} 次")


if __name__ == "__main__":
    main()
