"""Command line: python -m quantumvista <command>.

  doctor                 check the native library with computations of known result
  run circuit.qasm       simulate an OpenQASM 2 circuit and print the counts
  compile circuit.qasm   compile it for a simulated device and print the new circuit
  shor                   draw the plate of Shor's algorithm on a small curve and read the secret key off it
  serve                  start the local JSON API on 127.0.0.1 (needs the "server" extra)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import __version__, native
from .compiler import from_qasm2
from .dag_compiler import QuantumPassManager
from .hardware import BACKEND_FLEET, DEFAULT_BACKEND, get_backend
from .native import NativeCoreUnavailable, NativeError
from .simulators.cpp_engine import cpp_core_info, run_statevector_cpp
from .statevector import QuantumCircuit


def _self_checks() -> List[Dict[str, Any]]:
    """A few computations with known answers, each a few milliseconds."""
    import math

    import numpy as np

    from .simulators.cpp_engine import run_density_matrix_cpp, run_stabilizer_shots_cpp, run_statevector_cpp

    checks: List[Dict[str, Any]] = []

    def add(name: str, fn) -> None:
        try:
            err = float(fn())
            checks.append({"check": name, "max_error": float(f"{err:.3e}"), "ok": err < 1e-10})
        except Exception as exc:  # report, do not hide
            checks.append({"check": name, "error": str(exc), "ok": False})

    def bell() -> float:
        sv = run_statevector_cpp(QuantumCircuit(2).h(0).cx(0, 1))
        psi = sv["re"] + 1j * sv["im"]
        return float(np.max(np.abs(psi - np.array([1, 0, 0, 1]) / math.sqrt(2))))

    def qft() -> float:
        n, x = 4, 5
        qc = QuantumCircuit(n)
        qc.x(0).x(2)
        for j in reversed(range(n)):
            qc.h(j)
            for k in reversed(range(j)):
                qc.cp(math.pi / 2 ** (j - k), k, j)
        for q in range(n // 2):
            qc.swap(q, n - 1 - q)
        sv = run_statevector_cpp(qc)
        ref = np.exp(2j * np.pi * x * np.arange(1 << n) / (1 << n)) / math.sqrt(1 << n)
        return float(np.max(np.abs(sv["re"] + 1j * sv["im"] - ref)))

    def toffoli_dm() -> float:
        r = run_density_matrix_cpp(QuantumCircuit(3).h(0).h(1).ccx(0, 1, 2), p_depol_1q=0, p_depol_2q=0,
                                   t1_us=0, t2_us=0, gate_1q_ns=0, gate_2q_ns=0)
        return abs(1.0 - float(r["state_fidelity_vs_ideal"]))

    def ghz_stabilizer() -> float:
        ops = [("h", 0, -1), ("cx", 0, 1), ("cx", 1, 2), ("measure", 0, -1), ("measure", 1, -1), ("measure", 2, -1)]
        s = run_stabilizer_shots_cpp(3, ops, shots=200, seed=7)["samples"]
        return float(np.mean((s[:, 0] != s[:, 1]) | (s[:, 1] != s[:, 2])))

    add("Bell state amplitudes (state vector)", bell)
    add("4-qubit textbook QFT of |5> (state vector)", qft)
    add("Toffoli fidelity without noise (density matrix)", toffoli_dm)
    add("GHZ outcomes all equal (stabilizer)", ghz_stabilizer)
    return checks


def run_doctor_check() -> Dict[str, Any]:
    """Is the native library there, does it load, and do a few known results come out right?"""
    report: Dict[str, Any] = {"version": __version__, "python": sys.version.split()[0]}
    error = native.load_error()
    if error is not None:
        return {**report, "healthy": False, "native_core": None, "error": error, "checks": []}
    checks = _self_checks()
    return {**report, "healthy": all(c["ok"] for c in checks), "native_core": cpp_core_info(), "checks": checks}


def _read_circuit(name: str) -> QuantumCircuit:
    return from_qasm2(sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8"))


def _cmd_doctor(args: argparse.Namespace) -> int:
    report = run_doctor_check()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"QuantumVista {report['version']}, Python {report['python']}")
        print(f"native library: {report['native_core']['engine_version'] if report['native_core'] else report['error']}")
        for c in report["checks"]:
            detail = f"error {c['max_error']:.1e}" if "max_error" in c else c["error"]
            print(f"  {'ok  ' if c['ok'] else 'FAIL'}  {c['check']}: {detail}")
        print("all checks passed" if report["healthy"] else "NOT healthy")
    return 0 if report["healthy"] else 1


def _cmd_run(args: argparse.Namespace) -> int:
    if not 1 <= args.shots <= 1_000_000:
        raise ValueError("--shots must be 1 to 1000000")
    result = run_statevector_cpp(_read_circuit(args.circuit), shots=args.shots, seed=args.seed)
    for outcome, count in sorted(result["counts"].items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"{outcome}  {count}")
    return 0


def _cmd_compile(args: argparse.Namespace) -> int:
    art = QuantumPassManager(get_backend(args.device), args.level).compile(_read_circuit(args.circuit))
    before, after = art.original_stats, art.compiled_stats
    print(f"// {args.device} (simulated), level {args.level}: {before['total_gates']} -> {after['total_gates']} gates, "
          f"{before['two_qubit_gates']} -> {after['two_qubit_gates']} on two qubits, "
          f"depth {before['dag_depth']} -> {after['dag_depth']}, {art.inserted_swaps} SWAPs added")
    print(f"// logical qubits start on {art.initial_layout} and end on {art.final_layout}")
    print(art.compiled_qasm2, end="")
    return 0


def _cmd_shor(args: argparse.Namespace) -> int:
    from .verticals.plate import CURVE, report
    from .verticals.shor_ecdlp import multiply_point, point_order

    p, a, b, g = CURVE["p"], CURVE["a"], CURVE["b"], CURVE["g"]
    if args.public_key:
        try:
            x, y = (int(v) for v in args.public_key.split(","))
        except ValueError:
            raise ValueError("--public-key must be two numbers, for example 37,36") from None
        q = (x, y)
    else:
        order = point_order(p, a, b, g)
        if not 1 <= args.secret < order:
            raise ValueError(f"--secret must be 1 to {order - 1}")
        q = multiply_point(p, a, b, g, args.secret)
    text, secret = report(q)
    print(text)
    return 0 if secret else 1


def _cmd_serve(args: argparse.Namespace) -> int:
    loopback = {"127.0.0.1", "localhost", "::1", "[::1]"}
    if args.host not in loopback and not args.allow_remote:
        print(f"error: refusing to listen on {args.host}: other machines could reach the API. "
              "Add --allow-remote if you mean it.", file=sys.stderr)
        return 2
    try:
        import uvicorn

        from .server import create_app
    except ImportError:
        print('error: the server needs extra packages: pip install "./quantumvista[server]"', file=sys.stderr)
        return 2
    app, token = create_app(args.host, args.port)
    shown = f"[{args.host.strip('[]')}]" if ":" in args.host else args.host
    print(f"QuantumVista API on http://{shown}:{args.port}/  (Ctrl+C stops it)\n"
          f"token for POST requests (header x-quantumvista-token): {token}",
          flush=True)  # the output may be a file or a pipe, and the server never returns
    uvicorn.run(app, host=args.host.strip("[]"), port=args.port, log_level="warning")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="quantumvista", description="Quantum circuit simulators and compiler.")
    parser.add_argument("--version", action="version", version=f"quantumvista {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="check the native library with computations of known result")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p.set_defaults(func=_cmd_doctor)

    p = sub.add_parser("run", help="simulate an OpenQASM 2 circuit (up to 24 qubits)")
    p.add_argument("circuit", help="file name, or - for standard input")
    p.add_argument("--shots", type=int, default=1024)
    p.add_argument("--seed", type=int, default=2026)
    p.set_defaults(func=_cmd_run)

    p = sub.add_parser("compile", help="compile an OpenQASM 2 circuit for a simulated device")
    p.add_argument("circuit", help="file name, or - for standard input")
    p.add_argument("--device", choices=sorted(BACKEND_FLEET), default=DEFAULT_BACKEND)
    p.add_argument("--level", type=int, choices=(0, 1, 2, 3), default=3)
    p.set_defaults(func=_cmd_compile)

    p = sub.add_parser("shor", help="draw the plate of Shor's algorithm on a curve of 31 points and read the key off it")
    p.add_argument("--secret", type=int, default=12, help="secret key, 1 to 30; only its public key goes into the simulator")
    p.add_argument("--public-key", metavar="X,Y", help="give a public key instead, and let the plate find the secret")
    p.set_defaults(func=_cmd_shor)

    p = sub.add_parser("serve", help="start the local JSON API (needs the server extra)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--allow-remote", action="store_true", help="allow an address other machines can reach")
    p.set_defaults(func=_cmd_serve)

    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        return args.func(args)
    except (ValueError, OSError, NativeError, NativeCoreUnavailable) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
