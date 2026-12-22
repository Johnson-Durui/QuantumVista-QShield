"""
QuantumVista — Stochastic Monte-Carlo Quantum Trajectory Simulator & Readout Mitigation
==========================================================================================

为什么工业界需要蒙特卡洛量子轨迹法 (Quantum Trajectory / Wavefunction Monte-Carlo Unraveling)？
- 完整混态密度矩阵 rho 需要 2^n x 2^n 复数矩阵，当 n = 12 时单矩阵即达 16,777,216 个复数！
- 量子轨迹法将每个 Kraus 噪声信道分解为随机量子跃迁 (Quantum Jumps)，每条轨迹仅演化长度为 2^n 的纯态矢，
  以 O(N_trajectories * 2^n) 内存轻松模拟 12~14 比特含噪超导芯片，并支持并行统计平均！

同时提供工业界必备的 **测量读出混淆矩阵逆映射缓解 (Readout Confusion Matrix Mitigation)**。
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Sequence, Tuple

from ..noise import NoiseModel, amplitude_damping_kraus, depolarizing_kraus, phase_damping_kraus
from ..statevector import GateOp, QuantumCircuit, SimulationResult, StatevectorSimulator


def _apply_2x2_nonunitary(
    state: List[complex],
    qubit: int,
    mat: Tuple[Tuple[complex, complex], Tuple[complex, complex]],
) -> Tuple[List[complex], float]:
    """对纯态矢施加单个 2x2 Kraus 算符 K_m，返回未归一化新态及范数平方 <psi|K_m^dag K_m|psi>."""
    dim = len(state)
    mask = 1 << qubit
    (k00, k01), (k10, k11) = mat
    out = state[:]
    norm_sq = 0.0
    for i0 in range(dim):
        if (i0 & mask) != 0:
            continue
        i1 = i0 | mask
        a0, a1 = state[i0], state[i1]
        n0 = k00 * a0 + k01 * a1
        n1 = k10 * a0 + k11 * a1
        out[i0] = n0
        out[i1] = n1
        norm_sq += (n0.real * n0.real + n0.imag * n0.imag) + (n1.real * n1.real + n1.imag * n1.imag)
    return out, norm_sq


def _stochastic_kraus_step(
    state: List[complex],
    qubit: int,
    kraus_ops: Sequence[Tuple[Tuple[complex, complex], Tuple[complex, complex]]],
    rng: random.Random,
) -> List[complex]:
    """根据概率 p_m = ||K_m |psi>||^2 随机抽取一条量子跃迁分支并重新归一化."""
    r = rng.random()
    cumulative = 0.0
    chosen_state = state
    chosen_norm = 1.0

    for k_mat in kraus_ops:
        cand_state, prob = _apply_2x2_nonunitary(state, qubit, k_mat)
        cumulative += prob
        if r <= cumulative + 1e-12:
            chosen_state = cand_state
            chosen_norm = max(1e-15, prob)
            break

    inv_norm = 1.0 / math.sqrt(chosen_norm)
    return [amp * inv_norm for amp in chosen_state]


class TrajectorySimulator:
    """随机波函数量子轨迹模拟器 (Monte-Carlo Wavefunction Simulator)."""

    @classmethod
    def run(
        cls,
        circuit: QuantumCircuit,
        noise_model: NoiseModel,
        num_trajectories: int = 128,
        shots_per_trajectory: int = 8,
        pauli_observables: Optional[Dict[str, Dict[int, str]]] = None,
        seed: int = 42,
    ) -> Dict[str, object]:
        rng = random.Random(seed)
        dim = 1 << circuit.num_qubits
        avg_probs = [0.0] * dim
        obs_accum: Dict[str, float] = {k: 0.0 for k in (pauli_observables or {})}
        total_counts: Dict[str, int] = {}

        dep1_ops = depolarizing_kraus(noise_model.depolarizing_1q) if noise_model.depolarizing_1q > 0 else None
        dep2_ops = depolarizing_kraus(noise_model.depolarizing_2q) if noise_model.depolarizing_2q > 0 else None
        ad_ops = amplitude_damping_kraus(noise_model.amplitude_damping) if noise_model.amplitude_damping > 0 else None
        pd_ops = phase_damping_kraus(noise_model.phase_damping) if noise_model.phase_damping > 0 else None

        population = list(range(dim))

        for _ in range(num_trajectories):
            state = [0.0 + 0.0j] * dim
            state[0] = 1.0 + 0.0j

            for op in circuit.ops:
                StatevectorSimulator.apply_op(state, op)
                involved = list(op.controls) + list(op.targets)
                dep_ops = dep2_ops if len(involved) > 1 else dep1_ops
                if dep_ops is not None:
                    for q in involved:
                        state = _stochastic_kraus_step(state, q, dep_ops, rng)
                if ad_ops is not None:
                    for q in involved:
                        state = _stochastic_kraus_step(state, q, ad_ops, rng)
                if pd_ops is not None:
                    for q in involved:
                        state = _stochastic_kraus_step(state, q, pd_ops, rng)

            sim_res = SimulationResult(circuit.num_qubits, state)
            weights = [a.real * a.real + a.imag * a.imag for a in state]
            for idx, w in enumerate(weights):
                avg_probs[idx] += w / num_trajectories

            if pauli_observables:
                for obs_name, p_map in pauli_observables.items():
                    obs_accum[obs_name] += sim_res.expect_pauli(p_map) / num_trajectories

            drawn = rng.choices(population, weights=weights, k=shots_per_trajectory)
            for idx in drawn:
                measured_idx = idx
                if noise_model.readout_error > 0.0:
                    for q in range(circuit.num_qubits):
                        if rng.random() < noise_model.readout_error:
                            measured_idx ^= 1 << q
                bitstr = format(measured_idx, f"0{circuit.num_qubits}b")
                total_counts[bitstr] = total_counts.get(bitstr, 0) + 1

        return {
            "num_qubits": circuit.num_qubits,
            "num_trajectories": num_trajectories,
            "total_shots": num_trajectories * shots_per_trajectory,
            "probabilities": {format(i, f"0{circuit.num_qubits}b"): avg_probs[i] for i in range(dim)},
            "counts": dict(sorted(total_counts.items(), key=lambda kv: kv[1], reverse=True)),
            "observables": obs_accum,
        }


def mitigate_readout_probabilities(
    raw_probs: Dict[str, float],
    num_qubits: int,
    per_qubit_confusion: Sequence[Tuple[float, float]],
) -> Dict[str, float]:
    """
    张量积单比特读出赋值矩阵求逆缓解 (Tensor-Product Readout Assignment Mitigation):
    设第 q 比特读出错误率为 (e0 = P(1|0), e1 = P(0|1))，则单比特混淆矩阵为:
      M_q = [[1 - e0, e1], [e0, 1 - e1]]
    其精确解析逆矩阵为:
      M_q^{-1} = 1 / (1 - e0 - e1) * [[1 - e1, -e1], [-e0, 1 - e0]]
    逐比特执行 O(n * 2^n) Kronecker 逆变换并对物理概率单纯形做非负投影归一化！
    """
    dim = 1 << num_qubits
    vec = [raw_probs.get(format(i, f"0{num_qubits}b"), 0.0) for i in range(dim)]

    for q in range(num_qubits):
        e0, e1 = per_qubit_confusion[q]
        det = max(1e-6, 1.0 - e0 - e1)
        inv00 = (1.0 - e1) / det
        inv01 = -e1 / det
        inv10 = -e0 / det
        inv11 = (1.0 - e0) / det
        mask = 1 << q
        nxt = vec[:]
        for i0 in range(dim):
            if (i0 & mask) != 0:
                continue
            i1 = i0 | mask
            v0, v1 = vec[i0], vec[i1]
            nxt[i0] = inv00 * v0 + inv01 * v1
            nxt[i1] = inv10 * v0 + inv11 * v1
        vec = nxt

    # 裁剪统计涨落引起的微弱负值并重新归一化到概率单纯形
    clipped = [max(0.0, v) for v in vec]
    s = sum(clipped) or 1.0
    return {format(i, f"0{num_qubits}b"): clipped[i] / s for i in range(dim)}
