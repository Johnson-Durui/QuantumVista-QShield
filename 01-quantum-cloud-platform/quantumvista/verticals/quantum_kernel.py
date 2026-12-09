"""
QuantumVista — Quantum Kernel Estimation (QKE) & Fidelity Kernel Classifier
===========================================================================

参考文献:
  Vojtěch Havlíček et al. (IBM Quantum), "Supervised learning with quantum-enhanced feature spaces",
  Nature 567, 209–212 (2019).

核心原理:
  利用高纠缠 IQP 量子特征映射将低维输入 x 嵌入 2^n 维希尔伯特空间 |Phi(x)> = U_Phi(x)|0>，
  直接在量子处理器上测量内积保真度核矩阵:
    K(x_i, x_j) = |<Phi(x_i) | Phi(x_j)>|^2 = |<0 | U_Phi^dagger(x_i) U_Phi(x_j) | 0>|^2
  随后通过正则化核岭/对偶支持向量求解器 (K + lambda*I) alpha = y 获得全局凸最优分类器（无贫瘠高原困扰！）
"""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

from ..statevector import QuantumCircuit, StatevectorSimulator, state_fidelity


def encode_iqp_feature_state(features: Sequence[float], num_qubits: int = 3, reps: int = 2) -> List[complex]:
    """构建 Havlíček Nature 2019 风格的多比特 ZZ 纠缠量子特征态 |Phi(x)>."""
    qc = QuantumCircuit(num_qubits, name="iqp_feature_map")
    d = len(features)
    for _ in range(reps):
        for q in range(num_qubits):
            qc.h(q)
            qc.rz(2.0 * float(features[q % d]), q)
        for q in range(num_qubits - 1):
            f_u = float(features[q % d])
            f_v = float(features[(q + 1) % d])
            angle = 2.0 * (math.pi - f_u) * (math.pi - f_v)
            qc.cx(q, q + 1).rz(angle, q + 1).cx(q, q + 1)
    return StatevectorSimulator.run(qc).statevector


def _solve_linear_system_gauss(a_mat: List[List[float]], b_vec: List[float]) -> List[float]:
    """纯 Python 列主元高斯消元求解线性方程组 A * x = b（零第三方库依赖）."""
    n = len(b_vec)
    aug = [a_mat[i][:] + [b_vec[i]] for i in range(n)]

    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        aug[col], aug[pivot] = aug[pivot], aug[col]
        diag = aug[col][col]
        if abs(diag) < 1e-12:
            diag = 1e-12
        for j in range(col, n + 1):
            aug[col][j] /= diag
        for r in range(n):
            if r != col:
                factor = aug[r][col]
                for j in range(col, n + 1):
                    aug[r][j] -= factor * aug[col][j]

    return [aug[i][n] for i in range(n)]


class QuantumKernelClassifier:
    """基于量子保真度核矩阵 K(x, x') = |<Phi(x)|Phi(x')>|^2 的量子核分类器."""

    def __init__(self, num_qubits: int = 3, reps: int = 2, reg_lambda: float = 0.08) -> None:
        self.num_qubits = num_qubits
        self.reps = reps
        self.reg_lambda = reg_lambda
        self._train_states: List[List[complex]] = []
        self._alphas: List[float] = []
        self.kernel_matrix: List[List[float]] = []

    def fit(self, x_train: Sequence[Sequence[float]], y_train: Sequence[int]) -> Dict[str, object]:
        n = len(x_train)
        self._train_states = [encode_iqp_feature_state(x, self.num_qubits, self.reps) for x in x_train]

        k_mat = [[0.0] * n for _ in range(n)]
        for i in range(n):
            k_mat[i][i] = 1.0
            for j in range(i + 1, n):
                k_val = state_fidelity(self._train_states[i], self._train_states[j])
                k_mat[i][j] = k_val
                k_mat[j][i] = k_val
        self.kernel_matrix = k_mat

        reg_k = [
            [k_mat[i][j] + (self.reg_lambda if i == j else 0.0) for j in range(n)]
            for i in range(n)
        ]
        self._alphas = _solve_linear_system_gauss(reg_k, [float(y) for y in y_train])

        preds = [1 if sum(k_mat[i][j] * self._alphas[j] for j in range(n)) >= 0.0 else -1 for i in range(n)]
        acc = sum(1 for p, y in zip(preds, y_train) if p == y) / max(1, n)
        return {
            "num_samples": n,
            "num_qubits": self.num_qubits,
            "train_accuracy": round(acc, 4),
            "kernel_matrix": [[round(v, 4) for v in row] for row in k_mat],
        }

    def predict(self, x_test: Sequence[Sequence[float]]) -> List[int]:
        out: List[int] = []
        for x in x_test:
            psi = encode_iqp_feature_state(x, self.num_qubits, self.reps)
            score = sum(
                alpha * state_fidelity(psi, st_i)
                for alpha, st_i in zip(self._alphas, self._train_states)
            )
            out.append(1 if score >= 0.0 else -1)
        return out
