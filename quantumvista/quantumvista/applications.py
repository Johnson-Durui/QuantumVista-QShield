"""
QuantumVista - Core Quantum Algorithms & Industry Applications (核心量子算法与三大商业落地场景)
=================================================================================================

涵盖量子计算企业招聘中最常考察的五大算法工程方向：
1. Grover 量子无序搜索 (Amplitude Amplification): O(sqrt(N)) 二次加速
2. 三比特量子纠错码 (3-Qubit Bit-Flip & Phase-Flip QEC): 不破坏未知叠加态的伴随式诊断与恢复
3. VQE 变分量子本征求解器 (Ab-Initio STO-3G H2 氢分子基态势能面): 生物医药与量子化学基石 + 参数平移梯度法则
4. QAOA 量子近似优化算法 (Graph Max-Cut): 物流网络切分、电网负载均衡与投资组合优化
5. QML 变分量子分类器 (Data Re-uploading Variational Quantum Classifier): 量子机器学习非线性分类
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .statevector import QuantumCircuit, StatevectorSimulator, state_fidelity


# ==============================================================================
# 1. Grover 量子搜索算法 (Grover's Amplitude Amplification)
# ==============================================================================

def grover_search(num_qubits: int = 4, target_index: int = 11, iterations: Optional[int] = None) -> Dict[str, object]:
    """
    在 N = 2^n 个无序元素中搜索 target_index。
    记录每一轮 [Oracle 相位翻转 + Diffusion 均值镜面反射] 后的概率演化，直观展示振幅放大几何旋转。
    """
    dim = 1 << num_qubits
    if target_index < 0 or target_index >= dim:
        raise ValueError(f"target_index {target_index} out of range [0, {dim - 1}]")

    optimal_iters = max(1, int(round((math.pi / 4.0) * math.sqrt(dim) - 0.5)))
    steps = optimal_iters if iterations is None else int(iterations)

    # 初始均匀叠加态 H^{\otimes n} |0>
    amp0 = 1.0 / math.sqrt(dim)
    state = [amp0 + 0j] * dim

    history: List[Dict[str, object]] = [
        {
            "iteration": 0,
            "target_probability": 1.0 / dim,
            "amplitudes_real": [a.real for a in state],
        }
    ]

    for step in range(1, steps + 1):
        # 1) 相位神谕 Oracle U_w: 仅将目标态振幅符号翻转 |w> -> -|w>
        state[target_index] = -state[target_index]

        # 2) 格罗弗扩散算子 U_s = 2|s><s| - I: 所有振幅关于平均值做镜面对称反射！
        mean_amp = sum(state) / dim
        state = [2.0 * mean_amp - a for a in state]

        tp = state[target_index].real ** 2 + state[target_index].imag ** 2
        history.append(
            {
                "iteration": step,
                "target_probability": tp,
                "amplitudes_real": [a.real for a in state],
            }
        )

    return {
        "num_qubits": num_qubits,
        "search_space_size": dim,
        "target_index": target_index,
        "target_bitstring": format(target_index, f"0{num_qubits}b"),
        "optimal_iterations": optimal_iters,
        "executed_iterations": steps,
        "classical_expected_queries": dim / 2.0,
        "final_target_probability": history[-1]["target_probability"],
        "history": history,
    }


# ==============================================================================
# 2. 三比特量子纠错码 (3-Qubit Quantum Error Correction Code)
# ==============================================================================

def simulate_three_qubit_qec(
    theta: float = 1.1,
    phi: float = 0.6,
    error_type: str = "bit_flip",     # 'bit_flip' (X 错误) | 'phase_flip' (Z 错误) | 'none'
    corrupted_qubit: int = 1,          # 0, 1, or 2
) -> Dict[str, object]:
    """
    演示完整的 5 比特（3 数据比特 q[0..2] + 2 辅助诊断比特 q[3..4]）量子纠错全流程！
    核心奇迹：我们从未直接测量数据比特（否则未知叠加态 alpha|0> + beta|1> 会坍缩毁灭），
    而是通过辅助比特提取奇偶校验伴随式 (Error Syndrome)，在不获知 alpha, beta 任何信息的前提下 100% 精准修复错误！
    """
    if corrupted_qubit not in (0, 1, 2):
        raise ValueError("corrupted_qubit must be 0, 1, or 2.")

    # 待保护的任意单比特秘密量子态 |psi_secret> = cos(theta/2)|0> + e^{i*phi} sin(theta/2)|1>
    alpha = math.cos(theta / 2.0) + 0j
    beta = cmath.exp(1j * phi) * math.sin(theta / 2.0)
    secret_1q = [alpha, beta]

    # 构建 5 比特线路：q0, q1, q2 为逻辑编码区，q3, q4 为伴随式辅助比特 (Ancillas)
    qc = QuantumCircuit(5, name="3qubit_qec")
    # 制备秘密消息在 q0 上: U3(theta, phi, 0)|0>
    qc.u3(theta, phi, 0.0, 0)

    is_phase = error_type.lower() == "phase_flip"

    # ---- Step 1: 冗余纠缠编码 (Encoding) ----
    qc.cx(0, 1).cx(0, 2)
    if is_phase:
        # 相位翻转码将 |000>, |111> 变换到 |+++>, |---> 基下，使 Z 错误转化为可被校验的 X 型翻转
        qc.h(0).h(1).h(2)

    # 记录受损前但未注入错误时的参考态，或注入宇宙射线单比特错误
    if error_type.lower() == "bit_flip":
        qc.x(corrupted_qubit)
    elif is_phase:
        qc.z(corrupted_qubit)
    elif error_type.lower() != "none":
        raise ValueError(f"Unsupported error_type: {error_type}")

    # 对照组：若不使用量子纠错，裸单比特直接遭受同种宇宙射线攻击后的残余保真度
    qc_bare = QuantumCircuit(1, name="bare_1q").u3(theta, phi, 0.0, 0)
    if error_type.lower() == "bit_flip":
        qc_bare.x(0)
    elif is_phase:
        qc_bare.z(0)
    bare_res = StatevectorSimulator.run(qc_bare)
    damaged_fidelity = state_fidelity(bare_res.statevector, secret_1q)

    # ---- Step 2: 伴随式提取 (Syndrome Extraction via Ancillas q3, q4) ----
    if is_phase:
        qc.h(0).h(1).h(2)
    # q3 测量 Z0*Z1 奇偶性，q4 测量 Z1*Z2 奇偶性
    qc.cx(0, 3).cx(1, 3)
    qc.cx(1, 4).cx(2, 4)

    syndrome_res = StatevectorSimulator.run(qc)
    # 确定伴随式比特 (s1=q4, s0=q3)
    syndrome_bits = _extract_deterministic_ancillas(syndrome_res.statevector)
    s_q3, s_q4 = syndrome_bits

    # ---- Step 3: 根据伴随式查表施加恢复门 (Recovery) ----
    # (q3=Z0Z1, q4=Z1Z2):
    # (0, 0) -> 无错误
    # (1, 0) -> q0 发生翻转
    # (1, 1) -> q1 发生翻转
    # (0, 1) -> q2 发生翻转
    diagnosed_qubit: Optional[int] = None
    if (s_q3, s_q4) == (1, 0):
        diagnosed_qubit = 0
        qc.x(0)
    elif (s_q3, s_q4) == (1, 1):
        diagnosed_qubit = 1
        qc.x(1)
    elif (s_q3, s_q4) == (0, 1):
        diagnosed_qubit = 2
        qc.x(2)

    # 解码还原逻辑比特回 q0
    qc.cx(0, 2).cx(0, 1)
    recovered_res = StatevectorSimulator.run(qc)
    recovered_fidelity = _single_qubit_subspace_fidelity(recovered_res.statevector, 0, secret_1q)

    return {
        "error_type": error_type,
        "injected_qubit": None if error_type.lower() == "none" else corrupted_qubit,
        "syndrome_q3_q4": f"{s_q3}{s_q4}",
        "diagnosed_qubit": diagnosed_qubit,
        "uncorrected_fidelity": damaged_fidelity,
        "recovered_fidelity": recovered_fidelity,
    }


def _extract_deterministic_ancillas(statevector: Sequence[complex]) -> Tuple[int, int]:
    """提取伴随式辅助比特 q3, q4 的确定性测量值."""
    best_prob = -1.0
    best_idx = 0
    for idx, amp in enumerate(statevector):
        p = amp.real * amp.real + amp.imag * amp.imag
        if p > best_prob:
            best_prob = p
            best_idx = idx
    return ((best_idx >> 3) & 1, (best_idx >> 4) & 1)


def _single_qubit_subspace_fidelity(
    full_state: Sequence[complex],
    target_qubit: int,
    expected_1q: Sequence[complex],
) -> float:
    """计算多比特态对其他比特求偏迹后，目标比特约化密度矩阵与目标纯态 |psi> 的保真度 <psi|rho_q|psi>."""
    mask = 1 << target_qubit
    rho00 = 0.0
    rho11 = 0.0
    rho01 = 0.0 + 0.0j
    for idx in range(len(full_state)):
        if (idx & mask) == 0:
            a0 = full_state[idx]
            a1 = full_state[idx | mask]
            rho00 += a0.real * a0.real + a0.imag * a0.imag
            rho11 += a1.real * a1.real + a1.imag * a1.imag
            rho01 += a0 * a1.conjugate()
    c0, c1 = expected_1q[0], expected_1q[1]
    val = (
        (c0.conjugate() * c0) * rho00
        + (c1.conjugate() * c1) * rho11
        + c0.conjugate() * c1 * rho01
        + c1.conjugate() * c0 * rho01.conjugate()
    )
    return max(0.0, min(1.0, val.real))


# ==============================================================================
# 3. 第一性原理 STO-3G 氢分子 VQE 变分量子本征求解器 (Quantum Chemistry)
# ==============================================================================

_ZETA2 = 1.24 ** 2
_STO3G_ALPHAS = [0.109818 * _ZETA2, 0.405771 * _ZETA2, 2.227660 * _ZETA2]
_STO3G_COEFS = [0.444635, 0.535328, 0.154329]
_STO3G_NORMS = [c * (2.0 * a / math.pi) ** 0.75 for c, a in zip(_STO3G_COEFS, _STO3G_ALPHAS)]
_BOHR_IN_ANGSTROM = 0.529177210903


def _boys_f0(t: float) -> float:
    if t < 1e-8:
        return 1.0 - t / 3.0 + (t * t) / 10.0
    return 0.5 * math.sqrt(math.pi / t) * math.erf(math.sqrt(t))


def h2_hamiltonian_sto3g(bond_length_angstrom: float) -> Dict[str, object]:
    """
    基于 Szabo & Ostlund 从头算量子化学高斯积分，实时计算任意核间距 R (Angstrom) 下
    H2 氢分子的 STO-3G 分子轨道积分，并通过宇称约化映射为精确 2-Qubit 泡利哈密顿量:
      H(R) = g0*I + g1*Z0 + g2*Z1 + g3*Z0*Z1 + g4*X0*X1 + g5*Y0*Y1
    """
    R = float(bond_length_angstrom) / _BOHR_IN_ANGSTROM
    pos = (0.0, R)

    def overlap(a_idx: int, b_idx: int) -> float:
        d2 = (pos[a_idx] - pos[b_idx]) ** 2
        s = 0.0
        for i in range(3):
            for j in range(3):
                p = _STO3G_ALPHAS[i] + _STO3G_ALPHAS[j]
                s += (
                    _STO3G_NORMS[i]
                    * _STO3G_NORMS[j]
                    * (math.pi / p) ** 1.5
                    * math.exp(-_STO3G_ALPHAS[i] * _STO3G_ALPHAS[j] / p * d2)
                )
        return s

    def kinetic(a_idx: int, b_idx: int) -> float:
        d2 = (pos[a_idx] - pos[b_idx]) ** 2
        t = 0.0
        for i, ai in enumerate(_STO3G_ALPHAS):
            for j, aj in enumerate(_STO3G_ALPHAS):
                p = ai + aj
                mu = ai * aj / p
                t += _STO3G_NORMS[i] * _STO3G_NORMS[j] * mu * (3.0 - 2.0 * mu * d2) * (math.pi / p) ** 1.5 * math.exp(-mu * d2)
        return t

    def nuclear_attr(a_idx: int, b_idx: int, c_idx: int) -> float:
        d2 = (pos[a_idx] - pos[b_idx]) ** 2
        v = 0.0
        for i, ai in enumerate(_STO3G_ALPHAS):
            for j, aj in enumerate(_STO3G_ALPHAS):
                p = ai + aj
                rp = (ai * pos[a_idx] + aj * pos[b_idx]) / p
                v += (
                    -_STO3G_NORMS[i]
                    * _STO3G_NORMS[j]
                    * (2.0 * math.pi / p)
                    * math.exp(-ai * aj / p * d2)
                    * _boys_f0(p * (rp - pos[c_idx]) ** 2)
                )
        return v

    def two_elec(a_idx: int, b_idx: int, c_idx: int, d_idx: int) -> float:
        dab2 = (pos[a_idx] - pos[b_idx]) ** 2
        dcd2 = (pos[c_idx] - pos[d_idx]) ** 2
        val = 0.0
        for i, ai in enumerate(_STO3G_ALPHAS):
            for j, aj in enumerate(_STO3G_ALPHAS):
                p = ai + aj
                rp = (ai * pos[a_idx] + aj * pos[b_idx]) / p
                ab_fac = _STO3G_NORMS[i] * _STO3G_NORMS[j] * math.exp(-ai * aj / p * dab2)
                for k, ak in enumerate(_STO3G_ALPHAS):
                    for l, al in enumerate(_STO3G_ALPHAS):
                        q = ak + al
                        rq = (ak * pos[c_idx] + al * pos[d_idx]) / q
                        val += (
                            ab_fac
                            * _STO3G_NORMS[k]
                            * _STO3G_NORMS[l]
                            * (2.0 * (math.pi ** 2.5) / (p * q * math.sqrt(p + q)))
                            * math.exp(-ak * al / q * dcd2)
                            * _boys_f0((p * q / (p + q)) * (rp - rq) ** 2)
                        )
        return val

    s12 = overlap(0, 1)
    h11 = kinetic(0, 0) + nuclear_attr(0, 0, 0) + nuclear_attr(0, 0, 1)
    h12 = kinetic(0, 1) + nuclear_attr(0, 1, 0) + nuclear_attr(0, 1, 1)
    cg = 1.0 / math.sqrt(2.0 * (1.0 + s12))
    cu = 1.0 / math.sqrt(2.0 * (1.0 - s12))

    h_gg = 2.0 * cg * cg * (h11 + h12)
    h_uu = 2.0 * cu * cu * (h11 - h12)
    j1111 = two_elec(0, 0, 0, 0)
    j1122 = two_elec(0, 0, 1, 1)
    j1212 = two_elec(0, 1, 0, 1)
    j1112 = two_elec(0, 0, 0, 1)

    gggg = (cg ** 4) * (2.0 * j1111 + 2.0 * j1122 + 4.0 * j1212 + 8.0 * j1112)
    uuuu = (cu ** 4) * (2.0 * j1111 + 2.0 * j1122 + 4.0 * j1212 - 8.0 * j1112)
    gguu = (cg ** 2) * (cu ** 2) * (2.0 * j1111 + 2.0 * j1122 - 4.0 * j1212)
    gugu = (cg ** 2) * (cu ** 2) * (2.0 * j1111 - 2.0 * j1122)
    enuc = 1.0 / R

    # 四个计算基能量扇区: |01>=HF基态组态, |10>=双激发组态, |00>=开壳层, |11>=三重态
    e_01 = 2.0 * h_gg + gggg + enuc
    e_10 = 2.0 * h_uu + uuuu + enuc
    e_00 = h_gg + h_uu + gguu + enuc
    e_11 = h_gg + h_uu + gguu - gugu + enuc

    g0 = 0.25 * (e_00 + e_01 + e_10 + e_11)
    g1 = 0.25 * (e_00 - e_01 + e_10 - e_11)
    g2 = 0.25 * (e_00 + e_01 - e_10 - e_11)
    g3 = 0.25 * (e_00 - e_01 - e_10 + e_11)
    g4 = 0.5 * gugu
    g5 = 0.5 * gugu

    avg = 0.5 * (e_01 + e_10)
    diff = 0.5 * (e_10 - e_01)
    exact_fci = avg - math.sqrt(diff * diff + gugu * gugu)

    return {
        "bond_length_angstrom": float(bond_length_angstrom),
        "coefficients": {"I": g0, "Z0": g1, "Z1": g2, "Z0Z1": g3, "X0X1": g4, "Y0Y1": g5},
        "hartree_fock_energy": e_01,
        "exact_fci_energy": exact_fci,
    }


def _evaluate_h2_ansatz(theta: float, coeffs: Dict[str, float]) -> float:
    """
    构建粒子数守恒 UCCSD 等价变分拟设线路 (Particle-Conserving Ansatz):
      |00> --X(0)--> |01> (HF 参考态) --Ry(theta, 1)--> --CNOT(1, 0)--> cos(theta/2)|01> + sin(theta/2)|10>
    并在量子态矢模拟器上测量各泡利串期望值加权求和。
    """
    qc = QuantumCircuit(2, name="vqe_h2_ansatz")
    qc.x(0).ry(theta, 1).cx(1, 0)
    res = StatevectorSimulator.run(qc)
    energy = (
        coeffs["I"]
        + coeffs["Z0"] * res.expect_pauli({0: "Z"})
        + coeffs["Z1"] * res.expect_pauli({1: "Z"})
        + coeffs["Z0Z1"] * res.expect_pauli({0: "Z", 1: "Z"})
        + coeffs["X0X1"] * res.expect_pauli({0: "X", 1: "X"})
        + coeffs["Y0Y1"] * res.expect_pauli({0: "Y", 1: "Y"})
    )
    return energy


def run_vqe_h2(
    bond_length_angstrom: float = 0.74,
    max_steps: int = 35,
    learning_rate: float = 0.8,
) -> Dict[str, object]:
    """
    使用真实量子硬件兼容的 **参数平移法则 (Parameter-Shift Rule)** 进行变分优化，
    求解指定核间距下 H2 氢分子的基态能量，验证化学精度 (< 1.6 mHa = 0.0016 Hartree)！
    """
    ham = h2_hamiltonian_sto3g(bond_length_angstrom)
    coeffs = ham["coefficients"]
    theta = 0.0  # 从 theta=0 即经典 Hartree-Fock 近似态出发
    trajectory: List[Dict[str, float]] = []

    for step in range(max_steps):
        e_curr = _evaluate_h2_ansatz(theta, coeffs)
        trajectory.append({"step": step, "theta": theta, "energy": e_curr})
        # Parameter-Shift Rule 精确量子梯度: dE/dtheta = [E(theta + pi/2) - E(theta - pi/2)] / 2
        e_plus = _evaluate_h2_ansatz(theta + math.pi / 2.0, coeffs)
        e_minus = _evaluate_h2_ansatz(theta - math.pi / 2.0, coeffs)
        grad = 0.5 * (e_plus - e_minus)
        if abs(grad) < 1e-7:
            break
        theta -= learning_rate * grad

    final_e = _evaluate_h2_ansatz(theta, coeffs)
    exact_e = float(ham["exact_fci_energy"])
    abs_err = abs(final_e - exact_e)

    return {
        "bond_length_angstrom": bond_length_angstrom,
        "hartree_fock_energy": ham["hartree_fock_energy"],
        "vqe_ground_energy": final_e,
        "exact_fci_energy": exact_e,
        "chemical_accuracy_achieved": abs_err < 0.0016,
        "energy_error_hartree": abs_err,
        "optimal_theta": theta,
        "optimization_trajectory": trajectory,
    }


# ==============================================================================
# 4. QAOA 量子近似优化算法求解图最大割 (Max-Cut Combinatorial Optimization)
# ==============================================================================

def build_qaoa_maxcut_circuit(
    num_nodes: int,
    edges: Sequence[Tuple[int, int]],
    gammas: Sequence[float],
    betas: Sequence[float],
) -> QuantumCircuit:
    r"""
    构建 p 层 QAOA 最大割量子线路:
      |psi(gamma, beta)> = prod_{l=1}^p [exp(-i * beta_l * sum_i X_i) * exp(-i * gamma_l * sum_{(u,v)} Z_u Z_v / 2)] |+>^{\otimes n}
    """
    qc = QuantumCircuit(num_nodes, name="qaoa_maxcut")
    for q in range(num_nodes):
        qc.h(q)

    for gamma, beta in zip(gammas, betas):
        # Cost Hamiltonian U_C(gamma): 每条边施加 exp(-i * gamma/2 * Z_u Z_v) = CX(u,v) -> Rz(gamma, v) -> CX(u,v)
        for u, v in edges:
            qc.cx(u, v).rz(gamma, v).cx(u, v)
        # Mixer Hamiltonian U_B(beta): 每个节点施加 Rx(2 * beta)
        for q in range(num_nodes):
            qc.rx(2.0 * beta, q)

    return qc


def cut_value_of_bitstring(bitstr: str, edges: Sequence[Tuple[int, int]]) -> int:
    """计算某一划分比特串切开的边数（注意 bitstr 最右字符对应节点 q[0]）."""
    n = len(bitstr)
    cuts = 0
    for u, v in edges:
        bu = bitstr[n - 1 - u]
        bv = bitstr[n - 1 - v]
        if bu != bv:
            cuts += 1
    return cuts


def run_qaoa_maxcut(
    num_nodes: int = 4,
    edges: Sequence[Tuple[int, int]] = ((0, 1), (1, 2), (2, 3), (3, 0)),
    layers: int = 1,
    grid_resolution: int = 15,
) -> Dict[str, object]:
    """
    运行 QAOA 求解无向图最大割问题，自动执行参数网格热力图搜索 + 坐标精细调优，
    并与经典精确最优割集进行近似比 (Approximation Ratio) 对标。
    """
    # 经典精确最优解基准
    max_classical_cut = 0
    optimal_bitstrings: List[str] = []
    for idx in range(1 << num_nodes):
        b = format(idx, f"0{num_nodes}b")
        c = cut_value_of_bitstring(b, edges)
        if c > max_classical_cut:
            max_classical_cut = c
            optimal_bitstrings = [b]
        elif c == max_classical_cut:
            optimal_bitstrings.append(b)

    def expected_cut(gammas: Sequence[float], betas: Sequence[float]) -> Tuple[float, Dict[str, float]]:
        qc = build_qaoa_maxcut_circuit(num_nodes, edges, gammas, betas)
        probs = StatevectorSimulator.run(qc).probabilities()
        exp_c = sum(p * cut_value_of_bitstring(b, edges) for b, p in probs.items())
        return exp_c, probs

    # 先在第一层空间扫描 (gamma, beta) 能量景观，寻找全局高期望区域
    best_gamma = 0.5
    best_beta = 0.4
    best_val = -1.0
    landscape: List[List[float]] = []

    for gi in range(grid_resolution):
        gamma = math.pi * (gi + 0.5) / grid_resolution
        row: List[float] = []
        for bi in range(grid_resolution):
            beta = (math.pi / 2.0) * (bi + 0.5) / grid_resolution
            val, _ = expected_cut([gamma] * layers, [beta] * layers)
            row.append(val)
            if val > best_val:
                best_val = val
                best_gamma, best_beta = gamma, beta
        landscape.append(row)

    # 在最优点附近使用坐标搜索微调多层参数
    gammas = [best_gamma * (0.8 + 0.4 * l / max(1, layers - 1)) if layers > 1 else best_gamma for l in range(layers)]
    betas = [best_beta * (1.2 - 0.4 * l / max(1, layers - 1)) if layers > 1 else best_beta for l in range(layers)]
    step_size = 0.15
    for _ in range(12):
        for idx in range(layers):
            for arr in (gammas, betas):
                orig = arr[idx]
                for delta in (-step_size, step_size):
                    arr[idx] = orig + delta
                    val, _ = expected_cut(gammas, betas)
                    if val > best_val:
                        best_val = val
                        orig = arr[idx]
                    else:
                        arr[idx] = orig
        step_size *= 0.65

    final_exp_cut, final_probs = expected_cut(gammas, betas)
    top_bitstring = max(final_probs.items(), key=lambda kv: kv[1])[0]

    return {
        "num_nodes": num_nodes,
        "edges": list(edges),
        "layers": layers,
        "exact_max_cut": max_classical_cut,
        "optimal_bitstrings": optimal_bitstrings,
        "qaoa_expected_cut": final_exp_cut,
        "approximation_ratio": final_exp_cut / max(1, max_classical_cut),
        "most_probable_partition": top_bitstring,
        "optimal_gammas": gammas,
        "optimal_betas": betas,
        "probabilities": final_probs,
        "landscape": landscape,
    }


# ==============================================================================
# 5. QML 变分量子机器学习分类器 (Data Re-uploading Variational Quantum Classifier)
# ==============================================================================

class VariationalQuantumClassifier:
    """
    基于数据重上传 (Data Re-uploading, Pérez-Salinas et al. Quantum 2020) 的 2 比特变分量子分类器。
    能够直接在希尔伯特空间构造高阶傅里叶非线性决策边界（如异或 XOR、同心圆环问题）。
    """

    def __init__(self, num_layers: int = 2) -> None:
        self.num_layers = num_layers
        # 每层 4 个可训练变分角 [ry_0, rz_0, ry_1, rz_1] + 末尾输出层 2 个旋转角
        self.weights: List[float] = [0.55 * math.sin(i + 1.2) for i in range(4 * num_layers + 2)]
        self.bias: float = 0.0

    def build_circuit(self, x1: float, x2: float, weights: Optional[Sequence[float]] = None) -> QuantumCircuit:
        w = weights if weights is not None else self.weights
        qc = QuantumCircuit(2, name="qml_vqc")
        qc.h(0).h(1)
        for l in range(self.num_layers):
            # IQP / 角度重上传特征映射（包含单特征旋转与双比特 ZZ 特征交互项）
            qc.rz(x1 * math.pi, 0).rz(x2 * math.pi, 1)
            qc.cx(0, 1).rz(x1 * x2 * math.pi, 1).cx(0, 1)
            # 可训练变分纠缠层 (Trainable Ansatz)
            base = 4 * l
            qc.ry(w[base], 0).rz(w[base + 1], 0)
            qc.ry(w[base + 2], 1).rz(w[base + 3], 1)
            qc.cz(0, 1)
        qc.ry(w[-2], 0).ry(w[-1], 1)
        return qc

    def predict_score(
        self,
        x1: float,
        x2: float,
        weights: Optional[Sequence[float]] = None,
        bias: Optional[float] = None,
    ) -> float:
        """输出量子测量期望值 <Z_0 Z_1> + bias."""
        qc = self.build_circuit(x1, x2, weights)
        b = self.bias if bias is None else bias
        return StatevectorSimulator.run(qc).expect_pauli({0: "Z", 1: "Z"}) + b

    def predict_label(self, x1: float, x2: float) -> int:
        return 1 if self.predict_score(x1, x2) >= 0.0 else -1

    def fit(
        self,
        samples: Sequence[Tuple[float, float, int]],
        epochs: int = 20,
        lr: float = 0.35,
    ) -> List[Dict[str, float]]:
        """使用参数平移法则 (Parameter-Shift Rule) 端到端训练量子分类器."""
        history: List[Dict[str, float]] = []
        n = len(samples)

        for epoch in range(epochs):
            preds = [self.predict_score(x1, x2) for x1, x2, _ in samples]
            loss = sum((p - y) ** 2 for p, (_, _, y) in zip(preds, samples)) / n
            acc = sum(1 for p, (_, _, y) in zip(preds, samples) if (1 if p >= 0 else -1) == y) / n
            history.append({"epoch": epoch, "loss": loss, "accuracy": acc})

            grads = [0.0] * len(self.weights)
            for p_idx in range(len(self.weights)):
                w_plus = list(self.weights)
                w_minus = list(self.weights)
                w_plus[p_idx] += math.pi / 2.0
                w_minus[p_idx] -= math.pi / 2.0

                g_acc = 0.0
                for idx, (x1, x2, y) in enumerate(samples):
                    s_plus = self.predict_score(x1, x2, w_plus)
                    s_minus = self.predict_score(x1, x2, w_minus)
                    ds_dw = 0.5 * (s_plus - s_minus)
                    g_acc += 2.0 * (preds[idx] - y) * ds_dw
                grads[p_idx] = g_acc / n

            bias_grad = sum(2.0 * (preds[idx] - y) for idx, (_, _, y) in enumerate(samples)) / n
            for p_idx in range(len(self.weights)):
                self.weights[p_idx] -= lr * grads[p_idx]
            self.bias -= 0.5 * lr * bias_grad

        return history
