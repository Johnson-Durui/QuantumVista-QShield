"""ctypes wrappers around the QuantumVista native library (cpp_core/*.cpp).

Every function here needs the library; when it is missing they raise
`quantumvista.native.NativeCoreUnavailable` with build instructions, and when
the library refuses an input (unknown gate, qubit index out of range, bad
size) they raise `quantumvista.native.NativeError` or `ValueError`. There is
no silent pure-Python substitute: `quantumvista.statevector.StatevectorSimulator`
is the pure-Python state-vector simulator for callers who ask for it by name.

Conventions: qubit q is bit q of a basis-state index (little-endian, as in
OpenQASM and Qiskit); Pauli strings list qubit 0 first.
"""

from __future__ import annotations

import ctypes
import math
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .. import native as _native
from ..native import NativeError
from ..statevector import GateOp, QuantumCircuit, StatevectorSimulator

# Gate codes of cpp_core/qv_gates.h (the MPS, MPO and density-matrix engines use the same codes for the
# gates they implement).
GATE_CODE_MAP: Dict[str, int] = {
    "i": 0, "id": 0,
    "x": 1, "y": 2, "z": 3, "h": 4,
    "s": 5, "sdg": 6, "t": 7, "tdg": 8, "sx": 9,
    "rx": 10, "ry": 11, "rz": 12, "u": 13, "u3": 13,
    "p": 14, "u1": 14, "u2": 15, "sxdg": 16,
    "cx": 20, "cnot": 20, "cz": 21, "swap": 22, "iswap": 23,
    "rzz": 24, "crx": 25, "cry": 26, "crz": 27, "rxx": 28, "ryy": 29,
    "ccx": 30, "cswap": 31,
}
ONE_QUBIT_GATES = frozenset(k for k, v in GATE_CODE_MAP.items() if v <= 16)
PAIR_GATES = frozenset({"swap", "iswap", "rzz", "rxx", "ryy"})
_PARAM_COUNT = {"rx": 1, "ry": 1, "rz": 1, "p": 1, "u1": 1, "u2": 2, "u": 3, "u3": 3,
                "rzz": 1, "rxx": 1, "ryy": 1, "crx": 1, "cry": 1, "crz": 1}

STAB_OP_MAP: Dict[str, int] = {
    "h": 0, "s": 1, "sdg": 2, "x": 3, "y": 4, "z": 5,
    "cx": 6, "cnot": 6, "cz": 7, "swap": 8, "measure": 9,
}

_DP = ctypes.POINTER(ctypes.c_double)
_IP = ctypes.POINTER(ctypes.c_int32)
_U8P = ctypes.POINTER(ctypes.c_uint8)
_U32P = ctypes.POINTER(ctypes.c_uint32)
_I64P = ctypes.POINTER(ctypes.c_int64)
_PAULI_CODE = {"I": 0, "X": 1, "Y": 2, "Z": 3}


class _Core:
    """Gives the loaded library as `_CORE.lib`; raises NativeCoreUnavailable when it is missing."""

    @property
    def lib(self):
        return _native.load()


_CORE = _Core()


def is_cpp_core_available() -> bool:
    return _native.available()


def cpp_core_info() -> Dict[str, Any]:
    """Version and build options of the native library; says so when it is missing (no file paths)."""
    err = _native.load_error()
    if err is not None:
        return {"native_cpp_loaded": False, "error": err.split(" (")[0], "how_to_build": _native.HOW_TO_BUILD}
    return _native.info()


def _check(rc: int, where: str) -> int:
    return _native.check(int(rc), where)


def binomial_ci95(hits: int, trials: int) -> List[float]:
    """95 % Wilson interval of a rate estimated from `hits` out of `trials` independent trials."""
    if trials < 1:
        raise ValueError("trials must be positive")
    z = 1.959963984540054
    f = hits / trials
    denom = 1.0 + z * z / trials
    mid = (f + z * z / (2 * trials)) / denom
    half = z * math.sqrt(f * (1.0 - f) / trials + z * z / (4.0 * trials * trials)) / denom
    return [max(0.0, mid - half), min(1.0, mid + half)]


def _pauli_terms(num_qubits: int, hamiltonian: Mapping[str, float]) -> Tuple[np.ndarray, np.ndarray]:
    """Coefficients and code matrix (terms x qubits) of a Pauli sum; character q acts on qubit q."""
    if not hamiltonian:
        raise ValueError("the Hamiltonian has no terms")
    coeffs = np.ascontiguousarray([float(v) for v in hamiltonian.values()], dtype=np.float64)
    codes = np.zeros((len(hamiltonian), num_qubits), dtype=np.uint8)
    for k, p_str in enumerate(hamiltonian):
        s = p_str.upper()
        if len(s) != num_qubits or any(ch not in _PAULI_CODE for ch in s):
            raise ValueError(f"{p_str!r} is not a Pauli string on {num_qubits} qubits")
        codes[k] = [_PAULI_CODE[ch] for ch in s]
    return coeffs, codes


def _checks_and_logical(checks: np.ndarray, logical: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    h = np.ascontiguousarray(checks, dtype=np.uint8)
    l = np.ascontiguousarray(logical, dtype=np.uint8)
    if h.ndim != 2 or l.shape[-1] != h.shape[1]:
        raise ValueError("the check matrix must be (checks x qubits) and the logical operator must cover the same qubits")
    return h, l


def _pack_ops_for_sv(ops: Sequence[GateOp], num_qubits: int) -> Tuple[np.ndarray, ...]:
    """Turn GateOps into the arrays of qv_sv_run_circuit; refuses gates and qubits it cannot run."""
    m = len(ops)
    codes = np.zeros(m, dtype=np.int32)
    tgts = np.zeros(m, dtype=np.int32)
    c1s = np.full(m, -1, dtype=np.int32)
    c2s = np.full(m, -1, dtype=np.int32)
    p0 = np.zeros(m, dtype=np.float64)
    p1 = np.zeros(m, dtype=np.float64)
    p2 = np.zeros(m, dtype=np.float64)

    for idx, op in enumerate(ops):
        nm = op.name.lower()
        ctrls = tuple(int(c) for c in op.controls)
        tg = tuple(int(t) for t in op.targets)
        qubits = ctrls + tg
        if any(q < 0 or q >= num_qubits for q in qubits) or len(set(qubits)) != len(qubits):
            raise ValueError(f"gate {idx} ({op.name}): qubits {qubits} out of range [0, {num_qubits}) or repeated")
        if nm in PAIR_GATES:
            if len(tg) != 2:
                raise ValueError(f"gate {idx} ({op.name}) needs two target qubits")
            if nm == "swap" and len(ctrls) == 1:
                nm = "cswap"
                c1s[idx], c2s[idx], tgts[idx] = ctrls[0], tg[0], tg[1]
            elif ctrls:
                raise ValueError(f"gate {idx}: controlled {op.name} is not supported")
            else:
                c1s[idx], tgts[idx] = tg[0], tg[1]
        elif nm in ONE_QUBIT_GATES:
            if len(tg) != 1 or len(ctrls) > 2:
                raise ValueError(f"gate {idx} ({op.name}) acts on one target with at most two controls")
            tgts[idx] = tg[0]
            if nm == "x" and len(ctrls) == 1:
                nm = "cx"
            elif nm == "x" and len(ctrls) == 2:
                nm = "ccx"
            elif nm == "z" and len(ctrls) == 1:
                nm = "cz"
            if len(ctrls) >= 1:
                c1s[idx] = ctrls[0]
            if len(ctrls) == 2:
                c2s[idx] = ctrls[1]
        elif nm in ("cx", "cnot", "cz", "crx", "cry", "crz") and len(ctrls) == 1 and len(tg) == 1:
            c1s[idx], tgts[idx] = ctrls[0], tg[0]
        elif nm == "ccx" and len(ctrls) == 2 and len(tg) == 1:
            c1s[idx], c2s[idx], tgts[idx] = ctrls[0], ctrls[1], tg[0]
        else:
            raise ValueError(f"gate {idx}: the state-vector engine does not support {op.name!r} "
                             f"with {len(ctrls)} control(s) and {len(tg)} target(s)")
        need = _PARAM_COUNT.get(op.name.lower(), 0)
        if len(op.params) < need:
            raise ValueError(f"gate {idx} ({op.name}) needs {need} parameter(s), got {len(op.params)}")
        codes[idx] = GATE_CODE_MAP[nm]
        if len(op.params) >= 1:
            p0[idx] = float(op.params[0])
        if len(op.params) >= 2:
            p1[idx] = float(op.params[1])
        if len(op.params) >= 3:
            p2[idx] = float(op.params[2])
    return codes, tgts, c1s, c2s, p0, p1, p2


def run_statevector_cpp(
    circuit: QuantumCircuit,
    shots: int = 0,
    seed: int = 42,
) -> Dict[str, Any]:
    """Exact final state of `circuit` (up to 24 qubits) and, if shots > 0, sampled counts."""
    n = circuit.num_qubits
    if n < 1 or n > 24:
        raise ValueError(f"the state-vector engine takes 1 to 24 qubits (got {n})")
    dim = 1 << n
    re = np.zeros(dim, dtype=np.float64)
    im = np.zeros(dim, dtype=np.float64)
    re[0] = 1.0
    codes, tgts, c1s, c2s, p0, p1, p2 = _pack_ops_for_sv(circuit.ops, n)
    lib = _CORE.lib

    t0 = time.perf_counter()
    _check(lib.qv_sv_run_circuit(
        int(n), re.ctypes.data_as(_DP), im.ctypes.data_as(_DP),
        codes.ctypes.data_as(_IP), tgts.ctypes.data_as(_IP), c1s.ctypes.data_as(_IP), c2s.ctypes.data_as(_IP),
        p0.ctypes.data_as(_DP), p1.ctypes.data_as(_DP), p2.ctypes.data_as(_DP), int(len(circuit.ops)),
    ), "qv_sv_run_circuit")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    counts: Optional[Dict[str, int]] = None
    if shots > 0:
        samples = np.empty(int(shots), dtype=np.uint32)
        _check(lib.qv_sv_sample_shots(int(n), re.ctypes.data_as(_DP), im.ctypes.data_as(_DP), int(shots),
                                      int(seed) & 0xFFFFFFFF, samples.ctypes.data_as(_U32P)), "qv_sv_sample_shots")
        uniq, cnt = np.unique(samples, return_counts=True)
        counts = {format(int(u), f"0{n}b"): int(c) for u, c in zip(uniq, cnt)}

    return {
        "engine": "native_statevector",
        "num_qubits": n,
        "num_ops": len(circuit.ops),
        "elapsed_ms": round(elapsed_ms, 3),
        "re": re,
        "im": im,
        "counts": counts,
    }


def pauli_expectation_cpp(num_qubits: int, re: np.ndarray, im: np.ndarray, pauli_str: str) -> float:
    """<psi|P|psi> for a Pauli string over 'I', 'X', 'Y', 'Z' listing qubit 0 first."""
    mapping = {"I": 0, "X": 1, "Y": 2, "Z": 3}
    if len(pauli_str) != num_qubits:
        raise ValueError(f"Pauli string length ({len(pauli_str)}) must equal num_qubits ({num_qubits})")
    try:
        p_arr = np.ascontiguousarray([mapping[ch.upper()] for ch in pauli_str], dtype=np.uint8)
    except KeyError as exc:
        raise ValueError(f"Pauli string may only contain I, X, Y, Z: {pauli_str!r}") from exc
    r_c = np.ascontiguousarray(re, dtype=np.float64)
    i_c = np.ascontiguousarray(im, dtype=np.float64)
    if r_c.shape != (1 << num_qubits,) or i_c.shape != r_c.shape:
        raise ValueError(f"state arrays must have length 2^{num_qubits}")
    out = ctypes.c_double(0.0)
    _check(_CORE.lib.qv_sv_pauli_expectation(int(num_qubits), r_c.ctypes.data_as(_DP), i_c.ctypes.data_as(_DP),
                                             p_arr.ctypes.data_as(_U8P), ctypes.byref(out)), "qv_sv_pauli_expectation")
    return float(out.value)


def run_stabilizer_shots_cpp(
    num_qubits: int,
    ops: Sequence[Tuple[str, int, int]],
    shots: int = 256,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Clifford circuit with measurements on the bit-packed stabilizer engine (up to 2048 qubits).

    `ops`: [(gate_name, q0, q1), ...]; one-qubit gates and ("measure", q, -1) pass q1 = -1.
    Returns the measurement record of every shot as a (shots, measurements) uint8 array.
    """
    try:
        codes = np.ascontiguousarray([STAB_OP_MAP[o[0].lower()] for o in ops], dtype=np.int32)
    except KeyError as exc:
        raise ValueError(f"the stabilizer engine does not support gate {exc.args[0]!r}") from exc
    q0 = np.ascontiguousarray([int(o[1]) for o in ops], dtype=np.int32)
    q1 = np.ascontiguousarray([int(o[2]) for o in ops], dtype=np.int32)
    n_meas = int(np.sum(codes == STAB_OP_MAP["measure"]))
    cap = max(1, n_meas)
    out_meas = np.zeros((int(shots), cap), dtype=np.uint8)
    out_n_meas = ctypes.c_int32(0)

    t0 = time.perf_counter()
    _check(_CORE.lib.qv_stab_run_shots(
        int(num_qubits), codes.ctypes.data_as(_IP), q0.ctypes.data_as(_IP), q1.ctypes.data_as(_IP), int(len(ops)),
        int(shots), int(seed) & 0xFFFFFFFF, out_meas.ctypes.data_as(_U8P), int(cap), ctypes.byref(out_n_meas),
    ), "qv_stab_run_shots")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    actual_m = int(out_n_meas.value)
    return {
        "engine": "native_stabilizer_chp",
        "num_qubits": num_qubits,
        "num_ops": len(ops),
        "shots": shots,
        "num_measurements": actual_m,
        "elapsed_ms": round(elapsed_ms, 3),
        "samples": out_meas[:, :actual_m],
    }


_MPS_PAIR_GATES = frozenset({"cx", "cnot", "cz", "crx", "cry", "crz", "swap", "iswap", "rzz", "rxx", "ryy"})


def run_mps_tensor_network_cpp(
    num_qubits: int,
    ops: Sequence[Tuple[str, int, int, float]],
    chi_max: int = 16,
) -> Dict[str, Any]:
    """Matrix product state simulation of a one-dimensional circuit (2 to 256 qubits, bond dimension <= chi_max).

    `ops`: [(gate_name, q0, q1, angle), ...]. One-qubit gates (any one-angle or fixed gate of the state-vector
    engine) pass q1 = -1; two-qubit gates (cx, cz, crx, cry, crz, swap, iswap, rzz, rxx, ryy) act on
    neighbours q0, q1 = q0 +- 1, with q0 the control of controlled gates.

    The MPS is kept in canonical form, so `bond_entanglement_entropy_bits` are the Schmidt entropies of the
    final MPS, `discarded_weight` is the summed weight of dropped Schmidt values, and
    `truncation_fidelity_bound` is a lower bound on the fidelity with the exact state (1.0: nothing dropped).
    """
    m = len(ops)
    codes = np.zeros(m, dtype=np.int32)
    q0 = np.zeros(m, dtype=np.int32)
    q1 = np.full(m, -1, dtype=np.int32)
    thetas = np.zeros(m, dtype=np.float64)
    for k, (name, a, b, ang) in enumerate(ops):
        nm = name.lower()
        if nm in _MPS_PAIR_GATES:
            if abs(int(a) - int(b)) != 1:
                raise ValueError(f"gate {k} ({name}) must act on neighbouring qubits, got ({a}, {b})")
        elif nm not in ONE_QUBIT_GATES or nm in ("u", "u2", "u3"):
            raise ValueError(f"gate {k}: the MPS engine does not support {name!r}")
        codes[k] = GATE_CODE_MAP[nm]
        q0[k], q1[k], thetas[k] = int(a), int(b), float(ang)

    z_exp = np.zeros(num_qubits, dtype=np.float64)
    bond_ent = np.zeros(max(0, num_qubits - 1), dtype=np.float64)
    bond_dims = np.zeros(max(0, num_qubits - 1), dtype=np.int32)
    fid = ctypes.c_double(1.0)
    discarded = ctypes.c_double(0.0)
    lib = _CORE.lib
    t0 = time.perf_counter()
    _check(lib.qv_mps_run_circuit(
        int(num_qubits), int(chi_max), codes.ctypes.data_as(_IP), q0.ctypes.data_as(_IP), q1.ctypes.data_as(_IP),
        thetas.ctypes.data_as(_DP), int(m), z_exp.ctypes.data_as(_DP), bond_ent.ctypes.data_as(_DP),
        bond_dims.ctypes.data_as(_IP), ctypes.byref(fid), ctypes.byref(discarded),
    ), "qv_mps_run_circuit")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "engine": "native_mps",
        "num_qubits": num_qubits,
        "chi_max": chi_max,
        "num_ops": m,
        "elapsed_ms": round(elapsed_ms, 3),
        "z_expectations": z_exp.tolist(),
        "bond_entanglement_entropy_bits": bond_ent.tolist(),
        "max_entanglement_entropy_bits": float(np.max(bond_ent)) if len(bond_ent) else 0.0,
        "bond_dimensions": [int(d) for d in bond_dims],
        "max_bond_dim_used": int(np.max(bond_dims)) if len(bond_dims) else 1,
        "discarded_weight": float(discarded.value),
        "truncation_fidelity_bound": float(fid.value),
    }


def run_density_matrix_cpp(
    circuit: QuantumCircuit,
    p_depol_1q: float = 0.001,
    p_depol_2q: float = 0.01,
    t1_us: float = 120.0,
    t2_us: float = 80.0,
    gate_1q_ns: float = 32.0,
    gate_2q_ns: float = 160.0,
    compute_ideal_fidelity: bool = True,
) -> Dict[str, Any]:
    """Exact density matrix of a noisy circuit (up to 10 qubits).

    Accepts every gate of the state-vector engine. After a one-qubit gate (except RZ and P, which are
    frame changes): one-qubit depolarizing with error probability `p_depol_1q`, then T1 and dephasing for
    `gate_1q_ns`. After a gate on k = 2 or 3 qubits: the k-qubit depolarizing channel with error
    probability `p_depol_2q` (for k = 2 the 15-Pauli channel), then T1 and dephasing for `gate_2q_ns` on
    each of its qubits. `t1_us <= 0` or `t2_us <= 0` switch the respective relaxation off.
    """
    n = circuit.num_qubits
    if n > 10:
        raise ValueError(f"Exact density-matrix simulation supports up to 10 qubits (got {n}).")
    dim = 1 << n
    rho_re = np.zeros((dim, dim), dtype=np.float64)
    rho_im = np.zeros((dim, dim), dtype=np.float64)
    rho_re[0, 0] = 1.0

    codes, tgts, c1s, c2s, p0, p1, p2 = _pack_ops_for_sv(circuit.ops, n)
    pur = ctypes.c_double(0.0)
    tr = ctypes.c_double(0.0)
    lib = _CORE.lib
    t0 = time.perf_counter()
    _check(lib.qv_dm_run_noisy_circuit(
        int(n), rho_re.ctypes.data_as(_DP), rho_im.ctypes.data_as(_DP),
        codes.ctypes.data_as(_IP), tgts.ctypes.data_as(_IP), c1s.ctypes.data_as(_IP), c2s.ctypes.data_as(_IP),
        p0.ctypes.data_as(_DP), p1.ctypes.data_as(_DP), p2.ctypes.data_as(_DP), int(len(circuit.ops)),
        float(p_depol_1q), float(p_depol_2q), float(t1_us), float(t2_us), float(gate_1q_ns), float(gate_2q_ns),
        ctypes.byref(pur), ctypes.byref(tr),
    ), "qv_dm_run_noisy_circuit")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    rho = rho_re + 1j * rho_im
    diag_probs = np.real(np.diag(rho))

    state_fidelity = None
    if compute_ideal_fidelity:
        ideal = run_statevector_cpp(circuit, shots=0)
        psi = ideal["re"] + 1j * ideal["im"]
        state_fidelity = round(float(np.real(np.vdot(psi, rho @ psi))), 6)

    vn_entropy = None
    if n <= 6:
        eigs = np.clip(np.linalg.eigvalsh(rho), 0.0, 1.0)
        pos = eigs[eigs > 1e-12]
        vn_entropy = round(float(-np.sum(pos * np.log2(pos))), 6)

    top_idx = np.argsort(-diag_probs)[:8]
    probs_top = {format(int(i), f"0{n}b"): round(float(diag_probs[i]), 5) for i in top_idx if diag_probs[i] > 1e-4}
    return {
        "engine": "native_density_matrix",
        "num_qubits": n,
        "matrix_dim": dim,
        "elapsed_ms": round(elapsed_ms, 3),
        "trace": round(float(tr.value), 10),
        "purity": round(float(pur.value), 6),
        "von_neumann_entropy_bits": vn_entropy,
        "state_fidelity_vs_ideal": state_fidelity,
        "top_probabilities": probs_top,
        "rho": rho,
    }


def run_surface_code_monte_carlo_cpp(
    hz_mat: np.ndarray,
    logical_z: np.ndarray,
    p_error: float,
    num_trials: int = 5000,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Logical error rate of a surface code under independent X errors with perfect syndrome measurement.

    Both decoders see the same errors: exact minimum-weight perfect matching (`mwpm_*`) and Union-Find (`uf_*`).
    `hz_mat` is the (checks x qubits) matrix, at most two ones per column.
    """
    h, l = _checks_and_logical(hz_mat, logical_z)
    m_fails, u_fails = ctypes.c_int32(0), ctypes.c_int32(0)
    m_us, u_us = ctypes.c_double(0.0), ctypes.c_double(0.0)
    t0 = time.perf_counter()
    _check(_CORE.lib.qv_surface_code_monte_carlo(
        int(h.shape[1]), int(h.shape[0]), h.ctypes.data_as(_U8P), l.ctypes.data_as(_U8P), float(p_error),
        int(num_trials), int(seed), ctypes.byref(m_fails), ctypes.byref(u_fails), ctypes.byref(m_us),
        ctypes.byref(u_us),
    ), "qv_surface_code_monte_carlo")
    wall_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "engine": "native_surface_code_monte_carlo",
        "noise_model": "code capacity: independent X errors, perfect syndrome measurement",
        "num_trials": int(num_trials),
        "p_error": float(p_error),
        "mwpm_failures": int(m_fails.value),
        "uf_failures": int(u_fails.value),
        "mwpm_logical_error_rate": int(m_fails.value) / num_trials,
        "uf_logical_error_rate": int(u_fails.value) / num_trials,
        "mwpm_ci95": binomial_ci95(int(m_fails.value), num_trials),
        "uf_ci95": binomial_ci95(int(u_fails.value), num_trials),
        "mwpm_avg_decode_us": round(float(m_us.value), 3),
        "uf_avg_decode_us": round(float(u_us.value), 3),
        "elapsed_ms": round(wall_ms, 3),
    }


def run_phenomenological_qec_cpp(
    hz_mat: np.ndarray,
    logical_z: np.ndarray,
    rounds: int = 3,
    p_data: float = 0.015,
    p_meas: float = 0.015,
    num_trials: int = 4000,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Logical error rate of a surface code whose syndrome is measured `rounds` times with errors.

    Phenomenological noise: per round every qubit gets an X error with probability `p_data` and every check
    outcome is wrong with probability `p_meas`; a last perfect round closes the history. No gates are modelled,
    so this is not circuit-level noise. Decoder: exact minimum-weight perfect matching in space and time.
    """
    h, l = _checks_and_logical(hz_mat, logical_z)
    fails = ctypes.c_int32(0)
    avg_def, avg_us = ctypes.c_double(0.0), ctypes.c_double(0.0)
    t0 = time.perf_counter()
    _check(_CORE.lib.qv_phenomenological_qec_monte_carlo(
        int(h.shape[1]), int(h.shape[0]), h.ctypes.data_as(_U8P), l.ctypes.data_as(_U8P), int(rounds),
        float(p_data), float(p_meas), int(num_trials), int(seed), ctypes.byref(fails), ctypes.byref(avg_def),
        ctypes.byref(avg_us),
    ), "qv_phenomenological_qec_monte_carlo")
    wall_ms = (time.perf_counter() - t0) * 1000.0
    rate = int(fails.value) / num_trials
    # A round flips the logical bit with probability q: rate = (1 - (1 - 2q)^rounds) / 2.
    per_round = 0.5 * (1.0 - (1.0 - 2.0 * rate) ** (1.0 / rounds)) if rate < 0.5 else 0.5
    return {
        "engine": "native_phenomenological_qec",
        "noise_model": "phenomenological: data and measurement errors, no gate errors",
        "rounds": int(rounds),
        "p_data": float(p_data),
        "p_meas": float(p_meas),
        "num_trials": int(num_trials),
        "failures": int(fails.value),
        "logical_error_rate_total": rate,
        "logical_error_rate_ci95": binomial_ci95(int(fails.value), num_trials),
        "logical_error_rate_per_round": per_round,
        "avg_detection_events": round(float(avg_def.value), 3),
        "avg_decode_us": round(float(avg_us.value), 3),
        "elapsed_ms": round(wall_ms, 3),
    }


def mwpm_decode_cpp(
    hz_mat: np.ndarray,
    logical_z: np.ndarray,
    events: np.ndarray,
    w_space: float = 1.0,
    w_time: float = 1.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Decode given detection events with exact minimum-weight perfect matching.

    `events` has shape (shots, layers, checks) or (shots, checks) for a single round. Returns, per shot, the
    weight of the best correction (w_space per qubit, w_time per repeated wrong measurement) and whether it
    flips the logical operator.
    """
    h, l = _checks_and_logical(hz_mat, logical_z)
    ev = np.ascontiguousarray(events, dtype=np.uint8)
    if ev.ndim == 2:
        ev = ev[:, None, :]
    if ev.ndim != 3 or ev.shape[2] != h.shape[0]:
        raise ValueError(f"events must have shape (shots, layers, {h.shape[0]})")
    weight = np.zeros(ev.shape[0], dtype=np.float64)
    flip = np.zeros(ev.shape[0], dtype=np.uint8)
    _check(_CORE.lib.qv_mwpm_decode(
        int(h.shape[1]), int(h.shape[0]), h.ctypes.data_as(_U8P), l.ctypes.data_as(_U8P), int(ev.shape[1]),
        float(w_space), float(w_time), ev.ctypes.data_as(_U8P), int(ev.shape[0]), weight.ctypes.data_as(_DP),
        flip.ctypes.data_as(_U8P),
    ), "qv_mwpm_decode")
    return weight, flip.astype(bool)


def min_cost_perfect_matching_cpp(cost: np.ndarray) -> Tuple[List[int], int]:
    """Minimum-cost perfect matching of a complete graph with a symmetric matrix of non-negative integer costs.

    Returns (partner of every vertex, total cost). Edmonds' blossom algorithm, exact, 2 to 512 vertices.
    """
    c = np.ascontiguousarray(cost, dtype=np.int64)
    if c.ndim != 2 or c.shape[0] != c.shape[1]:
        raise ValueError("cost must be a square matrix")
    n = int(c.shape[0])
    partner = np.zeros(n, dtype=np.int32)
    total = ctypes.c_int64(0)
    _check(_CORE.lib.qv_min_cost_perfect_matching(n, c.ctypes.data_as(_I64P), partner.ctypes.data_as(_IP),
                                                  ctypes.byref(total)), "qv_min_cost_perfect_matching")
    return [int(v) for v in partner], int(total.value)


def run_qldpc_bposd_cpp(
    h_mat: np.ndarray,
    l_mat: np.ndarray,
    p_error: float = 0.03,
    max_bp_iters: int = 40,
    enable_osd: bool = True,
    num_trials: int = 1000,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Logical error rate of a quantum LDPC code (up to 300 qubits) under independent X errors, perfect syndrome.

    Decoder: min-sum belief propagation and, when that misses the syndrome and `enable_osd`, ordered statistics
    decoding with a combination sweep. A trial fails if any of the logical operators in `l_mat` ends up flipped.
    """
    h = np.ascontiguousarray(h_mat, dtype=np.uint8)
    l = np.ascontiguousarray(l_mat, dtype=np.uint8)
    if h.ndim != 2 or l.ndim != 2 or l.shape[1] != h.shape[1]:
        raise ValueError("h_mat must be (checks x qubits) and l_mat (logical operators x qubits)")
    fails, decoded, bp_ok = ctypes.c_int32(0), ctypes.c_int32(0), ctypes.c_int32(0)
    avg_us = ctypes.c_double(0.0)
    t0 = time.perf_counter()
    _check(_CORE.lib.qv_qldpc_bposd_monte_carlo(
        int(h.shape[0]), int(h.shape[1]), int(l.shape[0]), h.ctypes.data_as(_U8P), l.ctypes.data_as(_U8P),
        float(p_error), int(max_bp_iters), 1 if enable_osd else 0, int(num_trials), int(seed),
        ctypes.byref(fails), ctypes.byref(decoded), ctypes.byref(bp_ok), ctypes.byref(avg_us),
    ), "qv_qldpc_bposd_monte_carlo")
    wall_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "engine": "native_qldpc_bp_osd" if enable_osd else "native_qldpc_bp",
        "noise_model": "code capacity: independent X errors, perfect syndrome measurement",
        "num_trials": int(num_trials),
        "p_error": float(p_error),
        "failures": int(fails.value),
        "logical_block_error_rate": int(fails.value) / num_trials,
        "logical_block_error_rate_ci95": binomial_ci95(int(fails.value), num_trials),
        "decoded_trials": int(decoded.value),
        "bp_converged": int(bp_ok.value),
        "bp_convergence_rate": int(bp_ok.value) / decoded.value if decoded.value else None,
        "avg_decode_us": round(float(avg_us.value), 3),
        "elapsed_ms": round(wall_ms, 3),
    }


def _ansatz_params(num_qubits: int, num_layers: int, use_rz: bool) -> int:
    return num_layers * (2 * num_qubits if use_rz else num_qubits) + num_qubits


def vqe_energy_and_gradient_cpp(
    num_qubits: int,
    pauli_hamiltonian: Mapping[str, float],
    params: Sequence[float],
    num_layers: int = 3,
    use_rz: bool = False,
) -> Tuple[float, np.ndarray]:
    """Energy of the VQE ansatz at `params` and its gradient by the parameter-shift rule (no sampling)."""
    coeffs, codes = _pauli_terms(num_qubits, pauli_hamiltonian)
    x = np.ascontiguousarray(params, dtype=np.float64)
    if x.shape != (_ansatz_params(num_qubits, num_layers, use_rz),):
        raise ValueError(f"the ansatz has {_ansatz_params(num_qubits, num_layers, use_rz)} parameters, got {x.shape}")
    energy = ctypes.c_double(0.0)
    grad = np.zeros_like(x)
    _check(_CORE.lib.qv_vqa_energy_and_grad(
        int(num_qubits), int(num_layers), 1 if use_rz else 0, x.ctypes.data_as(_DP), len(coeffs),
        coeffs.ctypes.data_as(_DP), codes.ctypes.data_as(_U8P), ctypes.byref(energy), grad.ctypes.data_as(_DP),
    ), "qv_vqa_energy_and_grad")
    return float(energy.value), grad


def run_vqa_vqe_adam_cpp(
    num_qubits: int,
    pauli_hamiltonian: Mapping[str, float],
    num_layers: int = 3,
    use_rz: bool = False,
    learning_rate: float = 0.08,
    max_iters: int = 120,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Variational quantum eigensolver on an exact state vector (1 to 14 qubits).

    Layers of RY (and RZ) rotations with CZ gates between neighbours, exact energies, parameter-shift gradients,
    Adam. `optimized_energy` is an upper bound on the ground energy; compare it with an exact value
    (`run_lanczos_pauli_cpp`) to see how good it is.
    """
    coeffs, codes = _pauli_terms(num_qubits, pauli_hamiltonian)
    n_params = _ansatz_params(num_qubits, num_layers, use_rz)
    if max_iters < 1:
        raise ValueError("max_iters must be positive")
    params = np.random.default_rng(seed).uniform(-0.35, 0.35, size=n_params)
    hist = np.zeros(int(max_iters), dtype=np.float64)
    best_e = ctypes.c_double(0.0)
    t0 = time.perf_counter()
    _check(_CORE.lib.qv_vqa_optimize_vqe_adam(
        int(num_qubits), int(num_layers), 1 if use_rz else 0, len(coeffs), coeffs.ctypes.data_as(_DP),
        codes.ctypes.data_as(_U8P), float(learning_rate), int(max_iters), params.ctypes.data_as(_DP),
        hist.ctypes.data_as(_DP), ctypes.byref(best_e),
    ), "qv_vqa_optimize_vqe_adam")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "engine": "native_vqe_parameter_shift_adam",
        "num_qubits": num_qubits,
        "num_layers": num_layers,
        "num_params": n_params,
        "num_pauli_terms": len(coeffs),
        "max_iters": max_iters,
        "energy_evaluations": max_iters * (1 + 2 * n_params) + 1,
        "initial_energy": float(hist[0]),
        "optimized_energy": float(best_e.value),
        "energy_history": hist.tolist(),
        "parameters": params.tolist(),
        "elapsed_ms": round(elapsed_ms, 3),
    }


_MPO_GATES = frozenset({"x", "y", "z", "h", "s", "sdg", "t", "tdg", "sx", "rx", "ry", "rz", "cx", "cz", "rzz"})


def run_mpo_noisy_cpp(
    num_qubits: int,
    ops: Sequence[Tuple[str, Tuple[int, ...], float]],
    chi_max: int = 16,
    p_depol_1q: float = 0.002,
    p_depol_2q: float = 0.012,
    t1_us: float = 120.0,
    t2_us: float = 95.0,
    gate_1q_ns: float = 25.0,
    gate_2q_ns: float = 120.0,
) -> Dict[str, Any]:
    """Noisy one-dimensional circuit as a matrix product operator (2 to 128 qubits, bond dimension <= chi_max).

    Same noise as `run_density_matrix_cpp`. `ops`: [(gate, (q0,) or (q0, q1), angle), ...] with neighbouring
    qubits for cx, cz, rzz. The result is exact while `truncated_weight` is 0; otherwise it is an approximation
    and should be compared with a larger `chi_max`.
    """
    m = len(ops)
    op_codes = np.zeros(m, dtype=np.int32)
    q0 = np.zeros(m, dtype=np.int32)
    q1 = np.full(m, -1, dtype=np.int32)
    thetas = np.zeros(m, dtype=np.float64)
    for idx, (nm, qs, ang) in enumerate(ops):
        if nm.lower() not in _MPO_GATES:
            raise ValueError(f"gate {idx}: the MPO engine does not support {nm!r}")
        op_codes[idx] = GATE_CODE_MAP[nm.lower()]
        q0[idx] = int(qs[0])
        q1[idx] = int(qs[1]) if len(qs) > 1 else -1
        thetas[idx] = float(ang)
    if num_qubits < 2:
        raise ValueError("the MPO engine needs at least 2 qubits")

    out_z = np.zeros(num_qubits, dtype=np.float64)
    out_zz = np.zeros(num_qubits - 1, dtype=np.float64)
    out_dims = np.zeros(num_qubits - 1, dtype=np.int32)
    trace, purity, cut = ctypes.c_double(0.0), ctypes.c_double(0.0), ctypes.c_double(0.0)
    t0 = time.perf_counter()
    _check(_CORE.lib.qv_mpo_run_noisy_circuit(
        int(num_qubits), int(chi_max), op_codes.ctypes.data_as(_IP), q0.ctypes.data_as(_IP), q1.ctypes.data_as(_IP),
        thetas.ctypes.data_as(_DP), int(m), float(p_depol_1q), float(p_depol_2q), float(t1_us), float(t2_us),
        float(gate_1q_ns), float(gate_2q_ns), out_z.ctypes.data_as(_DP), out_zz.ctypes.data_as(_DP),
        out_dims.ctypes.data_as(_IP), ctypes.byref(trace), ctypes.byref(purity), ctypes.byref(cut),
    ), "qv_mpo_run_noisy_circuit")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "engine": "native_mpo",
        "num_qubits": num_qubits,
        "chi_max": chi_max,
        "num_ops": m,
        "trace": float(trace.value),
        "purity": float(purity.value),
        "truncated_weight": float(cut.value),
        "max_bond_dim_used": int(np.max(out_dims)),
        "bond_dimensions": out_dims.tolist(),
        "z_expectations": out_z.tolist(),
        "zz_correlators": out_zz.tolist(),
        "elapsed_ms": round(elapsed_ms, 3),
    }


def run_tebd_spin_chain_cpp(
    num_qubits: int = 32,
    chi_max: int = 16,
    init_mode: int = 0,
    j_xy: float = 1.0,
    j_z: float = 0.5,
    h_x: float = 0.0,
    dt: float = 0.1,
    num_steps: int = 35,
) -> Dict[str, Any]:
    """Real-time evolution of an open spin chain (4 to 64 spins) by second-order TEBD on a matrix product state.

    H = sum_q [J_xy (XX + YY)/2 + J_z ZZ] + h_x sum_q X. `init_mode` 0 starts from one flipped spin at site n//2,
    1 from the Neel state 0101... Two approximations: the Trotter step (error ~ dt^2) and the bond dimension
    (`truncation_fidelity_bound` is a lower bound on the fidelity with the untruncated Trotter state).

    `rms_spread_sites` (one flipped spin, h_x = 0) is the root-mean-square distance of the flipped spin from its
    start. In the bulk J_z plays no role for a single flipped spin and the distance grows as sqrt(2) |J_xy| t.
    """
    n, steps = int(num_qubits), int(num_steps)
    if not 4 <= n <= 64 or not 1 <= steps <= 1000:
        raise ValueError("TEBD takes 4 to 64 spins and 1 to 1000 steps")
    z_grid = np.zeros((steps + 1, n), dtype=np.float64)
    mid_ent = np.zeros(steps + 1, dtype=np.float64)
    fid, cut, max_b = ctypes.c_double(0.0), ctypes.c_double(0.0), ctypes.c_int32(0)
    t0 = time.perf_counter()
    _check(_CORE.lib.qv_tebd_spin_chain_dynamics(
        n, int(chi_max), int(init_mode), float(j_xy), float(j_z), float(h_x), float(dt), steps,
        z_grid.ctypes.data_as(_DP), mid_ent.ctypes.data_as(_DP), ctypes.byref(fid), ctypes.byref(cut),
        ctypes.byref(max_b),
    ), "qv_tebd_spin_chain_dynamics")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    flipped = 0.5 * (1.0 - z_grid)  # probability of finding spin q flipped
    rms: Optional[List[float]] = None
    if init_mode == 0 and h_x == 0.0:
        dist2 = (np.arange(n, dtype=np.float64) - n // 2) ** 2
        rms = np.sqrt(flipped @ dist2 / flipped.sum(axis=1)).tolist()
    stride = max(1, steps // 20)
    return {
        "engine": "native_tebd",
        "num_qubits": n,
        "chi_max": int(chi_max),
        "initial_state": "one flipped spin" if init_mode == 0 else "Neel state",
        "hamiltonian": {"j_xy": float(j_xy), "j_z": float(j_z), "h_x": float(h_x)},
        "dt": float(dt),
        "num_steps": steps,
        "max_bond_dim_used": int(max_b.value),
        "discarded_weight": float(cut.value),
        "truncation_fidelity_bound": float(fid.value),
        "total_magnetization_drift": float(np.max(np.abs(z_grid.sum(axis=1) - z_grid[0].sum()))) if h_x == 0.0 else None,
        "times": [round(k * float(dt), 12) for k in range(steps + 1)],
        "rms_spread_sites": rms,
        "rms_spread_speed": (rms[-1] - rms[0]) / (steps * float(dt)) if rms is not None else None,
        "mid_bond_entropy_bits": mid_ent.tolist(),
        "max_mid_bond_entropy_bits": float(np.max(mid_ent)),
        "heatmap_times": [round(k * float(dt), 12) for k in range(0, steps + 1, stride)],
        "flip_probability_heatmap": np.round(flipped[::stride], 6).tolist(),
        "elapsed_ms": round(elapsed_ms, 3),
        "z_grid": z_grid,
    }


def run_lanczos_pauli_cpp(
    num_qubits: int,
    pauli_hamiltonian: Mapping[str, float],
    max_krylov_dim: int = 80,
    max_matvecs: int = 4000,
    tol: float = 1e-9,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Up to four lowest distinct eigenvalues of H = sum c_k P_k by thick-restart Lanczos (3 to 16 qubits).

    Keys of `pauli_hamiltonian` are Pauli strings, character q acting on qubit q. Every eigenvalue comes
    with its residual norm ||H u - E u|| and a `converged` flag (residual <= tol * max(1, sum |c_k|)).
    An unconverged value is still an upper bound that lies within its residual norm of an eigenvalue.
    """
    if not 3 <= int(num_qubits) <= 16:
        raise ValueError("run_lanczos_pauli_cpp needs 3 to 16 qubits")
    coeffs, p_codes = _pauli_terms(int(num_qubits), pauli_hamiltonian)
    n_terms = len(coeffs)

    evals = np.zeros(4, dtype=np.float64)
    residuals = np.zeros(4, dtype=np.float64)
    converged = np.zeros(4, dtype=np.int32)
    z_ground = np.zeros(num_qubits, dtype=np.float64)
    info = np.zeros(2, dtype=np.int32)
    t0 = time.perf_counter()
    _check(_CORE.lib.qv_lanczos_pauli(
        int(num_qubits), n_terms, coeffs.ctypes.data_as(_DP),
        p_codes.ctypes.data_as(_U8P),
        int(max_krylov_dim), int(max_matvecs), float(tol), int(seed),
        evals.ctypes.data_as(_DP), residuals.ctypes.data_as(_DP), converged.ctypes.data_as(_IP),
        z_ground.ctypes.data_as(_DP), info.ctypes.data_as(_IP),
    ), "qv_lanczos_pauli")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    k = int(info[0])
    return {
        "engine": "native_lanczos",
        "num_qubits": int(num_qubits),
        "hilbert_dim": 1 << int(num_qubits),
        "num_pauli_terms": n_terms,
        "eigenvalues": evals[:k].tolist(),
        "residual_norms": residuals[:k].tolist(),
        "converged": [bool(v) for v in converged[:k]],
        "ground_energy": float(evals[0]),
        "ground_energy_converged": bool(converged[0]),
        "ground_z": z_ground.tolist(),
        "matvecs": int(info[1]),
        "elapsed_ms": round(elapsed_ms, 3),
    }


def run_grover_pow_preimage_cpp(
    n_qubits: int = 12,
    zero_bits: int = 8,
    seed: int = 20261209,
    max_iterations: int = 28,
    max_winners: int = 10,
) -> Dict[str, Any]:
    """Grover search on an exact state vector of 4 to 16 qubits.

    Marked are the inputs whose toy 32-bit hash starts with `zero_bits` zero bits: proof of work in miniature.
    The hash is a small invertible mixing function, not SHA-256, and the oracle is a table lookup, so the counts
    below are oracle calls; they say nothing about the cost of a real hash circuit.
    """
    nq, k_max, mw = int(n_qubits), int(max_iterations), int(max_winners)
    if not 1 <= k_max <= 1000 or not 1 <= mw <= 65536:
        raise ValueError("max_iterations must be 1 to 1000 and max_winners 1 to 65536")
    quantum = np.zeros(k_max + 1, dtype=np.float64)
    classical = np.zeros(k_max + 1, dtype=np.float64)
    inputs = np.zeros(mw, dtype=np.int32)
    hashes = np.zeros(mw, dtype=np.uint32)
    probs = np.zeros(mw, dtype=np.float64)
    ints = np.zeros(4, dtype=np.int32)
    dbls = np.zeros(4, dtype=np.float64)
    t0 = time.perf_counter()
    _check(_CORE.lib.qv_grover_pow_preimage(
        nq, int(zero_bits), int(seed) & 0xFFFFFFFF, k_max, quantum.ctypes.data_as(_DP), classical.ctypes.data_as(_DP),
        mw, inputs.ctypes.data_as(_IP), hashes.ctypes.data_as(_U32P), probs.ctypes.data_as(_DP),
        ints.ctypes.data_as(_IP), dbls.ctypes.data_as(_DP),
    ), "qv_grover_pow_preimage")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    big_n, m, k_best, written = (int(v) for v in ints)
    success = float(dbls[1])
    winners = [{
        "input": int(inputs[i]),
        "hash_hex": f"0x{int(hashes[i]):08X}",
        "hash_bits": format(int(hashes[i]), "032b"),
        "probability": float(probs[i]),
    } for i in range(written)]
    return {
        "engine": "native_grover",
        "n_qubits": nq,
        "zero_bits": int(zero_bits),
        "seed": int(seed),
        "search_space_N": big_n,
        "marked_items_M": m,
        "best_iteration": k_best,
        "success_probability": success,
        "single_guess_probability": float(dbls[0]),
        # Oracle calls until the first hit: Grover runs of k* calls plus one to check the answer, repeated on
        # failure; random guessing without repetition needs (N + 1) / (M + 1) on average.
        "expected_oracle_calls_grover": (k_best + 1) / success if m else None,
        "expected_oracle_calls_classical": (big_n + 1) / (m + 1) if m else None,
        "max_deviation_from_formula": float(dbls[2]),
        "norm_error": float(dbls[3]),
        "trajectory": [{"iteration": k, "success_probability": float(quantum[k]),
                        "classical_probability": float(classical[k])} for k in range(k_max + 1)],
        "winners": winners,
        "elapsed_ms": round(elapsed_ms, 3),
    }
