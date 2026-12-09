"""
QuantumVista — Exact SU(2) ZYZ Euler Synthesis & Native {Rz, SX, X} Lowering
============================================================================

核心编译优化能力：
1. 同一量子比特上连续任意多个单比特门（如 H -> T -> Rx(0.4) -> S -> Ry(0.9)），
   无需逐个发射微波脉冲，而是先在编译器中相乘合并为单个 2x2 酉矩阵 U in U(2)！
2. 提取精确 ZYZ 欧拉角: U = e^{i*alpha} * Rz(beta) * Ry(gamma) * Rz(delta)。
3. 下沉为超导硬件原生门集 {rz, sx, x}:
   利用精确恒等式 Ry(gamma) = Rz(-pi/2) * SX * Rz(gamma - pi) * SX * Rz(5*pi/2) (忽略全局相位):
   - 任意单比特酉算子最多只需 **2 个物理微波脉冲 (SX)** + 3 个零耗时软件虚拟相位门 (Virtual-Z)！
   - 特殊角如 H 门自动简化为 **仅需 1 个物理 SX 脉冲**: Rz(pi/2) -> SX -> Rz(pi/2)！
"""

from __future__ import annotations

import cmath
import math
from typing import List, Sequence, Tuple

from ..statevector import GateOp, QuantumCircuit, gate_matrix_2x2

Mat2 = Tuple[Tuple[complex, complex], Tuple[complex, complex]]


def matmul_2x2(a: Mat2, b: Mat2) -> Mat2:
    return (
        (a[0][0] * b[0][0] + a[0][1] * b[1][0], a[0][0] * b[0][1] + a[0][1] * b[1][1]),
        (a[1][0] * b[0][0] + a[1][1] * b[1][0], a[1][0] * b[0][1] + a[1][1] * b[1][1]),
    )


def _wrap_angle(rad: float) -> float:
    """将角度归一化至 (-pi, pi]."""
    val = math.fmod(rad + math.pi, 2.0 * math.pi)
    if val <= 0.0:
        val += 2.0 * math.pi
    return val - math.pi


def zyz_decomposition(u: Mat2) -> Tuple[float, float, float, float]:
    """
    对任意 2x2 酉矩阵 U 进行精确 ZYZ 欧拉角分解:
      U = exp(i * global_phase) * Rz(beta) * Ry(gamma) * Rz(delta)
    注意算符作用顺序（矩阵从右向左作用到态矢，即线路先后顺序为 Rz(delta) -> Ry(gamma) -> Rz(beta)）！
    """
    det = u[0][0] * u[1][1] - u[0][1] * u[1][0]
    global_phase = 0.5 * cmath.phase(det)
    phase_corr = cmath.exp(-1j * global_phase)

    # 归一化入 SU(2): V = [[v00, v01], [v10, v11]], det(V) = +1
    v00 = u[0][0] * phase_corr
    v01 = u[0][1] * phase_corr
    v10 = u[1][0] * phase_corr
    v11 = u[1][1] * phase_corr

    # V = [[e^{-i(b+d)/2} cos(g/2), -e^{-i(b-d)/2} sin(g/2)],
    #      [e^{ i(b-d)/2} sin(g/2),  e^{ i(b+d)/2} cos(g/2)]]
    cos_half = min(1.0, max(0.0, abs(v00)))
    sin_half = min(1.0, max(0.0, abs(v10)))
    gamma = 2.0 * math.atan2(sin_half, cos_half)

    if sin_half < 1e-9:
        # gamma ≈ 0: V ≈ Rz(beta + delta)
        beta_plus_delta = 2.0 * cmath.phase(v11)
        return (global_phase, _wrap_angle(beta_plus_delta), 0.0, 0.0)

    if cos_half < 1e-9:
        # gamma ≈ pi: v10 = e^{i(b-d)/2}
        beta_minus_delta = 2.0 * cmath.phase(v10)
        return (global_phase, _wrap_angle(beta_minus_delta), math.pi, 0.0)

    sum_half = cmath.phase(v11)     # (beta + delta) / 2
    diff_half = cmath.phase(v10)    # (beta - delta) / 2
    beta = sum_half + diff_half
    delta = sum_half - diff_half
    return (global_phase, _wrap_angle(beta), gamma, _wrap_angle(delta))


def synthesize_1q_to_native(u: Mat2, qubit: int) -> List[GateOp]:
    """
    将单个 2x2 酉矩阵下沉合成为超导原生基门序列 {rz, sx, x}（线路执行顺序从前到后）。
    已通过矩阵精确验证:
      - gamma ≈ 0      -> [Rz(beta + delta)]
      - gamma ≈ pi     -> [Rz(delta), X, Rz(-beta)] ? 验证:
        Rz(b) * Ry(pi) * Rz(d) 中 Ry(pi) = -i Y = X * Rz(pi) (差全局相位):
        直接用精确通式并特殊优化 gamma ≈ pi/2 (单 SX 脉冲)!
    """
    _, beta, gamma, delta = zyz_decomposition(u)
    ops: List[GateOp] = []

    def emit_rz(ang: float) -> None:
        w = _wrap_angle(ang)
        if abs(w) > 1e-8:
            ops.append(GateOp("rz", (qubit,), (), (w,)))

    if abs(gamma) < 1e-8:
        emit_rz(beta + delta)
        return ops

    if abs(gamma - math.pi) < 1e-8:
        # Ry(pi) = [[0, -1], [1, 0]] = Rz(-pi/2) * X * Rz(pi/2) (差全局相位 -i)
        # 验证: Rz(-pi/2) X Rz(pi/2) = diag(e^{i pi/4}, e^{-i pi/4}) [[0,1],[1,0]] diag(e^{-i pi/4}, e^{i pi/4})
        #     = [[0, e^{i pi/2}], [e^{-i pi/2}, 0]] = [[0, i], [-i, 0]] = -i * [[0, -1], [1, 0]] = -i Ry(pi) !
        emit_rz(delta + 0.5 * math.pi)
        ops.append(GateOp("x", (qubit,)))
        emit_rz(beta - 0.5 * math.pi)
        return ops

    if abs(gamma - 0.5 * math.pi) < 1e-8:
        # 单脉冲特例: Ry(pi/2) = e^{-i pi/4} * Rz(+pi/2) * SX * Rz(-pi/2)
        # 线路时间顺序 (从右向左矩阵作用): Rz(delta - pi/2) -> SX -> Rz(beta + pi/2)
        emit_rz(delta - 0.5 * math.pi)
        ops.append(GateOp("sx", (qubit,)))
        emit_rz(beta + 0.5 * math.pi)
        return ops

    # 任意角度通用双 SX 脉冲恒等式:
    # Ry(gamma) = Rz(-pi/2) * Rx(pi/2) * Rz(pi - gamma) * Rx(pi/2) * Rz(-pi/2) ? 让我们精确核验:
    # 已知 Rx(pi/2) * Rz(phi) * Rx(pi/2):
    # Rx(pi/2) = 1/sqrt(2) [[1, -i], [-i, 1]]
    # 乘积 (0,0) 元 = 0.5 * (e^{-i phi/2} - e^{i phi/2}) = -i sin(phi/2)
    # 若取 phi = pi - gamma: sin((pi - gamma)/2) = cos(gamma/2)！
    # 乘积 (1,0) 元 = 0.5 * (-i e^{-i phi/2} - i e^{i phi/2}) = -i cos(phi/2) = -i sin(gamma/2)！
    # 乘积 (0,1) 元 = -i sin(gamma/2), (1,1) 元 = +i cos(gamma/2)！
    # 提取全局因子 (-i): 内部矩阵为 [[cos(g/2), sin(g/2)], [sin(g/2), -cos(g/2)]]！
    # 再左乘 Rz(pi/2)? 算一下 Rz(a) [[c, s], [s, -c]] Rz(b):
    #   = [[e^{-i(a+b)/2} c, e^{-i(a-b)/2} s], [e^{i(a-b)/2} s, -e^{i(a+b)/2} c]]
    # 要等于 Ry(g) = [[c, -s], [s, c]]（乘全局相位 e^{i pi/2} = i 即 [[i c, -i s], [i s, i c]]）:
    #   e^{-i(a+b)/2} = i = e^{i pi/2}  => -(a+b)/2 = pi/2 => a + b = -pi
    #   -e^{i(a+b)/2} = -e^{-i pi/2} = i (自动满足!!)
    #   e^{i(a-b)/2} = i = e^{i pi/2}   => (a-b)/2 = pi/2  => a - b = +pi
    #   e^{-i(a-b)/2} = e^{-i pi/2} = -i (自动满足!!)
    # 解得 a = 0, b = -pi！即:
    #   Ry(gamma) = (全局相位) * SX * Rz(pi - gamma) * SX * Rz(-pi)！
    # 太漂亮了！连左边的 Rz 都不需要（a = 0）！线路时间顺序为:
    #   Rz(delta - pi) -> SX -> Rz(pi - gamma) -> SX -> Rz(beta)！
    emit_rz(delta - math.pi)
    ops.append(GateOp("sx", (qubit,)))
    emit_rz(math.pi - gamma)
    ops.append(GateOp("sx", (qubit,)))
    emit_rz(beta)
    return ops


def fuse_and_lower_1q_runs(circuit: QuantumCircuit) -> QuantumCircuit:
    """
    扫描整条量子线路，将每根量子导线上相邻的所有单比特门相乘融合为一个 2x2 矩阵，
    再一次性合成为最短的超导原生 {rz, sx, x} 脉冲门序列！
    """
    n = circuit.num_qubits
    ident: Mat2 = ((1.0 + 0j, 0j), (0j, 1.0 + 0j))
    buffers: List[Mat2] = [ident for _ in range(n)]
    has_buf: List[bool] = [False] * n
    out = QuantumCircuit(n, name=f"{circuit.name}_native")

    def flush_qubit(q: int) -> None:
        if has_buf[q]:
            out.ops.extend(synthesize_1q_to_native(buffers[q], q))
            buffers[q] = ident
            has_buf[q] = False

    for op in circuit.ops:
        if not op.controls and len(op.targets) == 1 and op.name.lower() != "swap":
            q = op.targets[0]
            m = gate_matrix_2x2(op.name, op.params)
            # 新门左乘已有缓冲矩阵: M_new * M_accum
            buffers[q] = matmul_2x2(m, buffers[q])
            has_buf[q] = True
        else:
            for q in list(op.controls) + list(op.targets):
                flush_qubit(q)
            out.ops.append(op)

    for q in range(n):
        flush_qubit(q)

    return out
