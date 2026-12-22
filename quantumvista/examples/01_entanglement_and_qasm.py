"""
示例 01：量子叠加、多体纠缠与真实超导芯片拓扑编译 (Entanglement & Chip Topology Transpilation)
运行: python examples/01_entanglement_and_qasm.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from quantumvista import TOPOLOGIES, QuantumCircuit, StatevectorSimulator, state_fidelity, to_qasm2, transpile_to_topology


def main() -> None:
    # 1. 构建跨越芯片首尾比特的 5-Qubit GHZ 薛定谔猫态线路
    qc = QuantumCircuit(5, name="ghz_5q")
    qc.h(0).cx(0, 2).cx(2, 4).cx(0, 1).cx(1, 3)

    ideal_res = StatevectorSimulator.run(qc)
    probs = {k: round(v, 4) for k, v in ideal_res.probabilities().items() if v > 1e-4}
    print("1. 理想 5-Qubit GHZ 测量分布:", probs)

    # 2. 导出为业界通用标准 OpenQASM 2.0 (可直接提交 IBM Quantum / 本源量子云平台)
    print("\n2. 导出的 OpenQASM 2.0 标准代码:\n" + "-" * 40)
    print(to_qasm2(qc, include_measurements=True))

    # 3. 编译映射到不同受限超导耦合拓扑，验证量子态保真度 100% 一致
    print("\n3. 不同芯片拓扑自动 SWAP 路由对比:")
    for name in ("ALL_TO_ALL_5Q", "STAR_5Q", "RING_5Q", "LINEAR_5Q"):
        rep = transpile_to_topology(qc, TOPOLOGIES[name])
        routed_res = StatevectorSimulator.run(rep.routed_circuit)
        fid = state_fidelity(ideal_res.statevector, routed_res.statevector)
        print(
            f"   [{name:<13}] 插入 SWAP={rep.inserted_swaps:<2d} | "
            f"线路深度 {rep.original_depth} -> {rep.routed_depth:<2d} | 等价保真度 F={fid:.6f}"
        )


if __name__ == "__main__":
    main()
