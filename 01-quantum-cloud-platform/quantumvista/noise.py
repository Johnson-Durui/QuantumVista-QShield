"""
QuantumVista - Density Matrix Noise Engine & Error Mitigation (混态密度矩阵与噪声缓解引擎)
==========================================================================================

真实 NISQ（含噪中等规模量子）芯片并非理想孤立系统，会受到环境热弛豫 (T1)、退相位 (T2) 与门控制误差影响。
本模块基于算符和表示（Kraus Operators: rho -> sum_k K_k rho K_k^dagger）精确模拟开放量子系统，
并内置当前工业界主流的 **零噪声外推 (Zero-Noise Extrapolation, ZNE)** 误差缓解算法。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .statevector import GateOp, QuantumCircuit, gate_matrix_2x2


Matrix2x2 = Tuple[Tuple[complex, complex], Tuple[complex, complex]]


def depolarizing_kraus(p: float) -> List[Matrix2x2]:
    """
    单比特去极化噪声信道 (Single-Qubit Depolarizing Channel):
    以概率 p 将量子态随机替换为完全混合态 I/2，等价于等概率施加 X, Y, Z 错误。
    """
    p = max(0.0, min(1.0, float(p)))
    k0 = math.sqrt(max(0.0, 1.0 - 0.75 * p))
    kp = math.sqrt(p / 4.0)
    return [
        ((k0 + 0j, 0j), (0j, k0 + 0j)),
        ((0j, kp + 0j), (kp + 0j, 0j)),
        ((0j, -1j * kp), (1j * kp, 0j)),
        ((kp + 0j, 0j), (0j, -kp + 0j)),
    ]


def amplitude_damping_kraus(gamma: float) -> List[Matrix2x2]:
    """
    振幅阻尼信道 (Amplitude Damping / T1 Energy Relaxation):
    模拟激发态 |1> 自发辐射光子衰减回基态 |0>，gamma = 1 - exp(-t / T1)。
    """
    gamma = max(0.0, min(1.0, float(gamma)))
    s1 = math.sqrt(1.0 - gamma)
    sg = math.sqrt(gamma)
    return [
        ((1.0 + 0j, 0j), (0j, s1 + 0j)),
        ((0j, sg + 0j), (0j, 0j)),
    ]


def phase_damping_kraus(lam: float) -> List[Matrix2x2]:
    """
    相位阻尼信道 (Phase Damping / T2 Pure Dephasing):
    不改变 |0> 与 |1> 的粒子数布居，但抹除量子叠加态的非对角相干项 rho_01。
    """
    lam = max(0.0, min(1.0, float(lam)))
    s1 = math.sqrt(1.0 - lam)
    sl = math.sqrt(lam)
    return [
        ((1.0 + 0j, 0j), (0j, s1 + 0j)),
        ((0j, 0j), (0j, sl + 0j)),
    ]


@dataclass
class NoiseModel:
    """硬件噪声配置模型 (NISQ Hardware Noise Model)."""

    depolarizing_1q: float = 0.0      # 单比特门去极化错误率
    depolarizing_2q: float = 0.0      # 双比特纠缠门去极化错误率（真实芯片通常比单比特门高 5~10 倍）
    amplitude_damping: float = 0.0    # T1 能量弛豫率 gamma
    phase_damping: float = 0.0        # T2 纯退相位率 lambda
    readout_error: float = 0.0        # 测量读出翻转率 P(0|1) = P(1|0)

    def scaled(self, scale_factor: float) -> "NoiseModel":
        """用于零噪声外推 (ZNE) 的噪声放大副本."""
        return NoiseModel(
            depolarizing_1q=min(0.95, self.depolarizing_1q * scale_factor),
            depolarizing_2q=min(0.95, self.depolarizing_2q * scale_factor),
            amplitude_damping=min(0.95, self.amplitude_damping * scale_factor),
            phase_damping=min(0.95, self.phase_damping * scale_factor),
            readout_error=self.readout_error,
        )


@dataclass
class DensityMatrixResult:
    """混态密度矩阵模拟结果."""

    num_qubits: int
    rho: List[List[complex]]
    readout_error: float = 0.0

    def purity(self) -> float:
        """计算全局量子态纯度 Tr(rho^2): 纯态为 1，完全混合态为 1/2^n."""
        dim = len(self.rho)
        total = 0.0
        for i in range(dim):
            for j in range(dim):
                # rho is Hermitian: rho[j][i] == conj(rho[i][j])
                val = self.rho[i][j]
                total += val.real * val.real + val.imag * val.imag
        return total

    def probabilities(self, include_readout_error: bool = True) -> Dict[str, float]:
        dim = len(self.rho)
        raw = [max(0.0, self.rho[i][i].real) for i in range(dim)]
        if include_readout_error and self.readout_error > 0.0:
            e = self.readout_error
            for q in range(self.num_qubits):
                mask = 1 << q
                updated = [0.0] * dim
                for idx in range(dim):
                    partner = idx ^ mask
                    updated[idx] = (1.0 - e) * raw[idx] + e * raw[partner]
                raw = updated
        return {format(i, f"0{self.num_qubits}b"): raw[i] for i in range(dim)}

    def bloch_vector(self, qubit: int) -> Tuple[float, float, float, float]:
        """从全局混态密度矩阵求偏迹，获得指定量子比特的布洛赫矢量与局域纯度."""
        dim = len(self.rho)
        mask = 1 << qubit
        rho00 = 0.0
        rho11 = 0.0
        rho01 = 0.0 + 0.0j
        for idx in range(dim):
            if (idx & mask) == 0:
                idx1 = idx | mask
                rho00 += self.rho[idx][idx].real
                rho11 += self.rho[idx1][idx1].real
                rho01 += self.rho[idx][idx1]
        x = 2.0 * rho01.real
        y = -2.0 * rho01.imag
        z = rho00 - rho11
        loc_purity = rho00 * rho00 + rho11 * rho11 + 2.0 * (rho01.real * rho01.real + rho01.imag * rho01.imag)
        return (x, y, z, loc_purity)

    def expect_pauli(self, pauli_map: Dict[int, str]) -> float:
        """计算混态下泡利算符期望值 Tr(rho * P)."""
        dim = len(self.rho)
        total = 0.0 + 0.0j
        for idx in range(dim):
            col_idx = idx
            phase = 1.0 + 0.0j
            for q, p_char in pauli_map.items():
                bit = (idx >> q) & 1
                p = p_char.upper()
                if p == "I":
                    continue
                elif p == "X":
                    col_idx ^= 1 << q
                elif p == "Y":
                    col_idx ^= 1 << q
                    phase *= -1.0j if bit == 1 else 1.0j
                elif p == "Z":
                    if bit == 1:
                        phase *= -1.0
                else:
                    raise ValueError(f"Unknown Pauli operator {p_char}")
            # (P |idx>) = phase * |col_idx> => Tr(rho P) = sum_idx <idx| rho P |idx> = sum_idx rho[idx][col_idx] * phase
            total += self.rho[idx][col_idx] * phase
        return total.real


class DensityMatrixSimulator:
    """开放量子系统混态模拟器 (Density Matrix Simulator with Kraus Channels)."""

    @staticmethod
    def _apply_unitary_op(rho: List[List[complex]], op: GateOp) -> List[List[complex]]:
        """计算 U * rho * U^dagger."""
        dim = len(rho)
        ctrl_mask = 0
        for c in op.controls:
            ctrl_mask |= 1 << c

        # Step 1: Left-multiply temp = U * rho
        temp = [row[:] for row in rho]
        if op.name == "swap":
            q1, q2 = op.targets
            m1, m2 = 1 << q1, 1 << q2
            for i in range(dim):
                if (i & ctrl_mask) != ctrl_mask:
                    continue
                if ((i & m1) == 0) and ((i & m2) != 0):
                    j = (i | m1) & ~m2
                    temp[i], temp[j] = temp[j], temp[i]
            # Step 2: Right-multiply temp * U^dagger (swap columns)
            out = [row[:] for row in temp]
            for r in range(dim):
                for i in range(dim):
                    if (i & ctrl_mask) != ctrl_mask:
                        continue
                    if ((i & m1) == 0) and ((i & m2) != 0):
                        j = (i | m1) & ~m2
                        out[r][i], out[r][j] = out[r][j], out[r][i]
            return out

        target = op.targets[0]
        t_mask = 1 << target
        (u00, u01), (u10, u11) = gate_matrix_2x2(op.name, op.params)

        for i0 in range(dim):
            if (i0 & t_mask) != 0 or (i0 & ctrl_mask) != ctrl_mask:
                continue
            i1 = i0 | t_mask
            r0 = temp[i0]
            r1 = temp[i1]
            new_r0 = [u00 * r0[c] + u01 * r1[c] for c in range(dim)]
            new_r1 = [u10 * r0[c] + u11 * r1[c] for c in range(dim)]
            temp[i0] = new_r0
            temp[i1] = new_r1

        # Step 2: Right-multiply out = temp * U^dagger
        u00c, u01c = u00.conjugate(), u01.conjugate()
        u10c, u11c = u10.conjugate(), u11.conjugate()
        out = [row[:] for row in temp]
        for r in range(dim):
            row = out[r]
            for c0 in range(dim):
                if (c0 & t_mask) != 0 or (c0 & ctrl_mask) != ctrl_mask:
                    continue
                c1 = c0 | t_mask
                v0, v1 = row[c0], row[c1]
                row[c0] = v0 * u00c + v1 * u01c
                row[c1] = v0 * u10c + v1 * u11c
        return out

    @staticmethod
    def _apply_kraus_1q(rho: List[List[complex]], qubit: int, kraus_ops: Sequence[Matrix2x2]) -> List[List[complex]]:
        """对指定单比特施加 Kraus 信道: rho' = sum_k K_k rho K_k^dagger."""
        dim = len(rho)
        t_mask = 1 << qubit
        accum = [[0.0 + 0.0j] * dim for _ in range(dim)]

        for (k00, k01), (k10, k11) in kraus_ops:
            temp = [row[:] for row in rho]
            for i0 in range(dim):
                if (i0 & t_mask) != 0:
                    continue
                i1 = i0 | t_mask
                r0, r1 = temp[i0], temp[i1]
                temp[i0] = [k00 * r0[c] + k01 * r1[c] for c in range(dim)]
                temp[i1] = [k10 * r0[c] + k11 * r1[c] for c in range(dim)]

            k00c, k01c = k00.conjugate(), k01.conjugate()
            k10c, k11c = k10.conjugate(), k11.conjugate()
            for r in range(dim):
                row = temp[r]
                acc_row = accum[r]
                for c0 in range(dim):
                    if (c0 & t_mask) != 0:
                        continue
                    c1 = c0 | t_mask
                    v0, v1 = row[c0], row[c1]
                    acc_row[c0] += v0 * k00c + v1 * k01c
                    acc_row[c1] += v0 * k10c + v1 * k11c
        return accum

    @classmethod
    def run(cls, circuit: QuantumCircuit, noise_model: Optional[NoiseModel] = None) -> DensityMatrixResult:
        if circuit.num_qubits > 7:
            raise ValueError("Density matrix simulation supports up to 7 qubits (128x128 matrix) for fast execution.")
        dim = 1 << circuit.num_qubits
        rho = [[0.0 + 0.0j] * dim for _ in range(dim)]
        rho[0][0] = 1.0 + 0.0j

        nm = noise_model or NoiseModel()
        for op in circuit.ops:
            rho = cls._apply_unitary_op(rho, op)
            involved = list(op.controls) + list(op.targets)
            is_multi = len(involved) > 1
            depol_p = nm.depolarizing_2q if is_multi else nm.depolarizing_1q
            if depol_p > 0.0:
                k_dep = depolarizing_kraus(depol_p)
                for q in involved:
                    rho = cls._apply_kraus_1q(rho, q, k_dep)
            if nm.amplitude_damping > 0.0:
                k_ad = amplitude_damping_kraus(nm.amplitude_damping)
                for q in involved:
                    rho = cls._apply_kraus_1q(rho, q, k_ad)
            if nm.phase_damping > 0.0:
                k_pd = phase_damping_kraus(nm.phase_damping)
                for q in involved:
                    rho = cls._apply_kraus_1q(rho, q, k_pd)

        return DensityMatrixResult(circuit.num_qubits, rho, readout_error=nm.readout_error)


def zne_mitigate(
    circuit: QuantumCircuit,
    pauli_observable: Dict[int, str],
    base_noise: NoiseModel,
    scale_factors: Sequence[float] = (1.0, 2.0, 3.0),
) -> Dict[str, object]:
    """
    零噪声外推误差缓解 (Zero-Noise Extrapolation via Richardson Extrapolation).
    原理：既然物理上无法直接把硬件噪声降到 0，我们可以人为把噪声放大到 1x, 2x, 3x，
    测得不同噪声强度下的期望值 E(lambda)，再用拉格朗日/理查德森多项式反向外推到 lambda = 0！
    """
    scales = [float(s) for s in scale_factors]
    noisy_values: List[float] = []
    for s in scales:
        res = DensityMatrixSimulator.run(circuit, base_noise.scaled(s))
        noisy_values.append(res.expect_pauli(pauli_observable))

    # Lagrange polynomial evaluation at x = 0 (Richardson Extrapolation)
    mitigated = 0.0
    n = len(scales)
    for i in range(n):
        weight = 1.0
        for j in range(n):
            if i != j:
                weight *= (0.0 - scales[j]) / (scales[i] - scales[j])
        mitigated += weight * noisy_values[i]

    ideal_res = DensityMatrixSimulator.run(circuit, NoiseModel())
    ideal_val = ideal_res.expect_pauli(pauli_observable)

    return {
        "ideal_expectation": ideal_val,
        "unmitigated_expectation": noisy_values[0],
        "zne_mitigated_expectation": mitigated,
        "scale_factors": scales,
        "noisy_expectations": noisy_values,
        "error_reduction_ratio": (
            abs(noisy_values[0] - ideal_val) / max(1e-12, abs(mitigated - ideal_val))
        ),
    }
