"""Compare QuantumVista's engines with independent tools.

    pip install -r tests/reference/requirements.txt
    python tests/reference/run_reference.py --out DIR

Writes DIR/simulator.json and DIR/simulator.md. Every input is seeded and no dates or timings are written, so a
second run gives the same files. The exit code is 1 if a comparison exceeds its limit.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))      # tests/: the NumPy reference and test helpers
sys.path.insert(0, str(HERE.parents[1]))  # the package itself, if it is not installed

import numpy_reference as ref  # noqa: E402
from quantumvista import QuantumCircuit, to_qasm2  # noqa: E402
from quantumvista.qec import get_bb_qldpc_code, get_surface_code  # noqa: E402
from quantumvista.runner import circuit_to_mps_ops  # noqa: E402
from quantumvista.runtime.batch_runtime import clifford_ops  # noqa: E402
from quantumvista.simulators.cpp_engine import (  # noqa: E402
    mwpm_decode_cpp, run_density_matrix_cpp, run_grover_pow_preimage_cpp, run_lanczos_pauli_cpp,
    run_mpo_noisy_cpp, run_mps_tensor_network_cpp, run_phenomenological_qec_cpp, run_qldpc_bposd_cpp,
    run_stabilizer_shots_cpp, run_statevector_cpp, vqe_energy_and_gradient_cpp,
)
from quantumvista.verticals.spin_models import heisenberg_chain, ising_2d  # noqa: E402

ONE = ("h", "x", "y", "z", "s", "sdg", "t", "tdg", "sx", "sxdg", "rx", "ry", "rz", "p", "u2", "u3")
TWO = ("cx", "cy", "cz", "ch", "cp", "crx", "cry", "crz", "cu3", "swap", "iswap", "rzz", "rxx", "ryy")
NPAR = {"rx": 1, "ry": 1, "rz": 1, "p": 1, "cp": 1, "crx": 1, "cry": 1, "crz": 1, "rzz": 1, "rxx": 1, "ryy": 1,
        "u2": 2, "u3": 3, "cu3": 3}


def random_circuit(n: int, gates: int, seed: int) -> QuantumCircuit:
    rng = np.random.default_rng(seed)
    qc = QuantumCircuit(n)
    for _ in range(gates):
        pool = ONE + (TWO if n > 1 else ()) + (("ccx", "cswap") if n > 2 else ())
        name = pool[int(rng.integers(len(pool)))]
        width = 1 if name in ONE else 3 if name in ("ccx", "cswap") else 2
        qubits = [int(q) for q in rng.choice(n, width, replace=False)]
        getattr(qc, name)(*(float(a) for a in rng.uniform(-7, 7, NPAR.get(name, 0))), *qubits)
    return qc


def native_state(qc: QuantumCircuit) -> np.ndarray:
    run = run_statevector_cpp(qc)
    return run["re"] + 1j * run["im"]


def phase_aligned_diff(a: np.ndarray, b: np.ndarray) -> float:
    overlap = np.vdot(a, b)
    return float(np.max(np.abs(a * (overlap / abs(overlap)) - b)))


def gf2_rank(rows: np.ndarray) -> int:
    m = rows.copy() % 2
    rank = 0
    for col in range(m.shape[1]):
        pivot = np.nonzero(m[rank:, col])[0]
        if len(pivot) == 0:
            continue
        m[[rank, rank + pivot[0]]] = m[[rank + pivot[0], rank]]
        m[(m[:, col] == 1) & (np.arange(len(m)) != rank)] ^= m[rank]
        rank += 1
        if rank == len(m):
            break
    return rank


# ---- the comparisons ---------------------------------------------------------------------------------------


def statevector_vs_qiskit() -> Dict[str, Any]:
    import qiskit
    from qiskit import qasm2
    from qiskit.quantum_info import Statevector

    worst, cases = 0.0, 0
    for seed in range(40):
        qc = random_circuit(2 + seed % 7, 60, seed)
        theirs = Statevector(qasm2.loads(to_qasm2(qc), custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)).data
        worst, cases = max(worst, phase_aligned_diff(native_state(qc), theirs)), cases + 1
    return dict(engine="state vector", tool=f"Qiskit {qiskit.__version__}", what=(
        "amplitudes of random circuits with every gate, exported as OpenQASM 2 and read by Qiskit"),
        cases=cases, diff=worst, limit=1e-12)


def stabilizer_vs_stim() -> Dict[str, Any]:
    import stim

    names = {"h": "H", "s": "S", "sdg": "S_DAG", "x": "X", "y": "Y", "z": "Z", "cx": "CX", "cz": "CZ"}
    mismatches, cases, shots = 0, 0, 400
    for seed in range(20):
        rng = np.random.default_rng(seed)
        n = int(rng.integers(10, 201))
        qc = QuantumCircuit(n)
        for _ in range(4 * n):
            name = ("h", "s", "sdg", "x", "y", "z", "cx", "cz")[int(rng.integers(8))]
            getattr(qc, name)(*(int(q) for q in rng.choice(n, 2 if name in ("cx", "cz") else 1, replace=False)))
        ops = clifford_ops(qc)
        ours = run_stabilizer_shots_cpp(n, ops + [("measure", q, -1) for q in range(n)], shots, seed)["samples"]
        circuit = stim.Circuit()
        for name, a, b in ops:
            circuit.append(names[name], [a] if b < 0 else [a, b])
        circuit.append("M", range(n))
        theirs = circuit.compile_sampler(seed=seed).sample(shots).astype(np.uint8)
        # Both sample a uniform distribution over an affine subspace of {0,1}^n: compare the subspaces.
        v_ours, v_theirs = ours ^ ours[0], theirs ^ theirs[0]
        r_ours, r_theirs = gf2_rank(v_ours), gf2_rank(v_theirs)
        r_joint = gf2_rank(np.vstack([v_ours, v_theirs, (ours[0] ^ theirs[0])[None, :]]))
        mismatches += int(r_ours != r_theirs or r_joint != r_theirs)
        cases += 1
    return dict(engine="stabilizer", tool=f"Stim {stim.__version__}", what=(
        "set of possible outcomes (affine subspace spanned by 400 shots) of random Clifford circuits on 10 to "
        "200 qubits; difference = circuits where the sets differ"), cases=cases, diff=mismatches, limit=0)


def density_matrix_vs_numpy() -> Dict[str, Any]:
    worst, cases = 0.0, 0
    for seed in range(12):
        rng = np.random.default_rng(100 + seed)
        qc = random_circuit(3 + seed % 3, 25, 100 + seed)
        p1, p2 = float(rng.uniform(0, 0.02)), float(rng.uniform(0, 0.06))
        t1 = float(rng.uniform(20, 120))
        t2, g1, g2 = float(rng.uniform(5, 2 * t1)), float(rng.uniform(10, 60)), float(rng.uniform(100, 400))
        rho = run_density_matrix_cpp(qc, p_depol_1q=p1, p_depol_2q=p2, t1_us=t1, t2_us=t2, gate_1q_ns=g1,
                                     gate_2q_ns=g2)["rho"]
        worst = max(worst, float(np.max(np.abs(rho - ref.noisy_density_matrix(qc, p1, p2, t1, t2, g1, g2)))))
        cases += 1
    return dict(engine="density matrix", tool=f"NumPy {np.__version__}", what=(
        "density matrix of random noisy circuits, against explicit Kraus sums (depolarizing, T1, dephasing)"),
        cases=cases, diff=worst, limit=1e-12)


def mpo_vs_numpy() -> Dict[str, Any]:
    worst, cases = 0.0, 0
    for seed in range(6):
        rng = np.random.default_rng(200 + seed)
        n, ops, qc = 6, [], QuantumCircuit(6)
        for layer in range(4):
            for q in range(n):
                name = ("rx", "ry", "rz", "h", "t", "sx")[int(rng.integers(6))]
                angle = float(rng.uniform(-2, 2)) if name in ("rx", "ry", "rz") else 0.0
                ops.append((name, (q,), angle))
                getattr(qc, name)(*([angle] if name in ("rx", "ry", "rz") else []), q)
            for q in range(layer % 2, n - 1, 2):
                name = ("cx", "cz", "rzz")[int(rng.integers(3))]
                angle = float(rng.uniform(-2, 2)) if name == "rzz" else 0.0
                ops.append((name, (q, q + 1), angle))
                getattr(qc, name)(*([angle] if name == "rzz" else []), q, q + 1)
        kw = dict(p_depol_1q=0.004, p_depol_2q=0.03, t1_us=60.0, t2_us=45.0, gate_1q_ns=35.0, gate_2q_ns=200.0)
        mpo = run_mpo_noisy_cpp(n, ops, chi_max=64, **kw)
        rho = ref.noisy_density_matrix(qc, 0.004, 0.03, 60.0, 45.0, 35.0, 200.0)
        p = np.real(np.diag(rho))
        idx = np.arange(1 << n)
        z = np.array([np.sum(p * np.where((idx >> q) & 1, -1.0, 1.0)) for q in range(n)])
        worst = max(worst, float(np.max(np.abs(np.array(mpo["z_expectations"]) - z))),
                    abs(mpo["purity"] - float(np.real(np.trace(rho @ rho)))))
        cases += 1
    return dict(engine="noisy MPO", tool=f"NumPy {np.__version__}", what=(
        "<Z> of every qubit and purity of noisy one-dimensional circuits without truncation, against Kraus sums"),
        cases=cases, diff=worst, limit=1e-9)


def mps_vs_numpy() -> Dict[str, Any]:
    worst, cases = 0.0, 0
    for seed in range(8):
        rng = np.random.default_rng(300 + seed)
        n = 10
        qc = QuantumCircuit(n)
        for layer in range(8):
            for q in range(n):
                qc.ry(float(rng.uniform(-3, 3)), q).rz(float(rng.uniform(-3, 3)), q)
            for q in range(layer % 2, n - 1, 2):
                [qc.cx, qc.cz][int(rng.integers(2))](q, q + 1)
        psi = ref.run_circuit(qc)
        run = run_mps_tensor_network_cpp(n, circuit_to_mps_ops(qc), chi_max=32)
        worst = max(worst, float(np.max(np.abs(np.array(run["bond_entanglement_entropy_bits"])
                                               - ref.schmidt_entropies_bits(psi, n)))),
                    float(np.max(np.abs(np.array(run["z_expectations"]) - ref.z_expectations(psi, n)))))
        cases += 1
    return dict(engine="MPS", tool=f"NumPy {np.__version__}", what=(
        "Schmidt entropy of every bond and <Z> of every qubit, 10-qubit random circuits, against the full state"),
        cases=cases, diff=worst, limit=1e-10)


def tebd_vs_numpy() -> Dict[str, Any]:
    import test_tebd as tt
    from quantumvista.simulators.cpp_engine import run_tebd_spin_chain_cpp

    worst, cases, n, t, steps = 0.0, 0, 8, 0.8, 64
    for mode, jxy, jz, hx in tt.CASES:
        want = tt.magnetisation(tt.exact(n, mode, jxy, jz, hx, t), n)
        run = run_tebd_spin_chain_cpp(n, chi_max=16, init_mode=mode, j_xy=jxy, j_z=jz, h_x=hx, dt=t / steps,
                                      num_steps=steps)
        worst, cases = max(worst, float(np.max(np.abs(np.asarray(run["z_grid"])[-1] - want)))), cases + 1
    return dict(engine="TEBD spin chain", tool=f"NumPy {np.__version__}", what=(
        "<Z> of 8 spins after t = 0.8 in 64 second-order Trotter steps, against exp(-iHt); the difference is the "
        "Trotter error"), cases=cases, diff=worst, limit=1e-3)


def lanczos_vs_numpy() -> Dict[str, Any]:
    rng = np.random.default_rng(400)
    models = [({"".join(rng.choice(list("IXYZ"), n)): float(rng.normal()) for _ in range(3 * n)}, n)
              for n in (4, 6, 8, 10) for _ in range(2)]
    models += [(heisenberg_chain(10), 10), (ising_2d(3, 3, 1.0, 1.0), 9)]
    worst = 0.0
    for terms, n in models:
        run = run_lanczos_pauli_cpp(n, terms)
        levels = np.unique(np.round(np.linalg.eigvalsh(ref.pauli_hamiltonian_matrix(terms)), 8))
        k = len(run["eigenvalues"])
        worst = max(worst, float(np.max(np.abs(np.array(run["eigenvalues"]) - levels[:k]))))
    return dict(engine="Lanczos", tool=f"NumPy {np.__version__}", what=(
        "lowest distinct eigenvalues of random Pauli sums and two spin models (4 to 10 qubits), against dense "
        "diagonalisation"), cases=len(models), diff=worst, limit=1e-7)


def vqe_vs_numpy() -> Dict[str, Any]:
    import test_algorithms_exact as ta

    worst, cases = 0.0, 0
    for seed, n in enumerate((3, 4, 5, 6)):
        layers = 2
        terms = {**ta.tfim(n, 1.0, 0.7), "XY" + "I" * (n - 2): 0.3}
        h = ta.dense(n, terms)
        params = np.random.default_rng(500 + seed).uniform(-2, 2, n * (layers + 1))

        def energy(x):
            psi = ta.ansatz_state(n, layers, x)
            return float(np.real(np.conj(psi) @ h @ psi))

        e, grad = vqe_energy_and_gradient_cpp(n, terms, params, num_layers=layers)
        fd = [(energy(params + d) - energy(params - d)) / 2e-5 for d in np.eye(len(params)) * 1e-5]
        worst, cases = max(worst, abs(e - energy(params)), float(np.max(np.abs(grad - fd)))), cases + 1
    return dict(engine="VQE energy and gradient", tool=f"NumPy {np.__version__}", what=(
        "energy of the ansatz and its parameter-shift gradient, against a NumPy state and central finite "
        "differences (step 1e-5)"), cases=cases, diff=worst, limit=1e-7)


def matching_vs_pymatching() -> Dict[str, Any]:
    import pymatching

    worst, cases = 0.0, 0
    for d in (3, 5, 7, 9):
        code = get_surface_code(d)
        logical = np.zeros(code.num_data, dtype=np.uint8)
        logical[list(code.logical_z_qubits)] = 1
        rng = np.random.default_rng(600 + d)
        errors = (rng.random((400, code.num_data)) < 0.1).astype(np.uint8)
        syndromes = errors @ code.hz.T % 2
        ours, _ = mwpm_decode_cpp(code.hz, logical, syndromes)
        matching = pymatching.Matching.from_check_matrix(code.hz)
        theirs = [matching.decode(s, return_weight=True)[1] for s in syndromes]
        worst, cases = max(worst, float(np.max(np.abs(ours - theirs)))), cases + len(syndromes)
        for w_time in (1.0, 2.5):  # space and time, last round perfect
            events = (rng.random((100, 4, len(code.z_plaquettes))) < 0.06).astype(np.uint8)
            ours, _ = mwpm_decode_cpp(code.hz, logical, events, 1.0, w_time)
            matching = pymatching.Matching.from_check_matrix(code.hz, repetitions=4, timelike_weights=w_time)
            theirs = [matching.decode(e.T, return_weight=True)[1] for e in events]
            worst, cases = max(worst, float(np.max(np.abs(ours - theirs)))), cases + len(events)
    return dict(engine="matching decoder", tool=f"PyMatching {pymatching.__version__}", what=(
        "weight of the minimum-weight correction, surface codes d = 3 to 9, one round and four rounds in space "
        "and time, shot by shot"), cases=cases, diff=worst, limit=1e-6)


def rate_row(engine: str, tool: str, what: str, ours: int, theirs: int, trials: int) -> Dict[str, Any]:
    a, b = ours / trials, theirs / trials
    sigma = math.sqrt(max(a * (1 - a), 1 / trials) / trials + max(b * (1 - b), 1 / trials) / trials)
    return dict(engine=engine, tool=tool, what=what, cases=2 * trials, diff=abs(a - b), limit=4 * sigma,
                rates={"quantumvista": a, "reference": b})


def phenomenological_vs_stim() -> List[Dict[str, Any]]:
    import pymatching
    import stim

    rows = []
    for d, p in ((3, 0.03), (5, 0.02)):
        code = get_surface_code(d)
        checks = [np.flatnonzero(row) for row in code.hz]
        n, m, rounds, trials = code.num_data, len(checks), d, 20000
        c = stim.Circuit()
        for r in range(rounds):
            c.append("X_ERROR", range(n), p)
            for i, row in enumerate(checks):
                for q in row:
                    c.append("CX", [int(q), n + i])
            c.append("X_ERROR", range(n, n + m), p)
            c.append("MR", range(n, n + m))
            for i in range(m):
                recs = [stim.target_rec(-m + i)] + ([stim.target_rec(-2 * m + i)] if r else [])
                c.append("DETECTOR", recs)
        c.append("M", range(n))
        for i, row in enumerate(checks):
            c.append("DETECTOR", [stim.target_rec(-n + int(q)) for q in row] + [stim.target_rec(-n - m + i)])
        c.append("OBSERVABLE_INCLUDE", [stim.target_rec(-n + int(q)) for q in code.logical_z_qubits], 0)
        det, obs = c.compile_detector_sampler(seed=d).sample(trials, separate_observables=True)
        events = det.reshape(trials, rounds + 1, m).astype(np.uint8)
        logical = np.zeros(n, dtype=np.uint8)
        logical[list(code.logical_z_qubits)] = 1
        weight, flip = mwpm_decode_cpp(code.hz, logical, events, 1.0, 1.0)
        on_stim = int(np.sum(flip != obs[:, 0]))
        ours = run_phenomenological_qec_cpp(code.hz, logical, rounds, p, p, trials, seed=d)["failures"]
        model = f"d = {d}, {d} noisy rounds and a perfect one, p = {p} for data and measurement errors"
        rows.append(rate_row("phenomenological surface code", f"Stim {stim.__version__}", (
            f"logical error rate of the engine against the same decoder on Stim's samples, {model}"),
            ours, on_stim, trials))
        same = pymatching.Matching.from_check_matrix(code.hz, repetitions=rounds + 1, faults_matrix=logical[None, :])
        k = 4000
        decoded = [same.decode(e.T, return_weight=True) for e in events[:k]]
        theirs = np.array([w for _, w in decoded])
        rows.append(dict(engine="phenomenological decoder", tool=f"PyMatching {pymatching.__version__}", what=(
            f"weight of the minimum-weight correction on the same {k} Stim samples, same graph and weights, "
            f"{model}"), cases=k, diff=float(np.max(np.abs(weight[:k] - theirs))), limit=1e-6))
        rows.append(dict(engine="phenomenological decoder", tool=f"PyMatching {pymatching.__version__}", what=(
            f"for information: samples among these {k} where the two decoders choose different corrections of the same "
            f"weight and the logical result differs, {model}"), cases=k,
            diff=sum(int(f[0]) != int(o) for (f, _), o in zip(decoded, flip[:k])), limit=None))
        dem = pymatching.Matching.from_detector_error_model(c.detector_error_model(decompose_errors=True))
        better = int(np.sum(dem.decode_batch(det)[:, 0] != obs[:, 0]))
        rows.append({**rate_row("phenomenological decoder", f"Stim {stim.__version__} + PyMatching "
                                f"{pymatching.__version__}", (
                                    f"for information: logical error rate when PyMatching takes its weights from "
                                    f"Stim's error model (parallel edges merged), against the engine, {model}"),
                                ours, better, trials), "limit": None})
    return rows


def bposd_vs_ldpc() -> List[Dict[str, Any]]:
    import ldpc
    from ldpc import BpOsdDecoder

    code = get_bb_qldpc_code("bb_72_12_6")
    h, logical = code.hz, code.logical_z
    rows = []
    for p in (0.03, 0.06):
        trials = 4000
        ours = run_qldpc_bposd_cpp(h, logical, p, max_bp_iters=40, enable_osd=True, num_trials=trials, seed=7)
        decoder = BpOsdDecoder(h, error_rate=p, bp_method="minimum_sum", ms_scaling_factor=0.8, max_iter=40,
                               osd_method="osd_cs", osd_order=12)  # set up like the native decoder
        rng = np.random.default_rng(700)
        errors = (rng.random((trials, h.shape[1])) < p).astype(np.uint8)
        theirs = 0
        for e in errors:
            residual = (decoder.decode(e @ h.T % 2) + e) % 2
            theirs += int(np.any(logical @ residual % 2))
        rows.append(rate_row("BP+OSD decoder", f"ldpc {ldpc.__version__}", (
            f"logical block error rate of the [[72, 12, 6]] bivariate bicycle code, p = {p}, independent samples; "
            "ldpc with min-sum scaling 0.8, 40 iterations, OSD-CS of order 12"),
            ours["failures"], theirs, trials))
    return rows


def grover_vs_formula() -> Dict[str, Any]:
    worst, cases = 0.0, 0
    for n, zeros in ((6, 2), (8, 3), (10, 5), (12, 8), (14, 7)):
        run = run_grover_pow_preimage_cpp(n, zeros, 1000 + n, max_iterations=60)
        theta = math.asin(math.sqrt(run["marked_items_M"] / run["search_space_N"]))
        for point in run["trajectory"]:
            worst = max(worst, abs(point["success_probability"] - math.sin((2 * point["iteration"] + 1) * theta) ** 2))
        cases += 1
    return dict(engine="Grover search", tool="closed form", what=(
        "success probability after every iteration, against sin^2((2k + 1) theta), 6 to 14 qubits"),
        cases=cases, diff=worst, limit=1e-12)


def shor_vs_numpy() -> Dict[str, Any]:
    import test_shor_ecdlp as ts
    from quantumvista.verticals.shor_ecdlp import curve_points, point_order, run_shor_ecdlp

    worst, cases = 0.0, 0
    for p, m in ((13, 5), (43, 6), (43, 7), (79, 7), (97, 7)):
        g = max(curve_points(p, 0, 7), key=lambda pt: point_order(p, 0, 7, pt))
        r = point_order(p, 0, 7, g)
        for d in sorted({1, r // 3 + 1, r - 1}):
            run = run_shor_ecdlp(p, 0, 7, g, d, m, runs=0)
            want = ts.exact_distribution(r, d, m)
            single, nine = ts.rates(want, r, d)
            worst = max(worst, float(np.max(np.abs(np.array(run["probability_map"]) - want))),
                        abs(run["success_probability_one_rounding"] - single),
                        abs(run["success_probability_up_to_nine_candidates"] - nine))
            cases += 1
    return dict(engine="Shor, elliptic curves", tool=f"NumPy {np.__version__}", what=(
        "outcome distribution and both success rates on y^2 = x^3 + 7 over F_13, F_43, F_79, F_97, against an "
        "oracle built from the secret and a 2D FFT"), cases=cases, diff=worst, limit=1e-12)


CHECKS: List[Callable[[], Any]] = [
    statevector_vs_qiskit, density_matrix_vs_numpy, stabilizer_vs_stim, mps_vs_numpy, mpo_vs_numpy, tebd_vs_numpy,
    lanczos_vs_numpy, vqe_vs_numpy, matching_vs_pymatching, phenomenological_vs_stim, bposd_vs_ldpc,
    grover_vs_formula, shor_vs_numpy,
]


def fmt(row: Dict[str, Any]) -> str:
    d = row["diff"]
    if isinstance(d, int):
        return str(d)
    if "rates" in row:
        return f"{d:.4f} ({row['rates']['quantumvista']:.4f} against {row['rates']['reference']:.4f})"
    return "0" if d == 0 else f"{d:.1e}"


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="folder for simulator.json and simulator.md")
    args = ap.parse_args(argv)
    rows: List[Dict[str, Any]] = []
    for check in CHECKS:
        result = check()
        rows.extend(result if isinstance(result, list) else [result])
    for row in rows:
        row["passed"] = None if row["limit"] is None else bool(row["diff"] <= row["limit"])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "simulator.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    lines = ["## QuantumVista against independent tools", "",
             f"Written by `quantumvista/tests/reference/run_reference.py` on {platform.system()}, {platform.machine()}. CI runs the same",
             "comparisons on Linux and fails outside the limits; the last digits differ from one compiler to the next.", "",
             "| engine | compared with | what is compared | cases | largest difference |",
             "|---|---|---|---:|---|"]
    lines += [f"| {r['engine']} | {r['tool']} | {r['what']} | {r['cases']} | {fmt(r)} |" for r in rows]
    failed = [r["engine"] for r in rows if r["passed"] is False]
    checked = [r for r in rows if r["passed"] is not None]
    lines += ["", f"{len(checked) - len(failed)} of {len(checked)} comparisons are within their limits."
              + (f" Outside: {', '.join(failed)}." if failed else ""),
              "For error rates the limit is four standard deviations of the difference of two independent estimates.",
              "Where several corrections have the same minimum weight, two matching decoders may pick different ones; this changes",
              "single shots, not the error rates. Rows marked \"for information\" have no limit and are not counted.",
              ""]
    (out / "simulator.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
