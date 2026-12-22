"""
QuantumVista - OpenQASM 2.0 Compiler & Chip Topology Transpiler (量子编译器与芯片拓扑映射)
==========================================================================================

真实超导量子芯片（如 IBM Heavy-Hex、本源悟空超导阵列）上的物理比特并非两两全连接，
只有物理相邻的耦合谐振腔之间才能直接执行 CNOT / CZ 门。
本编译器实现了量子软件栈最核心的三大职责：
1. OpenQASM 2.0 标准中间表示双向互转 (AST Parsing & Codegen)
2. 冗余门消除与旋转角合并优化 (Peephole Gate Cancellation & Rz Fusion)
3. 基于最短路径搜索 (BFS Routing) 的芯片耦合拓扑自动 SWAP 路由与原生基门分解
"""

from __future__ import annotations

import ast
import math
import re
from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .statevector import GateOp, QuantumCircuit


@dataclass(frozen=True)
class ChipTopology:
    """超导/离子阱量子芯片耦合连接图 (Hardware Qubit Coupling Graph)."""

    name: str
    num_qubits: int
    edges: Tuple[Tuple[int, int], ...]
    description: str

    def is_connected(self, u: int, v: int) -> bool:
        return (u, v) in self.edges or (v, u) in self.edges

    def shortest_path(self, src: int, dst: int) -> List[int]:
        """使用 BFS 寻找芯片上两颗物理比特之间的最短耦合路径."""
        if src == dst:
            return [src]
        adj: Dict[int, List[int]] = {i: [] for i in range(self.num_qubits)}
        for u, v in self.edges:
            adj[u].append(v)
            adj[v].append(u)
        queue: deque[List[int]] = deque([[src]])
        visited: Set[int] = {src}
        while queue:
            path = queue.popleft()
            curr = path[-1]
            for nxt in sorted(adj[curr]):
                if nxt == dst:
                    return path + [nxt]
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(path + [nxt])
        raise ValueError(f"Topology {self.name} is disconnected between {src} and {dst}.")


# 预置主流真实量子芯片拓扑架构
TOPOLOGIES: Dict[str, ChipTopology] = {
    "ALL_TO_ALL_5Q": ChipTopology(
        name="ALL_TO_ALL_5Q",
        num_qubits=5,
        edges=tuple((i, j) for i in range(5) for j in range(i + 1, 5)),
        description="全连接理想拓扑（典型于离子阱量子计算机 IonQ / Quantinuum）",
    ),
    "LINEAR_5Q": ChipTopology(
        name="LINEAR_5Q",
        num_qubits=5,
        edges=((0, 1), (1, 2), (2, 3), (3, 4)),
        description="五比特一维线性链拓扑（早期超导实验芯片典型架构）",
    ),
    "RING_5Q": ChipTopology(
        name="RING_5Q",
        num_qubits=5,
        edges=((0, 1), (1, 2), (2, 3), (3, 4), (4, 0)),
        description="五比特环形耦合超导拓扑（首尾闭合减少最大路由距离）",
    ),
    "STAR_5Q": ChipTopology(
        name="STAR_5Q",
        num_qubits=5,
        edges=((0, 2), (1, 2), (2, 3), (2, 4)),
        description="五比特中心总线星型拓扑（q[2] 为中心耦合谐振腔枢纽，类似 IBM Vigo/Yorktown）",
    ),
    "HEAVY_HEX_7Q": ChipTopology(
        name="HEAVY_HEX_7Q",
        num_qubits=7,
        edges=((0, 1), (1, 2), (1, 3), (3, 5), (4, 5), (5, 6)),
        description="七比特工字型 Heavy-Hex 单元拓扑（抑制频率碰撞串扰的现代超导主流结构）",
    ),
}


def _eval_angle_expr(expr: str) -> float:
    """安全求值 OpenQASM 参数角度表达式，例如 'pi/2', '-3*pi/4', '0.785398'."""
    cleaned = expr.strip()
    if not cleaned:
        raise ValueError("Empty angle expression in QASM.")
    try:
        node = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid angle expression in QASM: {expr!r}") from exc

    def _eval(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return _eval(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id == "pi":
            return math.pi
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            val = _eval(n.operand)
            return val if isinstance(n.op, ast.UAdd) else -val
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = _eval(n.left), _eval(n.right)
            if isinstance(n.op, ast.Add):
                val = left + right
            elif isinstance(n.op, ast.Sub):
                val = left - right
            elif isinstance(n.op, ast.Mult):
                val = left * right
            else:
                if abs(right) < 1e-15:
                    raise ValueError(f"Division by zero in QASM angle expression: {expr!r}")
                val = left / right
            if not math.isfinite(val):
                raise ValueError(f"Non-finite QASM angle expression: {expr!r}")
            return val
        raise ValueError(f"Unsupported angle expression in QASM: {expr}")

    res = _eval(node)
    if not math.isfinite(res):
        raise ValueError(f"Non-finite QASM angle expression: {expr!r}")
    return res


def _format_angle(rad: float) -> str:
    """将弧度格式化为可读性极佳的 pi 分数或高精度浮点数."""
    for denom in (1, 2, 3, 4, 6, 8):
        for numer in range(-16, 17):
            if numer == 0:
                if abs(rad) < 1e-9:
                    return "0"
                continue
            target = numer * math.pi / denom
            if abs(rad - target) < 1e-7:
                sign = "-" if numer < 0 else ""
                an = abs(numer)
                num_part = "pi" if an == 1 else f"{an}*pi"
                return f"{sign}{num_part}" if denom == 1 else f"{sign}{num_part}/{denom}"
    return repr(float(rad))  # full precision: the exported program must run the same circuit


def to_qasm2(circuit: QuantumCircuit, include_measurements: bool = False) -> str:
    """将 QuantumCircuit 导出为标准 OpenQASM 2.0 代码（可直接粘贴到 IBM Quantum / 本源量子云运行）."""
    lines = [
        "OPENQASM 2.0;",
        'include "qelib1.inc";',
        f"qreg q[{circuit.num_qubits}];",
    ]
    if include_measurements:
        lines.append(f"creg c[{circuit.num_qubits}];")
    lines.append("")

    for op in circuit.ops:
        tag = op.label or op.name
        if op.controls and tag == op.name:  # unlabelled controlled gate, e.g. GateOp("rx", controls=(0,))
            tag = "c" * len(op.controls) + op.name
        if tag == "cswap" or (tag == "swap" and op.controls):
            tag = "cswap"
        params = f"({','.join(_format_angle(p) for p in op.params)})" if op.params else ""
        qubits = ",".join(f"q[{q}]" for q in (*op.controls, *op.targets))
        lines.append(f"{tag}{params} {qubits};")

    if include_measurements:
        lines.append("")
        for q in range(circuit.num_qubits):
            lines.append(f"measure q[{q}] -> c[{q}];")
    return "\n".join(lines)


def from_qasm2(qasm_source: str) -> QuantumCircuit:
    """解析标准 OpenQASM 2.0 代码并构建 QuantumCircuit 实例."""
    # 移除单行注释
    cleaned_lines: List[str] = []
    for raw_line in qasm_source.splitlines():
        line = raw_line.split("//", 1)[0].strip()
        if line:
            cleaned_lines.append(line)
    statements = [s.strip() for s in " ".join(cleaned_lines).split(";") if s.strip()]

    num_qubits: Optional[int] = None
    reg_name = "q"
    stmt_list: List[str] = []

    for stmt in statements:
        if stmt.upper().startswith("OPENQASM") or stmt.startswith("include") or stmt.startswith("creg"):
            continue
        if stmt.startswith("barrier") or stmt.startswith("measure"):
            continue
        m_qreg = re.match(r"^qreg\s+([a-zA-Z_]\w*)\[(\d+)\]$", stmt)
        if m_qreg:
            reg_name = m_qreg.group(1)
            num_qubits = int(m_qreg.group(2))
            continue
        stmt_list.append(stmt)

    if num_qubits is None:
        raise ValueError("Missing 'qreg q[N];' declaration in OpenQASM 2.0 source.")

    qc = QuantumCircuit(num_qubits, name="qasm_imported")
    instr_pattern = re.compile(r"^([a-zA-Z_]\w*)(?:\(([^)]*)\))?\s+(.+)$")
    arg_pattern = re.compile(rf"{re.escape(reg_name)}\[(\d+)\]")

    for stmt in stmt_list:
        m = instr_pattern.match(stmt)
        if not m:
            raise ValueError(f"Cannot parse QASM instruction: '{stmt}'")
        gate_name = m.group(1).lower()
        param_str = m.group(2)
        args_str = m.group(3)
        if param_str is not None:
            raw_parts = [p.strip() for p in param_str.split(",")]
            if not raw_parts or any(not p for p in raw_parts):
                raise ValueError(f"Empty gate parameter in QASM instruction: '{stmt}'")
            params = [_eval_angle_expr(p) for p in raw_parts]
        else:
            params = []
        qubits = [int(q_idx) for q_idx in arg_pattern.findall(args_str)]

        def _req(n_q: int, n_p: int = 0) -> None:
            if len(qubits) != n_q:
                raise ValueError(f"Gate '{gate_name}' requires {n_q} qubit(s), got {len(qubits)} in '{stmt}'.")
            if n_q > 1 and len(set(qubits)) != len(qubits):
                raise ValueError(f"Gate '{gate_name}' requires distinct qubit operands, got {qubits} in '{stmt}'.")
            if len(params) != n_p:
                raise ValueError(f"Gate '{gate_name}' requires {n_p} parameter(s), got {len(params)} in '{stmt}'.")

        if gate_name in ("id", "i"):
            _req(1, 0)
            qc.id(qubits[0])
        elif gate_name in ("h", "x", "y", "z", "s", "sdg", "t", "tdg", "sx"):
            _req(1, 0)
            getattr(qc, gate_name)(qubits[0])
        elif gate_name in ("rx", "ry", "rz"):
            _req(1, 1)
            getattr(qc, gate_name)(params[0], qubits[0])
        elif gate_name in ("p", "u1"):
            _req(1, 1)
            qc.p(params[0], qubits[0])
        elif gate_name in ("u3", "u"):
            _req(1, 3)
            qc.u3(params[0], params[1], params[2], qubits[0])
        elif gate_name == "cx":
            _req(2, 0)
            qc.cx(qubits[0], qubits[1])
        elif gate_name == "cy":
            _req(2, 0)
            qc.cy(qubits[0], qubits[1])
        elif gate_name == "cz":
            _req(2, 0)
            qc.cz(qubits[0], qubits[1])
        elif gate_name in ("cp", "cu1"):
            _req(2, 1)
            qc.cp(params[0], qubits[0], qubits[1])
        elif gate_name == "swap":
            _req(2, 0)
            qc.swap(qubits[0], qubits[1])
        elif gate_name == "ccx":
            _req(3, 0)
            qc.ccx(qubits[0], qubits[1], qubits[2])
        elif gate_name == "sxdg":
            _req(1, 0)
            qc.sxdg(qubits[0])
        elif gate_name == "u2":
            _req(1, 2)
            qc.u2(params[0], params[1], qubits[0])
        elif gate_name in ("crx", "cry", "crz"):
            _req(2, 1)
            getattr(qc, gate_name)(params[0], qubits[0], qubits[1])
        elif gate_name == "ch":
            _req(2, 0)
            qc.ch(qubits[0], qubits[1])
        elif gate_name == "cu3":
            _req(2, 3)
            qc.cu3(params[0], params[1], params[2], qubits[0], qubits[1])
        elif gate_name in ("rzz", "rxx", "ryy"):
            _req(2, 1)
            getattr(qc, gate_name)(params[0], qubits[0], qubits[1])
        elif gate_name == "iswap":
            _req(2, 0)
            qc.iswap(qubits[0], qubits[1])
        elif gate_name == "cswap":
            _req(3, 0)
            qc.cswap(qubits[0], qubits[1], qubits[2])
        else:
            raise ValueError(f"Unsupported gate '{gate_name}' in QASM parser.")

    return qc


def optimize_circuit(circuit: QuantumCircuit) -> QuantumCircuit:
    """
    窥孔优化器 (Peephole Circuit Optimizer):
    1. 消除相邻自逆门对: H-H, X-X, Y-Y, Z-Z, CX-CX, CZ-CZ, SWAP-SWAP
    2. 消除互逆门对: S-Sdg, T-Tdg
    3. 合并同一比特上连续的旋转门: Rz(a) + Rz(b) -> Rz(a+b), Rx, Ry 同理
    """
    inverse_pairs = {
        ("h", "h"),
        ("x", "x"),
        ("y", "y"),
        ("z", "z"),
        ("s", "sdg"),
        ("sdg", "s"),
        ("t", "tdg"),
        ("tdg", "t"),
        ("swap", "swap"),
    }
    ops = list(circuit.ops)
    changed = True
    while changed:
        changed = False
        new_ops: List[GateOp] = []
        i = 0
        while i < len(ops):
            curr = ops[i]
            if curr.name == "id" and not curr.controls:
                changed = True
                i += 1
                continue
            if i + 1 < len(ops):
                nxt = ops[i + 1]
                if curr.targets == nxt.targets and curr.controls == nxt.controls:
                    # 自逆或互逆门对抵消
                    if not curr.params and not nxt.params and (curr.name, nxt.name) in inverse_pairs:
                        changed = True
                        i += 2
                        continue
                    # 连续同轴旋转门角度融合
                    if not curr.controls and curr.name == nxt.name and curr.name in ("rx", "ry", "rz", "p"):
                        merged_angle = math.fmod(curr.params[0] + nxt.params[0], 4.0 * math.pi)
                        if abs(merged_angle) < 1e-9 or abs(abs(merged_angle) - 4.0 * math.pi) < 1e-9:
                            changed = True
                            i += 2
                            continue
                        new_ops.append(GateOp(curr.name, curr.targets, (), (merged_angle,)))
                        changed = True
                        i += 2
                        continue
            new_ops.append(curr)
            i += 1
        ops = new_ops

    opt = QuantumCircuit(circuit.num_qubits, name=f"{circuit.name}_opt")
    opt.ops = ops
    return opt


def _decompose_multi_qubit_ops(circuit: QuantumCircuit) -> QuantumCircuit:
    """将 Toffoli (CCX)、CY、CZ、SWAP 等高级门分解为基础单比特门 + CNOT 门."""
    out = QuantumCircuit(circuit.num_qubits, name=f"{circuit.name}_decomposed")
    for op in circuit.ops:
        tag = op.label or op.name
        if tag == "ccx":
            # 标准 6-CNOT Barenco / Nielsen & Chuang Toffoli 分解
            c1, c2 = op.controls
            t = op.targets[0]
            out.h(t)
            out.cx(c2, t).tdg(t)
            out.cx(c1, t).t(t)
            out.cx(c2, t).tdg(t)
            out.cx(c1, t).t(c2).t(t).h(t)
            out.cx(c1, c2).t(c1).tdg(c2).cx(c1, c2)
        elif tag == "cz":
            c, t = op.controls[0], op.targets[0]
            out.h(t).cx(c, t).h(t)
        elif tag == "cy":
            c, t = op.controls[0], op.targets[0]
            out.sdg(t).cx(c, t).s(t)
        elif tag == "cp":
            lam = op.params[0]
            c, t = op.controls[0], op.targets[0]
            out.p(lam / 2.0, c).cx(c, t).p(-lam / 2.0, t).cx(c, t).p(lam / 2.0, t)
        else:
            out.ops.append(op)
    return out


@dataclass
class TranspileReport:
    """芯片拓扑编译报告."""

    topology_name: str
    original_circuit: QuantumCircuit
    routed_circuit: QuantumCircuit
    inserted_swaps: int
    original_depth: int
    routed_depth: int
    final_logical_to_physical: Dict[int, int]


def transpile_to_topology(
    circuit: QuantumCircuit,
    topology: ChipTopology,
    restore_layout: bool = True,
) -> TranspileReport:
    """
    将任意逻辑量子线路编译映射到受限的物理芯片耦合拓扑上。
    若 restore_layout=True，则在末尾还原逻辑比特到初始物理比特的顺序，确保编译前后量子态矢 100% 等价！
    """
    if circuit.num_qubits > topology.num_qubits:
        raise ValueError(
            f"Circuit requires {circuit.num_qubits} qubits, but topology {topology.name} only has {topology.num_qubits}."
        )

    decomposed = _decompose_multi_qubit_ops(circuit)
    routed = QuantumCircuit(circuit.num_qubits, name=f"{circuit.name}_{topology.name}")

    # logical_to_phys[l] = p 表示逻辑比特 l 当前驻留在物理比特 p 上
    logical_to_phys = {q: q for q in range(circuit.num_qubits)}
    phys_to_logical = {q: q for q in range(circuit.num_qubits)}
    inserted_swaps = 0

    def apply_physical_swap(p1: int, p2: int) -> None:
        nonlocal inserted_swaps
        # 物理 SWAP 等价于 3 个相邻 CNOT
        routed.cx(p1, p2).cx(p2, p1).cx(p1, p2)
        l1 = phys_to_logical.get(p1)
        l2 = phys_to_logical.get(p2)
        if l1 is not None:
            logical_to_phys[l1] = p2
            phys_to_logical[p2] = l1
        else:
            phys_to_logical.pop(p2, None)
        if l2 is not None:
            logical_to_phys[l2] = p1
            phys_to_logical[p1] = l2
        else:
            phys_to_logical.pop(p1, None)
        inserted_swaps += 1

    for op in decomposed.ops:
        tag = op.label or op.name
        if tag == "swap":
            l1, l2 = op.targets
            p1, p2 = logical_to_phys[l1], logical_to_phys[l2]
            path = topology.shortest_path(p1, p2)
            # 沿最短路径将 l1 移动到 p2 旁并完成交换
            for idx in range(len(path) - 1):
                apply_physical_swap(path[idx], path[idx + 1])
            for idx in range(len(path) - 3, -1, -1):
                apply_physical_swap(path[idx], path[idx + 1])
        elif op.controls:
            lc, lt = op.controls[0], op.targets[0]
            pc, pt = logical_to_phys[lc], logical_to_phys[lt]
            if not topology.is_connected(pc, pt):
                path = topology.shortest_path(pc, pt)
                # 将控制比特沿芯片耦合边逐跳 SWAP 到目标比特相邻位置 (path[-2])
                for idx in range(len(path) - 2):
                    apply_physical_swap(path[idx], path[idx + 1])
                pc = logical_to_phys[lc]
                pt = logical_to_phys[lt]
            routed.ops.append(GateOp(op.name, (pt,), (pc,), op.params, op.label))
        else:
            pt = logical_to_phys[op.targets[0]]
            routed.ops.append(GateOp(op.name, (pt,), (), op.params, op.label))

    if restore_layout:
        for lq in range(circuit.num_qubits):
            while logical_to_phys[lq] != lq:
                curr_p = logical_to_phys[lq]
                path = topology.shortest_path(curr_p, lq)
                apply_physical_swap(path[0], path[1])

    optimized_routed = optimize_circuit(routed)
    return TranspileReport(
        topology_name=topology.name,
        original_circuit=circuit,
        routed_circuit=optimized_routed,
        inserted_swaps=inserted_swaps,
        original_depth=circuit.depth(),
        routed_depth=optimized_routed.depth(),
        final_logical_to_physical=dict(logical_to_phys),
    )
