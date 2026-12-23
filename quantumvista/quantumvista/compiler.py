"""OpenQASM 2 import and export, and cancellation of neighbouring gates."""

from __future__ import annotations

import ast
import math
import operator
import re
from types import MappingProxyType
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .statevector import GateOp, QuantumCircuit


# ---- angles -----------------------------------------------------------------------------------------


_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.Pow: operator.pow}
_FUNCTIONS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "exp": math.exp, "ln": math.log, "sqrt": math.sqrt}


def _eval_angle_expr(expr: str, names: Mapping[str, float] = MappingProxyType({})) -> float:
    """Value of an angle such as "pi/2" or "-3*theta/4": numbers, pi, given names, + - * / ^, brackets, functions."""
    try:
        node = ast.parse(expr.strip().replace("^", "**"), mode="eval")
    except (SyntaxError, ValueError) as exc:
        raise ValueError(f"invalid angle {expr!r}") from exc

    def _eval(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return _eval(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in names:
            return names[n.id]
        if isinstance(n, ast.Name) and n.id == "pi":
            return math.pi
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            value = _eval(n.operand)
            return value if isinstance(n.op, ast.UAdd) else -value
        if isinstance(n, ast.BinOp) and type(n.op) in _BINARY:
            return _BINARY[type(n.op)](_eval(n.left), _eval(n.right))
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCTIONS
                and len(n.args) == 1 and not n.keywords):
            return _FUNCTIONS[n.func.id](_eval(n.args[0]))
        raise ValueError(f"unsupported angle {expr!r}")

    try:
        result = _eval(node)
    except (ArithmeticError, RecursionError) as exc:
        raise ValueError(f"angle {expr!r} has no finite value") from exc
    if not isinstance(result, float) or not math.isfinite(result):
        raise ValueError(f"angle {expr!r} has no finite value")
    return result


def _format_angle(rad: float) -> str:
    """Text that parses back to exactly the same number: a fraction of pi if it is one, else all digits."""
    rad = float(rad)
    if rad == 0.0:
        return "0"
    for denom in (1, 2, 3, 4, 6, 8, 16, 32):
        numer = round(rad * denom / math.pi)
        if numer != 0 and abs(numer) <= 16 and abs(numer) * math.pi / denom == abs(rad):
            top = "pi" if abs(numer) == 1 else f"{abs(numer)}*pi"
            return ("-" if numer < 0 else "") + (top if denom == 1 else f"{top}/{denom}")
    text = repr(rad)
    if "e" in text and "." not in text:  # OpenQASM 2 wants a decimal point in every real number
        text = text.replace("e", ".0e")
    return text


# ---- OpenQASM 2 -------------------------------------------------------------------------------------

# name: (builder method, qubits, parameters)
_GATES: Dict[str, Tuple[str, int, int]] = {
    **{g: (g, 1, 0) for g in ("id", "h", "x", "y", "z", "s", "sdg", "t", "tdg", "sx", "sxdg")},
    **{g: (g, 1, 1) for g in ("rx", "ry", "rz", "p", "u1")},
    "i": ("id", 1, 0),
    "u2": ("u2", 1, 2),
    "u3": ("u3", 1, 3),
    "u": ("u3", 1, 3),
    **{g: (g, 2, 0) for g in ("cx", "cy", "cz", "ch", "swap", "iswap")},
    **{g: (g, 2, 1) for g in ("cp", "cu1", "crx", "cry", "crz", "rzz", "rxx", "ryy")},
    "cu3": ("cu3", 2, 3),
    "ccx": ("ccx", 3, 0),
    "cswap": ("cswap", 3, 0),
}

# Gates that qelib1.inc does not have; the exporter writes these definitions into the program.
_DEFINITIONS = {
    "p": "gate p(lambda) a { u1(lambda) a; }",
    "sx": "gate sx a { sdg a; h a; sdg a; }",
    "sxdg": "gate sxdg a { s a; h a; s a; }",
    "cp": "gate cp(lambda) a,b { cu1(lambda) a,b; }",
    "swap": "gate swap a,b { cx a,b; cx b,a; cx a,b; }",
    "cswap": "gate cswap a,b,c { cx c,b; ccx a,b,c; cx c,b; }",
    "crx": "gate crx(theta) a,b { h b; crz(theta) a,b; h b; }",
    "cry": "gate cry(theta) a,b { ry(theta/2) b; cx a,b; ry(-theta/2) b; cx a,b; }",
    "rzz": "gate rzz(theta) a,b { cx a,b; rz(theta) b; cx a,b; }",
    "rxx": "gate rxx(theta) a,b { h a; h b; cx a,b; rz(theta) b; cx a,b; h a; h b; }",
    "ryy": "gate ryy(theta) a,b { rx(pi/2) a; rx(pi/2) b; cx a,b; rz(theta) b; cx a,b; rx(-pi/2) a; rx(-pi/2) b; }",
    "iswap": "gate iswap a,b { s a; s b; h a; cx a,b; cx b,a; h b; }",
}
_MAX_GATES = 200_000


def _op_tag(op: GateOp) -> str:
    """Name of a gate in OpenQASM, controls included."""
    name = op.name.lower()
    if op.controls:
        name = "c" * len(op.controls) + {"p": "p", "u1": "p", "u": "u3"}.get(name, name)
    return {"i": "id", "u": "u3", "u1": "p", "cnot": "cx"}.get(name, name)


def to_qasm2(circuit: QuantumCircuit, include_measurements: bool = False) -> str:
    """OpenQASM 2 text that runs the same circuit. ValueError for a gate the language has no name for."""
    body: List[str] = []
    used: List[str] = []
    for op in circuit.ops:
        tag = _op_tag(op)
        if tag not in _GATES:
            raise ValueError(f"OpenQASM 2 has no gate for {op.name!r} with {len(op.controls)} control(s)")
        if tag not in used:
            used.append(tag)
        params = f"({','.join(_format_angle(p) for p in op.params)})" if op.params else ""
        qubits = ",".join(f"q[{q}]" for q in (*op.controls, *op.targets))
        body.append(f"{tag}{params} {qubits};")

    lines = ["OPENQASM 2.0;", 'include "qelib1.inc";']
    lines += [_DEFINITIONS[tag] for tag in _DEFINITIONS if tag in used]
    lines.append(f"qreg q[{circuit.num_qubits}];")
    if include_measurements:
        lines.append(f"creg c[{circuit.num_qubits}];")
    lines += body
    if include_measurements:
        lines += [f"measure q[{q}] -> c[{q}];" for q in range(circuit.num_qubits)]
    return "\n".join(lines) + "\n"


def _split_call(stmt: str) -> Tuple[str, List[str], List[str]]:
    """("rx", ["pi/2"], ["q[0]"]) for "rx(pi/2) q[0]"."""
    m = re.fullmatch(r"([A-Za-z_]\w*)\s*(.*)", stmt)
    if not m:
        raise ValueError(f"cannot read {stmt!r}")
    name, rest, params = {"U": "u3", "CX": "cx"}.get(m.group(1), m.group(1)), m.group(2), ""
    if rest.startswith("("):
        depth = 0
        for k, ch in enumerate(rest):
            depth += (ch == "(") - (ch == ")")
            if depth == 0:
                params, rest = rest[1:k], rest[k + 1:]
                break
        else:
            raise ValueError(f"missing bracket in {stmt!r}")
    return name, [t.strip() for t in params.split(",")] if params.strip() else [], [t.strip() for t in rest.split(",")]


class _Definition:
    """A `gate` definition of the program: parameter names, qubit names, statements."""

    def __init__(self, text: str) -> None:
        m = re.fullmatch(r"gate\s+([a-z]\w*)\s*(?:\(([^)]*)\))?([^{]*)\{([^}]*)\}", text.strip())
        if not m:
            raise ValueError(f"cannot read the gate definition {text.strip()[:60]!r}")
        self.name = m.group(1)
        self.params = [t.strip() for t in (m.group(2) or "").split(",") if t.strip()]
        self.qubits = [t.strip() for t in m.group(3).split(",")]
        self.body = [_split_call(t) for t in (" ".join(t.split()) for t in m.group(4).split(";"))
                     if t and not t.startswith("barrier")]


def from_qasm2(qasm_source: str) -> QuantumCircuit:
    """Parse OpenQASM 2.

    Supported: qreg (several are placed one after the other), creg, barrier, `gate` definitions, measure at the
    end of a qubit's life, and the gates of qelib1.inc, also on whole registers. What cannot be simulated as one
    unitary circuit is refused with a ValueError, never skipped: `if`, `reset`, `opaque`, gates after a measurement.
    """
    source = "\n".join(line.split("//", 1)[0] for line in str(qasm_source).splitlines())
    registers: Dict[str, Tuple[int, int]] = {}  # name: (first qubit, size)
    definitions: Dict[str, _Definition] = {}
    own = {re.sub(r"\s+", "", text) for text in _DEFINITIONS.values()}
    calls: List[Tuple[str, Tuple[float, ...], Tuple[int, ...]]] = []
    measured: set[int] = set()
    num_qubits = 0

    def operand(text: str, stmt: str) -> List[int]:
        m = re.fullmatch(r"([A-Za-z_]\w*)(?:\s*\[\s*(\d+)\s*\])?", text)
        if not m or m.group(1) not in registers:
            raise ValueError(f"unknown qubit {text!r} in {stmt!r}")
        first, size = registers[m.group(1)]
        if m.group(2) is None:
            return list(range(first, first + size))
        if int(m.group(2)) >= size:
            raise ValueError(f"qubit index {m.group(2)} is out of range for register {m.group(1)}[{size}]")
        return [first + int(m.group(2))]

    def signature(name: str, stmt: str) -> Tuple[int, int]:
        if name in definitions:
            return len(definitions[name].qubits), len(definitions[name].params)
        if name not in _GATES:
            raise ValueError(f"unsupported gate {name!r} in {stmt!r}")
        return _GATES[name][1:]

    def emit(name: str, params: Sequence[float], qubits: Sequence[int]) -> None:
        if len(calls) >= _MAX_GATES:
            raise ValueError(f"the program has more than {_MAX_GATES} gates")
        if name not in definitions:
            calls.append((_GATES[name][0], tuple(params), tuple(qubits)))
            return
        d = definitions[name]
        values, wires = dict(zip(d.params, params)), dict(zip(d.qubits, qubits))
        for inner, texts, names in d.body:
            emit(inner, [_eval_angle_expr(t, values) for t in texts], [wires[q] for q in names])

    for stmt in re.findall(r"\s*gate\b[^{;]*\{[^}]*\}|[^;]+", source):
        stmt = " ".join(stmt.split())
        if not stmt:
            continue
        word = re.match(r"[A-Za-z_]*", stmt).group(0)
        if word == "OPENQASM":
            if not re.fullmatch(r"OPENQASM 2(\.\d+)?", stmt):
                raise ValueError(f"expected OpenQASM 2, found {stmt!r}")
        elif word in ("include", "creg", "barrier"):
            continue
        elif word == "gate":
            if re.sub(r"\s+", "", stmt) in own:
                continue  # one of our own definitions: use the built-in gate
            d = _Definition(stmt)
            for inner, texts, names in d.body:
                if inner == d.name or signature(inner, stmt) != (len(names), len(texts)) or not set(names) <= set(d.qubits):
                    raise ValueError(f"cannot use the gate definition {stmt[:60]!r}")
            definitions[d.name] = d
        elif word == "qreg":
            m = re.fullmatch(r"qreg ([A-Za-z_]\w*)\s*\[\s*(\d+)\s*\]", stmt)
            if not m or m.group(1) in registers or int(m.group(2)) == 0:
                raise ValueError(f"invalid register declaration {stmt!r}")
            registers[m.group(1)] = (num_qubits, int(m.group(2)))
            num_qubits += int(m.group(2))
        elif word == "measure":
            measured.update(operand(stmt[len("measure"):].split("->")[0].strip(), stmt))
        elif word in ("if", "reset", "opaque"):
            raise ValueError(f"{word!r} is not supported in OpenQASM 2 circuits: {stmt!r}")
        else:
            name, texts, names = _split_call(stmt)
            n_qubits, n_params = signature(name, stmt)
            if len(texts) != n_params:
                raise ValueError(f"gate {name!r} needs {n_params} parameter(s), got {len(texts)} in {stmt!r}")
            if len(names) != n_qubits or not all(names):
                raise ValueError(f"gate {name!r} needs {n_qubits} qubit(s) in {stmt!r}")
            params = [_eval_angle_expr(t) for t in texts]
            operands = [operand(t, stmt) for t in names]
            width = max(len(o) for o in operands)
            if any(len(o) not in (1, width) for o in operands):
                raise ValueError(f"registers of different size in {stmt!r}")
            for qubits in zip(*(o * width if len(o) == 1 else o for o in operands)):
                if len(set(qubits)) != len(qubits):
                    raise ValueError(f"the same qubit appears twice in {stmt!r}")
                if measured.intersection(qubits):
                    raise ValueError(f"a gate after a measurement is not supported: {stmt!r}")
                emit(name, params, qubits)

    if num_qubits == 0:
        raise ValueError("no qubit register: the program needs a line such as 'qreg q[2];'")
    qc = QuantumCircuit(num_qubits, name="qasm_imported")
    for method, params, qubits in calls:
        getattr(qc, method)(*params, *qubits)
    return qc


# ---- cancellation -----------------------------------------------------------------------------------

_INVERSE = {("h", "h"), ("x", "x"), ("y", "y"), ("z", "z"), ("swap", "swap"), ("s", "sdg"), ("sdg", "s"),
            ("t", "tdg"), ("tdg", "t"), ("sx", "sxdg"), ("sxdg", "sx")}
_ROTATION_PERIOD = {**{g: 4.0 * math.pi for g in ("rx", "ry", "rz", "rzz", "rxx", "ryy")}, "p": 2.0 * math.pi}


def optimize_circuit(circuit: QuantumCircuit) -> QuantumCircuit:
    """Drop identity gates and neighbouring pairs of inverse gates, and merge neighbouring rotations.

    Two gates are neighbours if they act on the same qubits and no other gate lies between them on any of
    these qubits. The unitary of the circuit does not change, not even its global phase.
    """
    ops: List[Optional[GateOp]] = []
    wires: List[List[int]] = [[] for _ in range(circuit.num_qubits)]  # surviving gates on every qubit

    for op in circuit.ops:
        if op.name == "id" and not op.controls:
            continue
        qubits = (*op.controls, *op.targets)
        last = {wires[q][-1] if wires[q] else -1 for q in qubits}
        k = last.pop() if len(last) == 1 else -1
        prev = ops[k] if k >= 0 else None
        if (prev is not None and set(prev.controls) == set(op.controls)
                and (prev.targets == op.targets or sorted(prev.targets) == sorted(op.targets))):
            if not op.params and not prev.params and (prev.name, op.name) in _INVERSE:
                ops[k] = None
                for q in qubits:
                    wires[q].pop()
                continue
            if op.name == prev.name and op.name in _ROTATION_PERIOD:
                angle = math.remainder(prev.params[0] + op.params[0], _ROTATION_PERIOD[op.name])
                if abs(angle) < 1e-12:
                    ops[k] = None
                    for q in qubits:
                        wires[q].pop()
                else:
                    ops[k] = GateOp(prev.name, prev.targets, prev.controls, (angle,), prev.label)
                continue
        for q in qubits:
            wires[q].append(len(ops))
        ops.append(op)

    out = QuantumCircuit(circuit.num_qubits, name=f"{circuit.name}_opt")
    out.ops = [op for op in ops if op is not None]
    return out
