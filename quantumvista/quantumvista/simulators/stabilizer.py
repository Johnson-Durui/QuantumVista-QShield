"""
QuantumVista — Aaronson-Gottesman CHP Stabilizer Tableau Simulator (百比特级稳定子模拟器)
==========================================================================================

参考文献:
  Scott Aaronson & Daniel Gottesman, "Improved Simulation of Stabilizer Circuits",
  Physical Review A 70, 052328 (2004).

核心工程价值:
- 传统态矢模拟器受限于 O(2^n) 指数内存墙（30 比特即需 16 GB 内存）；
- 基于二元辛矩阵 (Binary Symplectic Tableau over GF(2)) 的 Gottesman-Knill 稳定子引擎仅需
  2n x (2n + 1) 个比特，单门更新复杂度 O(n)，测量复杂度 O(n^2)，可在毫秒级精确模拟
  **100 ~ 500+ 量子比特** 的多体纠缠、量子隐形传态与表面码/Steane/Shor 量子纠错电路！
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Sequence, Tuple

from ..exceptions import NonCliffordGateError
from ..statevector import GateOp, QuantumCircuit


def _pauli_phase_g(x1: int, z1: int, x2: int, z2: int) -> int:
    """计算两个单比特泡利算符乘积的虚数幂次指数 g in {-1, 0, +1}: P1 * P2 = i^g * P3."""
    if x1 == 0 and z1 == 0:
        return 0
    if x1 == 1 and z1 == 1:
        return z2 - x2
    if x1 == 1 and z1 == 0:
        return z2 * (2 * x2 - 1)
    return x2 * (1 - 2 * z2)


class StabilizerSimulator:
    """
    Aaronson-Gottesman CHP 稳定子模拟器.
    表结构:
      - 行 0 .. n-1: 反稳定子生成元 (Destabilizers)
      - 行 n .. 2n-1: 稳定子生成元 (Stabilizers)
      - 行 2n: 确定性测量相位累加暂存行 (Scratch Row)
    """

    def __init__(self, num_qubits: int, seed: Optional[int] = None) -> None:
        if num_qubits < 1 or num_qubits > 512:
            raise ValueError("num_qubits must be between 1 and 512.")
        self.n = num_qubits
        self.rng = random.Random(seed)
        rows = 2 * num_qubits + 1
        self.x: List[List[int]] = [[0] * num_qubits for _ in range(rows)]
        self.z: List[List[int]] = [[0] * num_qubits for _ in range(rows)]
        self.r: List[int] = [0] * rows

        # 初始态 |0...0>: 反稳定子第 i 行为 X_i，稳定子第 n+i 行为 +Z_i
        for i in range(num_qubits):
            self.x[i][i] = 1
            self.z[num_qubits + i][i] = 1

    def copy(self) -> "StabilizerSimulator":
        clone = StabilizerSimulator(self.n)
        clone.x = [row[:] for row in self.x]
        clone.z = [row[:] for row in self.z]
        clone.r = self.r[:]
        return clone

    def _rowsum(self, h: int, i: int) -> None:
        """在辛表上将第 i 行泡利串左乘并入第 h 行，精确追踪 ±1 符号相位."""
        acc = 2 * self.r[h] + 2 * self.r[i]
        xh, zh = self.x[h], self.z[h]
        xi, zi = self.x[i], self.z[i]
        for j in range(self.n):
            acc += _pauli_phase_g(xi[j], zi[j], xh[j], zh[j])
            xh[j] ^= xi[j]
            zh[j] ^= zi[j]
        mod4 = acc % 4
        self.r[h] = 1 if mod4 == 2 else 0

    # ---- Clifford 门集 O(n) 辛变换 ----
    def h(self, a: int) -> "StabilizerSimulator":
        for i in range(2 * self.n):
            xa, za = self.x[i][a], self.z[i][a]
            self.r[i] ^= xa & za
            self.x[i][a], self.z[i][a] = za, xa
        return self

    def s(self, a: int) -> "StabilizerSimulator":
        for i in range(2 * self.n):
            xa, za = self.x[i][a], self.z[i][a]
            self.r[i] ^= xa & za
            self.z[i][a] = za ^ xa
        return self

    def sdg(self, a: int) -> "StabilizerSimulator":
        # S^\dagger = S^3
        return self.s(a).s(a).s(a)

    def x_gate(self, a: int) -> "StabilizerSimulator":
        for i in range(2 * self.n):
            self.r[i] ^= self.z[i][a]
        return self

    def z_gate(self, a: int) -> "StabilizerSimulator":
        for i in range(2 * self.n):
            self.r[i] ^= self.x[i][a]
        return self

    def y_gate(self, a: int) -> "StabilizerSimulator":
        for i in range(2 * self.n):
            self.r[i] ^= self.x[i][a] ^ self.z[i][a]
        return self

    def sx(self, a: int) -> "StabilizerSimulator":
        # sqrt(X) = H * S * H
        return self.h(a).s(a).h(a)

    def cx(self, a: int, b: int) -> "StabilizerSimulator":
        for i in range(2 * self.n):
            xa, za = self.x[i][a], self.z[i][a]
            xb, zb = self.x[i][b], self.z[i][b]
            self.r[i] ^= xa & zb & (xb ^ za ^ 1)
            self.x[i][b] = xb ^ xa
            self.z[i][a] = za ^ zb
        return self

    def cz(self, a: int, b: int) -> "StabilizerSimulator":
        return self.h(b).cx(a, b).h(b)

    def cy(self, a: int, b: int) -> "StabilizerSimulator":
        return self.sdg(b).cx(a, b).s(b)

    def swap(self, a: int, b: int) -> "StabilizerSimulator":
        return self.cx(a, b).cx(b, a).cx(a, b)

    def apply_op(self, op: GateOp) -> None:
        tag = (op.label or op.name).lower()
        if tag in ("id", "i"):
            return
        if tag == "h" and not op.controls:
            self.h(op.targets[0])
        elif tag == "s" and not op.controls:
            self.s(op.targets[0])
        elif tag == "sdg" and not op.controls:
            self.sdg(op.targets[0])
        elif tag == "sx" and not op.controls:
            self.sx(op.targets[0])
        elif tag == "x" and not op.controls:
            self.x_gate(op.targets[0])
        elif tag == "y" and not op.controls:
            self.y_gate(op.targets[0])
        elif tag == "z" and not op.controls:
            self.z_gate(op.targets[0])
        elif tag == "cx" or (op.name == "x" and len(op.controls) == 1):
            self.cx(op.controls[0], op.targets[0])
        elif tag == "cz" or (op.name == "z" and len(op.controls) == 1):
            self.cz(op.controls[0], op.targets[0])
        elif tag == "cy" or (op.name == "y" and len(op.controls) == 1):
            self.cy(op.controls[0], op.targets[0])
        elif tag == "swap" and not op.controls:
            self.swap(op.targets[0], op.targets[1])
        else:
            raise NonCliffordGateError(
                f"Gate '{tag}' is non-Clifford and cannot be simulated in stabilizer tableau mode."
            )

    def measure(self, a: int, forced_outcome: Optional[int] = None) -> Tuple[int, bool]:
        """
        对比特 a 执行计算基 Z_a 投影测量，原地坍缩更新辛表。
        返回 (outcome in {0, 1}, is_random: bool)。
        """
        n = self.n
        # 查找是否存在与 Z_a 反对易 (x[p][a] == 1) 的稳定子生成元 p in [n, 2n-1]
        p: Optional[int] = None
        for idx in range(n, 2 * n):
            if self.x[idx][a] == 1:
                p = idx
                break

        if p is not None:
            # 情况 1：随机测量结果 (50/50)
            for i in range(2 * n):
                if i != p and self.x[i][a] == 1:
                    self._rowsum(i, p)
            # 将原稳定子行 p 降级至对应反稳定子行 p - n
            self.x[p - n] = self.x[p][:]
            self.z[p - n] = self.z[p][:]
            self.r[p - n] = self.r[p]
            # 将第 p 行重置为测量坍缩后的 ±Z_a
            self.x[p] = [0] * n
            self.z[p] = [0] * n
            self.z[p][a] = 1
            outcome = forced_outcome if forced_outcome in (0, 1) else self.rng.randint(0, 1)
            self.r[p] = outcome
            return (outcome, True)

        # 情况 2：确定性测量结果 —— 利用反稳定子指示位组合出 ±Z_a
        scratch = 2 * n
        self.x[scratch] = [0] * n
        self.z[scratch] = [0] * n
        self.r[scratch] = 0
        for i in range(n):
            if self.x[i][a] == 1:
                self._rowsum(scratch, i + n)
        return (self.r[scratch], False)

    def stabilizer_generators(self) -> List[str]:
        """导出当前 n 个稳定子生成元的泡利字符串表示，例如 '+XXXXIII', '-ZZIIIII'."""
        paulis = {
            (0, 0): "I",
            (1, 0): "X",
            (1, 1): "Y",
            (0, 1): "Z",
        }
        gens: List[str] = []
        for row in range(self.n, 2 * self.n):
            sign = "-" if self.r[row] == 1 else "+"
            body = "".join(paulis[(self.x[row][q], self.z[row][q])] for q in range(self.n))
            gens.append(f"{sign}{body}")
        return gens

    @classmethod
    def run_circuit(cls, ops: Sequence[GateOp], num_qubits: int, shots: int = 256, seed: int = 42) -> Dict[str, object]:
        """执行大规模 Clifford 线路并采样测量比特串分布."""
        base = cls(num_qubits, seed=seed)
        for op in ops:
            base.apply_op(op)

        generators = base.stabilizer_generators()
        counts: Dict[str, int] = {}
        rng = random.Random(seed + 1)
        for _ in range(shots):
            sim = base.copy()
            sim.rng = rng
            bits = [0] * num_qubits
            for q in range(num_qubits):
                bits[q], _ = sim.measure(q)
            # 小端显示约定: |q_{n-1}...q_1 q_0>
            bitstr = "".join(str(bits[num_qubits - 1 - i]) for i in range(num_qubits))
            counts[bitstr] = counts.get(bitstr, 0) + 1

        sorted_counts = dict(sorted(counts.items(), key=lambda kv: kv[1], reverse=True))
        return {
            "num_qubits": num_qubits,
            "shots": shots,
            "stabilizers": generators,
            "counts": sorted_counts,
        }
