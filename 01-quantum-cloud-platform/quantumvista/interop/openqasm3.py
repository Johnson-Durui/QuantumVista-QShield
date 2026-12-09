"""
QuantumVista Cloud v4.0 — OpenQASM 3.0 Dynamic Circuit Parser & Feed-Forward Simulator
======================================================================================

Full-featured OpenQASM 3.0 dynamic circuit parser, transpiler, and trajectory simulator:
1. Standard headers & registers: `OPENQASM 3.0;`, `include "stdgates.inc";`, `qubit[n] q;`, `bit[n] c;`
2. Exact Euler U3(theta, phi, lam) -> Rz(lam) Ry(theta) Rz(phi) decomposition (+ u2, u1, p, sx, sxdg)
3. Mid-circuit projective measurement: `c[0] = measure q[0];` and `reset q[0];`
4. Full classical control flow:
   - Single-bit & multi-bit register conditions: `if (c[0] == 1)`, `if (c[0] != 0)`, `if (c == 3)`
   - Full `if (...) { ... } else { ... }` branching
   - Static `for int i in [a:b] { ... }` and `for int i in [a:step:b] { ... }` loop unrolling
5. Custom gate definitions: `gate bell a, b { h a; cx a, b; }` with parameter substitution
6. Timing delays: `delay[40ns] q[0];` with optional idle T1/T2 decoherence modeling
"""

from __future__ import annotations

import ast
import math
import random
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..statevector import GateOp, QuantumCircuit, gate_matrix_2x2


def _safe_eval_angle(expr: str, env: Optional[Dict[str, float]] = None) -> float:
    """Safely evaluate OpenQASM arithmetic expressions with pi, e, tau, and bound variables."""
    cleaned = expr.strip()
    if not cleaned:
        raise ValueError("Empty angle expression in OpenQASM 3.0.")
    try:
        node = ast.parse(cleaned, mode="eval").body
    except SyntaxError as exc:
        raise ValueError(f"Invalid angle expression: {expr!r}") from exc
    vars_map = env or {}

    def _eval(n: ast.AST) -> float:
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id == "pi":
                return math.pi
            if n.id == "tau":
                return math.tau
            if n.id == "e":
                return math.e
            if n.id in vars_map:
                return float(vars_map[n.id])
            raise ValueError(f"Unsupported angle symbol: {n.id}")
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            v = _eval(n.operand)
            return v if isinstance(n.op, ast.UAdd) else -v
        if isinstance(n, ast.BinOp):
            l, r = _eval(n.left), _eval(n.right)
            if isinstance(n.op, ast.Add):
                val = l + r
            elif isinstance(n.op, ast.Sub):
                val = l - r
            elif isinstance(n.op, ast.Mult):
                val = l * r
            elif isinstance(n.op, ast.Div):
                if abs(r) < 1e-15:
                    raise ValueError(f"Division by zero in angle expression: {expr!r}")
                val = l / r
            elif isinstance(n.op, ast.Pow):
                if abs(r) > 100.0:
                    raise ValueError(f"Exponent out of range in angle expression: {expr!r}")
                try:
                    val = float(l ** r)
                except (OverflowError, ValueError) as exc:
                    raise ValueError(f"Overflow in angle expression: {expr!r}") from exc
            else:
                raise ValueError(f"Unsupported angle expression: {expr!r}")
            if not math.isfinite(val):
                raise ValueError(f"Non-finite angle expression: {expr!r}")
            return val
        raise ValueError(f"Unsupported angle expression: {expr!r}")

    res = _eval(node)
    if not math.isfinite(res):
        raise ValueError(f"Non-finite angle expression: {expr!r}")
    return res


def _safe_eval_index(expr: str, env: Optional[Dict[str, float]] = None) -> int:
    val = _safe_eval_angle(expr, env)
    if abs(val - round(val)) > 1e-9:
        raise ValueError(f"Non-integer index expression: {expr!r} -> {val}")
    return int(round(val))


@dataclass(frozen=True)
class CustomGateDef:
    name: str
    params: Tuple[str, ...]
    qubits: Tuple[str, ...]
    body_text: str


@dataclass(frozen=True)
class Qasm3Statement:
    """OpenQASM 3.0 AST statement node."""

    kind: str  # "gate" | "measure" | "reset" | "delay" | "if_branch"
    op: Optional[GateOp] = None
    qubit: Optional[int] = None
    cbit: Optional[int] = None
    delay_ns: float = 0.0
    # Condition fields: if cond_cbit is None, compares whole integer register `c`
    cond_cbit: Optional[int] = None
    cond_op: str = "=="  # "==" | "!="
    cond_value: int = 1
    body: Tuple["Qasm3Statement", ...] = ()
    else_body: Tuple["Qasm3Statement", ...] = ()


@dataclass
class DynamicCircuit3:
    """OpenQASM 3.0 dynamic quantum circuit IR."""

    num_qubits: int
    num_clbits: int
    statements: List[Qasm3Statement] = field(default_factory=list)
    name: str = "qasm3_dynamic"
    custom_gates: Tuple[str, ...] = ()

    def to_static_circuit(self) -> QuantumCircuit:
        """Extract static gate skeleton for interoperability with OpenQASM 2.0 / SABRE compiler."""
        qc = QuantumCircuit(self.num_qubits, name=self.name)
        for stmt in self.statements:
            if stmt.kind == "gate" and stmt.op is not None:
                qc.ops.append(stmt.op)
        return qc


def _find_matching_brace(text: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    raise ValueError("Unmatched '{' in OpenQASM 3.0 block.")


def _expand_gate_ops(
    line: str,
    num_qubits: int,
    custom_gates: Dict[str, CustomGateDef],
    env: Optional[Dict[str, float]] = None,
    qubit_map: Optional[Dict[str, int]] = None,
    depth: int = 0,
) -> List[Qasm3Statement]:
    """Parse a single gate statement, handling exact U3/U2/U1/P/SX decomposition & custom gate macros."""
    if depth > 12:
        raise ValueError(f"Custom gate recursion depth exceeded at: {line!r}")

    clean = line.strip().rstrip(";").strip()
    m = re.match(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\(([^)]*)\))?\s+(.+)$", clean)
    if not m:
        raise ValueError(f"Cannot parse OpenQASM 3.0 gate statement: {line!r}")

    gate_name = m.group(1).lower()
    raw_params = m.group(2)
    raw_args = m.group(3)

    params: Tuple[float, ...] = ()
    if raw_params is not None and raw_params.strip():
        params = tuple(_safe_eval_angle(tok.strip(), env) for tok in raw_params.split(",") if tok.strip())

    q_indices: List[int] = []
    for arg in raw_args.split(","):
        tok = arg.strip()
        if qubit_map and tok in qubit_map:
            idx = qubit_map[tok]
        else:
            qm = re.search(r"\[\s*([^\]]+)\s*\]", tok)
            if not qm:
                raise ValueError(f"Invalid qubit operand {tok!r} in {line!r}")
            idx = _safe_eval_index(qm.group(1), env)
        if idx < 0 or idx >= num_qubits:
            raise ValueError(f"Qubit index q[{idx}] out of range [0, {num_qubits - 1}]")
        q_indices.append(idx)

    # Custom gate macro expansion
    if gate_name in custom_gates:
        gdef = custom_gates[gate_name]
        if len(params) != len(gdef.params):
            raise ValueError(f"Gate '{gate_name}' expects {len(gdef.params)} params, got {len(params)}.")
        if len(q_indices) != len(gdef.qubits):
            raise ValueError(f"Gate '{gate_name}' expects {len(gdef.qubits)} qubits, got {len(q_indices)}.")
        sub_env = dict(env or {})
        for pname, pval in zip(gdef.params, params):
            sub_env[pname] = pval
        sub_qmap = {qname: qidx for qname, qidx in zip(gdef.qubits, q_indices)}
        out_stmts: List[Qasm3Statement] = []
        for sub in gdef.body_text.split(";"):
            sub = sub.strip()
            if sub:
                out_stmts.extend(_expand_gate_ops(sub, num_qubits, custom_gates, sub_env, sub_qmap, depth + 1))
        return out_stmts

    # Standard multi-qubit gates (normalized to QuantumCircuit convention)
    def _ensure_distinct_qubits(required: int) -> None:
        if len(q_indices) != required:
            raise ValueError(f"{gate_name} requires {required} qubits: {line!r}")
        if len(set(q_indices)) != len(q_indices):
            raise ValueError(f"{gate_name} requires distinct qubit operands (duplicate index in {q_indices}): {line!r}")

    if gate_name in ("cx", "cnot"):
        _ensure_distinct_qubits(2)
        return [Qasm3Statement(kind="gate", op=GateOp(name="x", controls=(q_indices[0],), targets=(q_indices[1],)))]
    if gate_name == "cz":
        _ensure_distinct_qubits(2)
        return [Qasm3Statement(kind="gate", op=GateOp(name="z", controls=(q_indices[0],), targets=(q_indices[1],)))]
    if gate_name == "cy":
        _ensure_distinct_qubits(2)
        return [Qasm3Statement(kind="gate", op=GateOp(name="y", controls=(q_indices[0],), targets=(q_indices[1],)))]
    if gate_name in ("cp", "crz"):
        _ensure_distinct_qubits(2)
        if len(params) != 1:
            raise ValueError(f"{gate_name} requires 1 param and 2 distinct qubits: {line!r}")
        return [Qasm3Statement(kind="gate", op=GateOp(name="rz", controls=(q_indices[0],), targets=(q_indices[1],), params=params))]
    if gate_name == "ccx":
        _ensure_distinct_qubits(3)
        return [Qasm3Statement(kind="gate", op=GateOp(name="x", controls=(q_indices[0], q_indices[1]), targets=(q_indices[2],)))]
    if gate_name == "swap":
        _ensure_distinct_qubits(2)
        return [Qasm3Statement(kind="gate", op=GateOp(name="swap", targets=(q_indices[0], q_indices[1])))]

    # Exact Euler decompositions for U3 / U / U2 / U1 / P / SX / SXDG
    if gate_name in ("u", "u3"):
        if len(params) != 3:
            raise ValueError(f"{gate_name} requires 3 angles (theta, phi, lam): {line!r}")
        theta, phi, lam = params
        q = q_indices[0]
        # U3(theta, phi, lam) = exp(i*(phi+lam)/2) * Rz(phi) * Ry(theta) * Rz(lam)
        ops: List[Qasm3Statement] = []
        if abs(lam) > 1e-12:
            ops.append(Qasm3Statement(kind="gate", op=GateOp(name="rz", targets=(q,), params=(lam,))))
        if abs(theta) > 1e-12:
            ops.append(Qasm3Statement(kind="gate", op=GateOp(name="ry", targets=(q,), params=(theta,))))
        if abs(phi) > 1e-12:
            ops.append(Qasm3Statement(kind="gate", op=GateOp(name="rz", targets=(q,), params=(phi,))))
        return ops or [Qasm3Statement(kind="gate", op=GateOp(name="rz", targets=(q,), params=(0.0,)))]

    if gate_name == "u2":
        if len(params) != 2:
            raise ValueError(f"u2 requires 2 angles (phi, lam): {line!r}")
        phi, lam = params
        q = q_indices[0]
        return [
            Qasm3Statement(kind="gate", op=GateOp(name="rz", targets=(q,), params=(lam,))),
            Qasm3Statement(kind="gate", op=GateOp(name="ry", targets=(q,), params=(math.pi / 2.0,))),
            Qasm3Statement(kind="gate", op=GateOp(name="rz", targets=(q,), params=(phi,))),
        ]

    if gate_name in ("u1", "p", "phase"):
        if len(params) != 1:
            raise ValueError(f"{gate_name} requires 1 angle: {line!r}")
        return [Qasm3Statement(kind="gate", op=GateOp(name="rz", targets=(q_indices[0],), params=params))]

    if gate_name == "sx":
        return [Qasm3Statement(kind="gate", op=GateOp(name="rx", targets=(q_indices[0],), params=(math.pi / 2.0,)))]
    if gate_name == "sxdg":
        return [Qasm3Statement(kind="gate", op=GateOp(name="rx", targets=(q_indices[0],), params=(-math.pi / 2.0,)))]
    if gate_name == "id":
        return []

    if gate_name in ("rx", "ry", "rz"):
        if len(params) != 1 or len(q_indices) != 1:
            raise ValueError(f"{gate_name} requires 1 angle and 1 qubit: {line!r}")
        return [Qasm3Statement(kind="gate", op=GateOp(name=gate_name, targets=(q_indices[0],), params=params))]
    if gate_name in ("h", "x", "y", "z", "s", "sdg", "t", "tdg"):
        if len(params) != 0 or len(q_indices) != 1:
            raise ValueError(f"{gate_name} requires 0 params and 1 qubit: {line!r}")
        return [Qasm3Statement(kind="gate", op=GateOp(name=gate_name, targets=(q_indices[0],), params=()))]

    raise ValueError(f"Unsupported OpenQASM 3.0 gate '{gate_name}' in: {line!r}")


def _parse_atomic_stmts(
    stmt_str: str,
    num_qubits: int,
    num_clbits: int,
    custom_gates: Dict[str, CustomGateDef],
    env: Optional[Dict[str, float]] = None,
) -> List[Qasm3Statement]:
    # OpenQASM 3.0 measurement: c[0] = measure q[0]
    m_meas3 = re.match(
        r"^[a-zA-Z_]\w*\s*\[\s*([^\]]+)\s*\]\s*=\s*measure\s+[a-zA-Z_]\w*\s*\[\s*([^\]]+)\s*\]$",
        stmt_str,
    )
    if m_meas3:
        c_idx = _safe_eval_index(m_meas3.group(1), env)
        q_idx = _safe_eval_index(m_meas3.group(2), env)
        if q_idx < 0 or q_idx >= num_qubits or c_idx < 0 or c_idx >= max(num_clbits, num_qubits):
            raise ValueError(f"Measurement index out of bounds: {stmt_str!r}")
        return [Qasm3Statement(kind="measure", qubit=q_idx, cbit=c_idx)]

    # OpenQASM 2.0 measurement: measure q[0] -> c[0]
    m_meas2 = re.match(
        r"^measure\s+[a-zA-Z_]\w*\s*\[\s*([^\]]+)\s*\]\s*->\s*[a-zA-Z_]\w*\s*\[\s*([^\]]+)\s*\]$",
        stmt_str,
    )
    if m_meas2:
        q_idx = _safe_eval_index(m_meas2.group(1), env)
        c_idx = _safe_eval_index(m_meas2.group(2), env)
        if q_idx < 0 or q_idx >= num_qubits or c_idx < 0 or c_idx >= max(num_clbits, num_qubits):
            raise ValueError(f"Measurement index out of bounds: {stmt_str!r}")
        return [Qasm3Statement(kind="measure", qubit=q_idx, cbit=c_idx)]

    # Dynamic reset: reset q[0]
    m_reset = re.match(r"^reset\s+[a-zA-Z_]\w*\s*\[\s*([^\]]+)\s*\]$", stmt_str)
    if m_reset:
        q_idx = _safe_eval_index(m_reset.group(1), env)
        if q_idx < 0 or q_idx >= num_qubits:
            raise ValueError(f"Reset qubit out of bounds: {stmt_str!r}")
        return [Qasm3Statement(kind="reset", qubit=q_idx)]

    # Timing delay: delay[40ns] q[0] or delay[10dt] q[0] or delay[0.5us] q[0]
    m_delay = re.match(
        r"^delay\s*\[\s*([0-9.eE+-]+)\s*(ns|us|ms|dt|s)\s*\]\s+[a-zA-Z_]\w*\s*\[\s*([^\]]+)\s*\]$",
        stmt_str,
        re.IGNORECASE,
    )
    if m_delay:
        val = float(m_delay.group(1))
        unit = m_delay.group(2).lower()
        q_idx = _safe_eval_index(m_delay.group(3), env)
        scale_ns = {"ns": 1.0, "dt": 4.0, "us": 1e3, "ms": 1e6, "s": 1e9}[unit]
        return [Qasm3Statement(kind="delay", qubit=q_idx, delay_ns=val * scale_ns)]

    return _expand_gate_ops(stmt_str, num_qubits, custom_gates, env)


def _parse_block_statements(
    joined: str,
    num_qubits: int,
    num_clbits: int,
    custom_gates: Dict[str, CustomGateDef],
    env: Optional[Dict[str, float]] = None,
) -> Tuple[List[Qasm3Statement], int, int]:
    """Recursive statement block parser supporting for loops, if/else, custom gates & declarations."""
    statements: List[Qasm3Statement] = []
    idx = 0
    n_len = len(joined)

    while idx < n_len:
        while idx < n_len and joined[idx] in " \t\r\n;":
            idx += 1
        if idx >= n_len:
            break

        rest = joined[idx:]

        # 1. Custom gate definition: gate name(a, b) q0, q1 { ... }
        m_gdef = re.match(
            r"gate\s+([a-zA-Z_]\w*)\s*(?:\(([^)]*)\))?\s+([a-zA-Z_]\w*(?:\s*,\s*[a-zA-Z_]\w*)*)\s*\{",
            rest,
        )
        if m_gdef:
            gname = m_gdef.group(1).lower()
            gparams = tuple(p.strip() for p in (m_gdef.group(2) or "").split(",") if p.strip())
            gqubits = tuple(q.strip() for q in m_gdef.group(3).split(",") if q.strip())
            open_b = idx + m_gdef.end() - 1
            close_b = _find_matching_brace(joined, open_b)
            body_text = joined[open_b + 1 : close_b]
            custom_gates[gname] = CustomGateDef(name=gname, params=gparams, qubits=gqubits, body_text=body_text)
            idx = close_b + 1
            continue

        # 2. Static for loop: for int i in [a:b] { ... } or for int i in [a:step:b] { ... }
        m_for = re.match(
            r"for\s+(?:int|uint)\s+([a-zA-Z_]\w*)\s+in\s*\[\s*([^\]:]+)\s*:\s*([^\]:]+)(?:\s*:\s*([^\]]+))?\s*\]\s*\{",
            rest,
        )
        if m_for:
            loop_var = m_for.group(1)
            a_val = _safe_eval_index(m_for.group(2), env)
            if m_for.group(4) is not None:
                step_val = _safe_eval_index(m_for.group(3), env)
                b_val = _safe_eval_index(m_for.group(4), env)
            else:
                step_val = 1
                b_val = _safe_eval_index(m_for.group(3), env)
            if step_val == 0:
                raise ValueError("OpenQASM 3.0 for-loop step cannot be 0.")
            open_b = idx + m_for.end() - 1
            close_b = _find_matching_brace(joined, open_b)
            loop_body = joined[open_b + 1 : close_b]
            idx = close_b + 1

            # OpenQASM 3.0 range [a:b] is inclusive on both ends
            iters = range(a_val, b_val + 1, step_val) if step_val > 0 else range(a_val, b_val - 1, step_val)
            if len(iters) > 256:
                raise ValueError(f"OpenQASM 3.0 loop iteration count {len(iters)} exceeds safe limit 256.")
            for iv in iters:
                sub_env = dict(env or {})
                sub_env[loop_var] = float(iv)
                sub_stmts, num_qubits, num_clbits = _parse_block_statements(
                    loop_body, num_qubits, num_clbits, custom_gates, sub_env
                )
                statements.extend(sub_stmts)
            continue

        # 3. Classical conditional: if (c[i] == 1) / if (c[i] != 0) / if (c == 3) { ... } [else { ... }]
        m_if_bit = re.match(
            r"if\s*\(\s*[a-zA-Z_]\w*\s*\[\s*([^\]]+)\s*\]\s*(==|!=)\s*([01])\s*\)\s*",
            rest,
        )
        m_if_reg = None if m_if_bit else re.match(
            r"if\s*\(\s*[a-zA-Z_]\w*\s*(==|!=)\s*(\d+)\s*\)\s*",
            rest,
        )
        if m_if_bit or m_if_reg:
            if m_if_bit:
                cond_cbit: Optional[int] = _safe_eval_index(m_if_bit.group(1), env)
                cond_op = m_if_bit.group(2)
                cond_val = int(m_if_bit.group(3))
                idx += m_if_bit.end()
            else:
                assert m_if_reg is not None
                cond_cbit = None
                cond_op = m_if_reg.group(1)
                cond_val = int(m_if_reg.group(2))
                idx += m_if_reg.end()

            if idx < n_len and joined[idx] == "{":
                close_b = _find_matching_brace(joined, idx)
                then_text = joined[idx + 1 : close_b]
                idx = close_b + 1
                then_stmts, num_qubits, num_clbits = _parse_block_statements(
                    then_text, num_qubits, num_clbits, custom_gates, env
                )
            else:
                semi = joined.find(";", idx)
                if semi == -1:
                    semi = n_len
                sub = joined[idx:semi].strip()
                idx = semi + 1
                then_stmts = _parse_atomic_stmts(sub, num_qubits, num_clbits, custom_gates, env) if sub else []

            # Optional else branch
            else_stmts: List[Qasm3Statement] = []
            ws_idx = idx
            while ws_idx < n_len and joined[ws_idx] in " \t\r\n":
                ws_idx += 1
            m_else = re.match(r"else\b\s*", joined[ws_idx:])
            if m_else:
                idx = ws_idx + m_else.end()
                if idx < n_len and joined[idx] == "{":
                    close_e = _find_matching_brace(joined, idx)
                    else_text = joined[idx + 1 : close_e]
                    idx = close_e + 1
                    else_stmts, num_qubits, num_clbits = _parse_block_statements(
                        else_text, num_qubits, num_clbits, custom_gates, env
                    )
                else:
                    semi = joined.find(";", idx)
                    if semi == -1:
                        semi = n_len
                    sub = joined[idx:semi].strip()
                    idx = semi + 1
                    else_stmts = _parse_atomic_stmts(sub, num_qubits, num_clbits, custom_gates, env) if sub else []

            statements.append(
                Qasm3Statement(
                    kind="if_branch",
                    cond_cbit=cond_cbit,
                    cond_op=cond_op,
                    cond_value=cond_val,
                    body=tuple(then_stmts),
                    else_body=tuple(else_stmts),
                )
            )
            continue

        # 4. Regular semicolon-terminated statement
        semi = joined.find(";", idx)
        if semi == -1:
            stmt_str = joined[idx:].strip()
            idx = n_len
        else:
            stmt_str = joined[idx:semi].strip()
            idx = semi + 1

        if not stmt_str:
            continue

        low = stmt_str.lower()
        if low.startswith("openqasm") or low.startswith("include") or low.startswith("barrier"):
            continue

        m_q3 = re.match(r"^qubit\s*\[\s*(\d+)\s*\]\s*[a-zA-Z_]\w*$", stmt_str)
        m_q2 = re.match(r"^qreg\s+[a-zA-Z_]\w*\s*\[\s*(\d+)\s*\]$", stmt_str)
        if m_q3 or m_q2:
            num_qubits = max(num_qubits, int((m_q3 or m_q2).group(1)))
            continue

        m_c3 = re.match(r"^bit\s*\[\s*(\d+)\s*\]\s*[a-zA-Z_]\w*$", stmt_str)
        m_c2 = re.match(r"^creg\s+[a-zA-Z_]\w*\s*\[\s*(\d+)\s*\]$", stmt_str)
        if m_c3 or m_c2:
            num_clbits = max(num_clbits, int((m_c3 or m_c2).group(1)))
            continue

        if num_qubits == 0:
            raise ValueError(f"Instruction appeared before qubit register declaration: {stmt_str!r}")
        if num_clbits == 0:
            num_clbits = num_qubits

        statements.extend(_parse_atomic_stmts(stmt_str, num_qubits, num_clbits, custom_gates, env))

    return statements, num_qubits, num_clbits


def parse_openqasm3(source: str) -> DynamicCircuit3:
    """Parse OpenQASM 3.0 (with OpenQASM 2.0 backwards compatibility) into DynamicCircuit3 IR."""
    # Remove C-style block comments and // line comments
    no_block = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    lines = [re.sub(r"//.*$", "", ln).strip() for ln in no_block.splitlines()]
    joined = "\n".join(ln for ln in lines if ln)

    custom_gates: Dict[str, CustomGateDef] = {}
    statements, num_qubits, num_clbits = _parse_block_statements(joined, 0, 0, custom_gates)

    if num_qubits == 0:
        raise ValueError("No valid qubit[n] / qreg register declaration found.")
    if num_clbits == 0:
        num_clbits = num_qubits

    return DynamicCircuit3(
        num_qubits=num_qubits,
        num_clbits=num_clbits,
        statements=statements,
        custom_gates=tuple(sorted(custom_gates.keys())),
    )


def _qasm3_gate_name(op: GateOp) -> str:
    name = op.name.lower()
    if len(op.controls) == 1:
        if name == "x":
            return "cx"
        if name == "z":
            return "cz"
        if name == "y":
            return "cy"
        if name == "rz":
            return "crz"
    if len(op.controls) == 2 and name == "x":
        return "ccx"
    return name


def to_openqasm3(circuit: QuantumCircuit, include_measurements: bool = True) -> str:
    """Export a standard QuantumCircuit to canonical OpenQASM 3.0 source."""
    lines = [
        "OPENQASM 3.0;",
        'include "stdgates.inc";',
        f"qubit[{circuit.num_qubits}] q;",
    ]
    if include_measurements:
        lines.append(f"bit[{circuit.num_qubits}] c;")
    lines.append("")

    for op in circuit.ops:
        name = _qasm3_gate_name(op)
        t_str = ", ".join(f"q[{q}]" for q in (*op.controls, *op.targets))
        if op.params:
            p_str = ", ".join(f"{p:.6f}" for p in op.params)
            lines.append(f"{name}({p_str}) {t_str};")
        else:
            lines.append(f"{name} {t_str};")

    if include_measurements:
        lines.append("")
        for q in range(circuit.num_qubits):
            lines.append(f"c[{q}] = measure q[{q}];")
    return "\n".join(lines) + "\n"


def _apply_gate_inplace(state: List[complex], op: GateOp) -> None:
    """Apply a gate in-place during dynamic trajectory simulation."""
    dim = len(state)
    name = op.name.lower()
    if name == "swap":
        q0, q1 = op.targets[0], op.targets[1]
        m0, m1 = 1 << q0, 1 << q1
        for k in range(dim):
            b0 = 1 if (k & m0) else 0
            b1 = 1 if (k & m1) else 0
            if b0 == 0 and b1 == 1:
                partner = (k | m0) & ~m1
                state[k], state[partner] = state[partner], state[k]
        return

    if name == "cx":
        mat = gate_matrix_2x2("x")
        controls = op.controls
        target = op.targets[0]
    elif name == "cz":
        mat = gate_matrix_2x2("z")
        controls = op.controls
        target = op.targets[0]
    elif name == "ccx":
        mat = gate_matrix_2x2("x")
        controls = op.controls
        target = op.targets[0]
    else:
        mat = gate_matrix_2x2(name, op.params)
        controls = op.controls
        target = op.targets[0]

    t_mask = 1 << target
    c_mask = 0
    for c in controls:
        c_mask |= 1 << c

    (u00, u01), (u10, u11) = mat
    for i0 in range(dim):
        if (i0 & t_mask) != 0:
            continue
        if (i0 & c_mask) != c_mask:
            continue
        i1 = i0 | t_mask
        a0, a1 = state[i0], state[i1]
        state[i0] = u00 * a0 + u01 * a1
        state[i1] = u10 * a0 + u11 * a1


def _projective_measure_qubit(state: List[complex], qubit: int, rng: random.Random) -> int:
    mask = 1 << qubit
    p1 = 0.0
    for idx, amp in enumerate(state):
        if idx & mask:
            p1 += amp.real * amp.real + amp.imag * amp.imag
    outcome = 1 if rng.random() < p1 else 0
    norm = math.sqrt(p1 if outcome == 1 else max(1e-15, 1.0 - p1))
    inv_norm = 1.0 / norm
    for idx in range(len(state)):
        bit = 1 if (idx & mask) else 0
        if bit != outcome:
            state[idx] = 0j
        else:
            state[idx] *= inv_norm
    return outcome


def _reset_qubit(state: List[complex], qubit: int, rng: random.Random) -> None:
    outcome = _projective_measure_qubit(state, qubit, rng)
    if outcome == 1:
        _apply_gate_inplace(state, GateOp(name="x", targets=(qubit,)))


def _apply_delay_decoherence(
    state: List[complex], qubit: int, delay_ns: float, t1_us: float, rng: random.Random
) -> None:
    """Stochastic quantum jump T1 relaxation during explicit OpenQASM 3.0 delay[...ns]."""
    if delay_ns <= 0.0 or t1_us <= 0.0:
        return
    p_decay = 1.0 - math.exp(-(delay_ns * 1e-3) / t1_us)
    if p_decay <= 1e-12:
        return
    mask = 1 << qubit
    p1 = sum((amp.real * amp.real + amp.imag * amp.imag) for idx, amp in enumerate(state) if idx & mask)
    if rng.random() < p1 * p_decay:
        # Relaxation jump |1> -> |0>
        new_state = [0j] * len(state)
        norm_sq = 0.0
        for idx in range(len(state)):
            if idx & mask:
                target_idx = idx & ~mask
                new_state[target_idx] = state[idx]
                norm_sq += state[idx].real ** 2 + state[idx].imag ** 2
        if norm_sq > 1e-15:
            inv = 1.0 / math.sqrt(norm_sq)
            for i in range(len(state)):
                state[i] = new_state[i] * inv


def simulate_openqasm3(
    source: str,
    shots: int = 1024,
    seed: int = 42,
    delay_t1_us: float = 0.0,
) -> Dict[str, Any]:
    """Execute an OpenQASM 3.0 dynamic circuit with mid-circuit measurements, reset, if/else, loops & delays."""
    dyn = parse_openqasm3(source)
    if dyn.num_qubits > 12:
        raise ValueError(f"Dynamic trajectory simulator supports up to 12 qubits (got {dyn.num_qubits}).")

    shots = max(16, min(8192, int(shots)))
    rng = random.Random(seed)
    counts: Dict[str, int] = {}
    branch_triggers = 0
    else_triggers = 0
    mid_measurements = 0
    resets_executed = 0
    total_delay_ns = 0.0

    def _eval_condition(st: Qasm3Statement, clbits: List[int]) -> bool:
        if st.cond_cbit is not None:
            lhs = clbits[st.cond_cbit]
        else:
            # Whole register integer value (little-endian bit weight c[k] * 2^k)
            lhs = sum((bit << k) for k, bit in enumerate(clbits))
        return (lhs == st.cond_value) if st.cond_op == "==" else (lhs != st.cond_value)

    def _exec_stmts(
        stmts: Sequence[Qasm3Statement],
        state: List[complex],
        clbits: List[int],
    ) -> None:
        nonlocal branch_triggers, else_triggers, mid_measurements, resets_executed, total_delay_ns
        for st in stmts:
            if st.kind == "gate" and st.op is not None:
                _apply_gate_inplace(state, st.op)
            elif st.kind == "measure" and st.qubit is not None and st.cbit is not None:
                clbits[st.cbit] = _projective_measure_qubit(state, st.qubit, rng)
                mid_measurements += 1
            elif st.kind == "reset" and st.qubit is not None:
                _reset_qubit(state, st.qubit, rng)
                resets_executed += 1
            elif st.kind == "delay" and st.qubit is not None:
                total_delay_ns += st.delay_ns
                if delay_t1_us > 0.0:
                    _apply_delay_decoherence(state, st.qubit, st.delay_ns, delay_t1_us, rng)
            elif st.kind == "if_branch":
                if _eval_condition(st, clbits):
                    branch_triggers += 1
                    _exec_stmts(st.body, state, clbits)
                elif st.else_body:
                    else_triggers += 1
                    _exec_stmts(st.else_body, state, clbits)

    dim = 1 << dyn.num_qubits
    for _ in range(shots):
        state = [0j] * dim
        state[0] = 1.0 + 0j
        clbits = [0] * dyn.num_clbits
        _exec_stmts(dyn.statements, state, clbits)
        bitstr = "".join(str(clbits[dyn.num_clbits - 1 - i]) for i in range(dyn.num_clbits))
        counts[bitstr] = counts.get(bitstr, 0) + 1

    probabilities = {k: round(v / shots, 5) for k, v in sorted(counts.items(), key=lambda kv: -kv[1])}
    has_dynamic = any(s.kind in ("if_branch", "reset", "delay") for s in dyn.statements)
    return {
        "standard": "OpenQASM 3.0 (v4.0 Full Control Flow)",
        "num_qubits": dyn.num_qubits,
        "num_clbits": dyn.num_clbits,
        "shots": shots,
        "has_dynamic_feedforward": has_dynamic,
        "custom_gates_defined": list(dyn.custom_gates),
        "total_statements": len(dyn.statements),
        "branch_trigger_rate": round(branch_triggers / max(1, shots), 4),
        "else_trigger_rate": round(else_triggers / max(1, shots), 4),
        "avg_mid_measurements_per_shot": round(mid_measurements / shots, 2),
        "avg_resets_per_shot": round(resets_executed / shots, 2),
        "avg_delay_ns_per_shot": round(total_delay_ns / shots, 2),
        "counts": counts,
        "probabilities": probabilities,
    }


TELEPORTATION_QASM3_DEMO = """OPENQASM 3.0;
include "stdgates.inc";
qubit[3] q;
bit[3] c;

// 1. Prepare arbitrary state Ry(pi/3)|0> on q[0] (P(1) = sin^2(pi/6) = 25%)
ry(pi/3) q[0];

// 2. Create Bell resource pair on q[1], q[2]
h q[1];
cx q[1], q[2];

// 3. Alice Bell-basis mid-circuit measurement
cx q[0], q[1];
h q[0];
c[0] = measure q[0];
c[1] = measure q[1];

// 4. Bob real-time classical feed-forward correction
if (c[1] == 1) { x q[2]; }
if (c[0] == 1) { z q[2]; }

// 5. Measure q[2] -> exact P(c[2]=1) == 25%!
c[2] = measure q[2];
"""


SYNDROME_LOOP_QASM3_DEMO = """OPENQASM 3.0;
include "stdgates.inc";
qubit[4] q;
bit[4] c;

gate entangle_pair a, b {
    h a;
    cx a, b;
}

// Prepare GHZ via custom gate + static for-loop unrolling
entangle_pair q[0], q[1];
for int i in [1:2] {
    cx q[i], q[i+1];
}
delay[40ns] q[0];
c[0] = measure q[0];
if (c[0] == 1) {
    x q[1];
} else {
    rz(pi/4) q[1];
}
for int k in [1:3] {
    c[k] = measure q[k];
}
"""
