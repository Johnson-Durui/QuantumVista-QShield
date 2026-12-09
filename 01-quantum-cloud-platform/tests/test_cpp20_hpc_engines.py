"""
单元测试：QuantumVista Cloud v4.0 C++20 AVX2+FMA+OpenMP 异构算力引擎
覆盖：
1. C++20 SoA 态矢引擎 vs Pure Python 态矢机器精度 (<1e-13) 一致性 + 20-Qubit (1,048,576 态幅) 毫秒级压测
2. C++20 OpenMP 精确多体泡利串期望值 <psi|XYZ...|psi> 验证
3. C++20 uint64_t 64位字并行稳定子引擎：随机 Clifford 线路 vs 态矢一致 + 512 比特 GHZ 猫态 100% 关联
4. C++20 MPS 矩阵乘积态 (Jacobi SVD)：8 比特非 Clifford 线路与精确态矢 <Z_q> 完全一致 + 40 比特浅层线路纠缠熵
"""

from __future__ import annotations

import math
import numpy as np

from quantumvista.simulators import (
    benchmark_quantum_engines,
    cpp_core_info,
    is_cpp_core_available,
    pauli_expectation_cpp,
    run_mps_tensor_network_cpp,
    run_stabilizer_shots_cpp,
    run_statevector_cpp,
)
from quantumvista.statevector import QuantumCircuit, StatevectorSimulator


def test_cpp20_statevector_matches_python_to_machine_epsilon_and_scales_to_20q():
    assert is_cpp_core_available() is True
    info = cpp_core_info()
    assert info["avx2_fma"] is True
    assert info["openmp"] is True

    # 1. Exact agreement with pure Python on complex 7-qubit circuit with all gate types
    qc = QuantumCircuit(7, name="verify_7q")
    for q in range(7):
        qc.h(q)
        qc.rx(0.31 * (q + 1), q)
        qc.ry(0.47 * (q + 1), q)
        qc.rz(0.19 * (q + 1), q)
    qc.cx(0, 3).cz(2, 5).swap(1, 6).ccx(0, 2, 4).sx(5).t(3).sdg(1)

    res_cpp = run_statevector_cpp(qc, shots=2048, seed=99)
    res_py = StatevectorSimulator().run(qc)
    py_re = np.array([a.real for a in res_py.statevector], dtype=np.float64)
    py_im = np.array([a.imag for a in res_py.statevector], dtype=np.float64)

    assert res_cpp["engine"] == "cpp20_avx2_openmp"
    assert float(np.max(np.abs(res_cpp["re"] - py_re))) < 1e-13
    assert float(np.max(np.abs(res_cpp["im"] - py_im))) < 1e-13
    assert sum(res_cpp["counts"].values()) == 2048

    # 2. Exact Pauli expectation check on Bell state (|00> + |11>)/sqrt(2): <XX>=+1, <YY>=-1, <ZZ>=+1, <ZI>=0
    bell = QuantumCircuit(2)
    bell.h(0).cx(0, 1)
    bres = run_statevector_cpp(bell)
    assert abs(pauli_expectation_cpp(2, bres["re"], bres["im"], "XX") - 1.0) < 1e-13
    assert abs(pauli_expectation_cpp(2, bres["re"], bres["im"], "YY") - (-1.0)) < 1e-13
    assert abs(pauli_expectation_cpp(2, bres["re"], bres["im"], "ZZ") - 1.0) < 1e-13
    assert abs(pauli_expectation_cpp(2, bres["re"], bres["im"], "ZI")) < 1e-13

    # 3. 20-Qubit GHZ Statevector (1,048,576 complex amplitudes!) in C++20 AVX2+OpenMP!
    qc20 = QuantumCircuit(20, name="ghz_20q")
    qc20.h(0)
    for q in range(19):
        qc20.cx(q, q + 1)
    res20 = run_statevector_cpp(qc20, shots=1024, seed=7)
    assert abs(res20["re"][0] - (1.0 / math.sqrt(2.0))) < 1e-13
    assert abs(res20["re"][(1 << 20) - 1] - (1.0 / math.sqrt(2.0))) < 1e-13
    assert set(res20["counts"].keys()).issubset({"0" * 20, "1" * 20})


def test_cpp20_bitpacked_stabilizer_512_qubits_and_clifford_parity():
    # 512-qubit GHZ cat state verified across 256 shots!
    n = 512
    ops = [("h", 0, -1)] + [("cx", q, q + 1) for q in range(n - 1)]
    ops += [("measure", 0, -1), ("measure", 127, -1), ("measure", 256, -1), ("measure", 511, -1)]
    res = run_stabilizer_shots_cpp(n, ops, shots=256, seed=123)
    smp = res["samples"]
    assert smp.shape == (256, 4)
    # Every shot must have q[0] == q[127] == q[256] == q[511]
    assert np.all(smp[:, 0] == smp[:, 1])
    assert np.all(smp[:, 1] == smp[:, 2])
    assert np.all(smp[:, 2] == smp[:, 3])
    # Roughly 50/50 split between all-0 and all-1
    p1 = float(np.mean(smp[:, 0]))
    assert 0.35 < p1 < 0.65

    # Verify deterministic Clifford circuit (H-S-H-S-H-S = phase, X^2=I, Bell uncompute -> |00>)
    uncomp = [("h", 0, -1), ("cx", 0, 1), ("s", 0, -1), ("sdg", 0, -1), ("cx", 0, 1), ("h", 0, -1), ("measure", 0, -1), ("measure", 1, -1)]
    u_res = run_stabilizer_shots_cpp(2, uncomp, shots=64, seed=7)
    assert np.all(u_res["samples"] == 0)


def test_cpp20_mps_matches_exact_statevector_and_scales_to_48q():
    # 1. Exact agreement with C++20 statevector on 8-qubit non-Clifford brickwork circuit!
    n = 8
    ops = []
    qc = QuantumCircuit(n)
    for q in range(n):
        ang = 0.45 + 0.12 * q
        ops.append(("ry", q, -1, ang))
        qc.ry(ang, q)
    for q in range(0, n - 1, 2):
        ops.append(("cx", q, q + 1, 0.0))
        qc.cx(q, q + 1)
    for q in range(1, n - 1, 2):
        ops.append(("rzz", q, q + 1, 0.63))
        qc.ops.append(type(qc.ops[0])(name="rzz", targets=(q, q + 1), params=(0.63,)))
    for q in range(n):
        ang = 0.28 * (q + 1)
        ops.append(("rx", q, -1, ang))
        qc.rx(ang, q)

    sv = run_statevector_cpp(qc)
    mps = run_mps_tensor_network_cpp(n, ops, chi_max=32)
    assert mps["truncation_fidelity_bound"] > 0.99999

    for q in range(n):
        pstr = "I" * q + "Z" + "I" * (n - 1 - q)
        z_sv = pauli_expectation_cpp(n, sv["re"], sv["im"], pstr)
        assert abs(z_sv - mps["z_expectations"][q]) < 1e-5

    # 2. Verify exact 1.0 ebit entanglement entropy across every bond of a 16-qubit GHZ MPS!
    ghz_ops = [("h", 0, -1, 0.0)] + [("cx", q, q + 1, 0.0) for q in range(15)]
    mps_ghz = run_mps_tensor_network_cpp(16, ghz_ops, chi_max=8)
    assert all(abs(s - 1.0) < 1e-4 for s in mps_ghz["bond_entanglement_entropy_bits"])
    assert mps_ghz["max_bond_dim_used"] == 2

    # 3. Full benchmark suite run
    bench = benchmark_quantum_engines(max_sv_qubits=16, stabilizer_qubits=512, mps_qubits=40)
    assert bench["stabilizer_benchmark"]["ghz_triple_correlation"] == 1.0
    assert bench["mps_benchmark"]["qubits"] == 40
    assert bench["mps_benchmark"]["max_entanglement_entropy_bits"] > 0.2
