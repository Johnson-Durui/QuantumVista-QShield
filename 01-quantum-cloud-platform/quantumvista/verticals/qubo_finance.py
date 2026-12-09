"""
QuantumVista — QUBO-to-Ising Compiler & Markowitz Quantitative Portfolio CVaR-QAOA
==================================================================================

金融量化与运筹学是当前 NISQ 量子优化商业合同最多的落地场景（如摩根大通、建信金科、玻色量子合作场景）。
本模块提供从商业问题建模 -> QUBO 矩阵构建 -> Ising 自旋哈密顿量编译 -> CVaR-QAOA 变分求解的完整工业链路：

马科维茨投资组合优化目标函数 (Markowitz Binary Asset Selection):
  min_{x in {0,1}^n}  q * x^T Sigma x  -  mu^T x  +  penalty * (sum_i x_i - budget)^2
其中:
- x_i = 1 表示入选第 i 只资产，x_i = 0 表示不入选；
- mu_i 为预期年化收益率，Sigma_{ij} 为收益率协方差风险矩阵；
- budget 为目标持仓资产支数约束；
- 通过精确变量代换 x_i = (1 - Z_i) / 2 自动编译为量子 Ising 哈密顿量 H_C = offset + sum h_i Z_i + sum_{i<j} J_{ij} Z_i Z_j！
"""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

from ..statevector import QuantumCircuit, StatevectorSimulator


def qubo_to_ising(
    qubo_matrix: Sequence[Sequence[float]],
    linear_bias: Sequence[float],
    constant_offset: float = 0.0,
) -> Dict[str, object]:
    """
    将通用二次无约束二元优化问题 E(x) = const + sum_i c_i x_i + sum_{i,j} Q_{ij} x_i x_j (x_i in {0,1})
    精确编译为量子自旋 Ising 哈密顿量 (Z_i in {+1, -1}, x_i = (1 - Z_i)/2):
      H_Ising = offset + sum_i h_i Z_i + sum_{i < j} J_{ij} Z_i Z_j
    """
    n = len(linear_bias)
    offset = float(constant_offset)
    h = [0.0] * n
    j_couplings: Dict[Tuple[int, int], float] = {}

    # 合并对角项 Q_{ii} x_i^2 = Q_{ii} x_i 到一次项
    c_eff = [float(linear_bias[i]) + float(qubo_matrix[i][i]) for i in range(n)]
    for i in range(n):
        offset += 0.5 * c_eff[i]
        h[i] -= 0.5 * c_eff[i]

    for i in range(n):
        for j in range(i + 1, n):
            q_sym = float(qubo_matrix[i][j]) + float(qubo_matrix[j][i])
            if abs(q_sym) < 1e-12:
                continue
            # q_sym * (1 - Z_i)/2 * (1 - Z_j)/2 = (q_sym / 4) * (1 - Z_i - Z_j + Z_i Z_j)
            offset += 0.25 * q_sym
            h[i] -= 0.25 * q_sym
            h[j] -= 0.25 * q_sym
            j_couplings[(i, j)] = 0.25 * q_sym

    return {
        "num_qubits": n,
        "offset": offset,
        "h": h,
        "J": j_couplings,
    }


def evaluate_ising_bitstring(bitstr: str, ising: Dict[str, object]) -> float:
    """计算特定测量比特串 |q_{n-1}...q_0> 对应的 Ising 目标能量."""
    n = int(ising["num_qubits"])
    e = float(ising["offset"])
    h: List[float] = ising["h"]  # type: ignore[assignment]
    j_map: Dict[Tuple[int, int], float] = ising["J"]  # type: ignore[assignment]

    z = [1.0 if bitstr[n - 1 - i] == "0" else -1.0 for i in range(n)]
    for i in range(n):
        e += h[i] * z[i]
    for (u, v), j_val in j_map.items():
        e += j_val * z[u] * z[v]
    return e


def build_ising_qaoa_circuit(
    ising: Dict[str, object],
    gammas: Sequence[float],
    betas: Sequence[float],
) -> QuantumCircuit:
    """构建通用 Ising 哈密顿量 p 层 QAOA 演化线路."""
    n = int(ising["num_qubits"])
    h: List[float] = ising["h"]  # type: ignore[assignment]
    j_map: Dict[Tuple[int, int], float] = ising["J"]  # type: ignore[assignment]

    qc = QuantumCircuit(n, name="ising_cvar_qaoa")
    for q in range(n):
        qc.h(q)

    for gamma, beta in zip(gammas, betas):
        # 单体纵场项 exp(-i * gamma * h_i * Z_i) = Rz(2 * gamma * h_i)
        for i, hi in enumerate(h):
            if abs(hi) > 1e-10:
                qc.rz(2.0 * gamma * hi, i)
        # 双体耦合项 exp(-i * gamma * J_{ij} * Z_i Z_j)
        for (u, v), j_val in j_map.items():
            qc.cx(u, v).rz(2.0 * gamma * j_val, v).cx(u, v)
        # 横场混合器 exp(-i * beta * sum X_i) = Rx(2 * beta)
        for q in range(n):
            qc.rx(2.0 * beta, q)

    return qc


def cvar_energy(probs: Dict[str, float], energies: Dict[str, float], alpha: float = 0.25) -> float:
    """
    计算条件风险价值目标函数 CVaR_alpha (Barkoutsos et al., Quantum 2020):
    不只对全部采样求均值，而是仅对能量最低的前 alpha 分位尾部概率求加权期望，使变分优化收敛速度提升数倍！
    """
    ordered = sorted(probs.items(), key=lambda kv: energies[kv[0]])
    accum_p = 0.0
    weighted_e = 0.0
    for bitstr, p in ordered:
        if p <= 0.0:
            continue
        take = min(p, alpha - accum_p)
        weighted_e += take * energies[bitstr]
        accum_p += take
        if accum_p >= alpha - 1e-12:
            break
    return weighted_e / max(1e-12, accum_p)


DEFAULT_ASSETS = [
    {"ticker": "Q-CHIP", "name": "超导量子芯片龙头", "expected_return": 0.24},
    {"ticker": "Q-COMM", "name": "量子干线保密通信", "expected_return": 0.16},
    {"ticker": "AI-INFRA", "name": "智算中心算力底座", "expected_return": 0.21},
    {"ticker": "BIO-SIM", "name": "量子生物制药研发", "expected_return": 0.19},
    {"ticker": "CLEAN-GRID", "name": "特高压柔性电网", "expected_return": 0.12},
]

DEFAULT_COV = [
    [0.062, 0.018, 0.031, 0.015, 0.004],
    [0.018, 0.028, 0.010, 0.008, 0.006],
    [0.031, 0.010, 0.054, 0.019, 0.005],
    [0.015, 0.008, 0.019, 0.045, 0.003],
    [0.004, 0.006, 0.005, 0.003, 0.016],
]


def solve_portfolio_optimization_qaoa(
    expected_returns: Sequence[float] = (0.24, 0.16, 0.21, 0.19, 0.12),
    covariance: Sequence[Sequence[float]] = DEFAULT_COV,
    risk_aversion: float = 0.65,
    budget: int = 3,
    penalty: float = 1.2,
    cvar_alpha: float = 0.30,
) -> Dict[str, object]:
    """求解马科维茨二元资产配置 QUBO 问题并与经典全局精确遍历解对标."""
    n = len(expected_returns)
    # 展开惩罚项 penalty * (sum x_i - B)^2 = penalty * (sum x_i^2 + 2 sum_{i<j} x_i x_j - 2B sum x_i + B^2)
    q_mat = [[0.0] * n for _ in range(n)]
    lin = [0.0] * n
    const = penalty * (budget ** 2)

    for i in range(n):
        lin[i] = -float(expected_returns[i]) + penalty * (1.0 - 2.0 * budget)
        for j in range(n):
            q_mat[i][j] += risk_aversion * float(covariance[i][j])
            if i != j:
                q_mat[i][j] += penalty  # 2*penalty 均摊到上下三角 (i,j) 与 (j,i)

    ising = qubo_to_ising(q_mat, lin, constant_offset=const)

    all_energies: Dict[str, float] = {}
    feasible_best_bitstr = ""
    feasible_best_energy = float("inf")
    for idx in range(1 << n):
        b = format(idx, f"0{n}b")
        e = evaluate_ising_bitstring(b, ising)
        all_energies[b] = e
        if b.count("1") == budget and e < feasible_best_energy:
            feasible_best_energy = e
            feasible_best_bitstr = b

    # 网格预热 + 坐标搜索优化 2 层 CVaR-QAOA
    best_params = [0.5, 0.8, 0.4, 0.25]  # [gamma1, gamma2, beta1, beta2]
    best_obj = float("inf")

    for g in (0.35, 0.75, 1.15, 1.55):
        for b_ang in (0.25, 0.55, 0.85):
            qc = build_ising_qaoa_circuit(ising, [g, 1.2 * g], [b_ang, 0.7 * b_ang])
            probs = StatevectorSimulator.run(qc).probabilities()
            obj = cvar_energy(probs, all_energies, alpha=cvar_alpha)
            if obj < best_obj:
                best_obj = obj
                best_params = [g, 1.2 * g, b_ang, 0.7 * b_ang]

    step = 0.14
    for _ in range(8):
        for idx in range(4):
            orig = best_params[idx]
            for delta in (-step, step):
                best_params[idx] = orig + delta
                qc = build_ising_qaoa_circuit(ising, best_params[:2], best_params[2:])
                probs = StatevectorSimulator.run(qc).probabilities()
                obj = cvar_energy(probs, all_energies, alpha=cvar_alpha)
                if obj < best_obj:
                    best_obj = obj
                    orig = best_params[idx]
                else:
                    best_params[idx] = orig
        step *= 0.65

    final_qc = build_ising_qaoa_circuit(ising, best_params[:2], best_params[2:])
    final_probs = StatevectorSimulator.run(final_qc).probabilities()

    # 按采样概率降序筛选满足预算约束的最优组合及全分布 Top-5
    top_candidates = sorted(final_probs.items(), key=lambda kv: kv[1], reverse=True)[:6]
    feasible_probs = {k: v for k, v in final_probs.items() if k.count("1") == budget}
    quantum_pick = max(feasible_probs.items(), key=lambda kv: kv[1])[0]

    selected_indices = [i for i in range(n) if quantum_pick[n - 1 - i] == "1"]
    port_return = sum(expected_returns[i] for i in selected_indices) / max(1, budget)
    port_variance = sum(
        covariance[i][j] for i in selected_indices for j in selected_indices
    ) / max(1, budget * budget)

    return {
        "num_assets": n,
        "budget": budget,
        "exact_optimal_bitstring": feasible_best_bitstr,
        "exact_optimal_energy": round(feasible_best_energy, 5),
        "quantum_top_feasible_bitstring": quantum_pick,
        "quantum_pick_matches_exact": (quantum_pick == feasible_best_bitstr),
        "selected_asset_indices": selected_indices,
        "portfolio_expected_return": round(port_return, 4),
        "portfolio_volatility": round(math.sqrt(max(0.0, port_variance)), 4),
        "cvar_objective": round(best_obj, 5),
        "top_sampled_states": [
            {"bitstring": b, "probability": round(p, 4), "energy": round(all_energies[b], 4)}
            for b, p in top_candidates
        ],
    }
