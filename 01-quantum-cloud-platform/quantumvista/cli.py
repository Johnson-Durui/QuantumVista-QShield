"""
QuantumVista Studio v9.0 CLI — 纯软件量子仿真、编译、密码破译与优化工作台命令行工具
==================================================================================

支持多子命令工程化操作:
  python -m quantumvista serve --port 8765          # 启动 FastAPI + WebSocket + React 18 工作台
  python -m quantumvista doctor                     # 诊断 26 引擎 C++20 内核、导出符号表与前端构建
  python -m quantumvista bench-summary              # 读取 benchmarks/results_20core.json 输出 20 核成绩单
  python -m quantumvista boson-sampling             # 运行 18x18 #P-Hard 光量子玻色采样积和式基准
  python -m quantumvista qft-pde                    # 运行 6Q 门级 QFT 谱方法 PDE & Burgers Carleman 流体
  python -m quantumvista benchmark --backend heron_12q_heavyhex
  python -m quantumvista calibrate --backend wukong_12q_grid --qubit 5
  python -m quantumvista compile --opt-level 3
  python -m quantumvista qkms
  python -m quantumvista qasm3-demo
  python -m quantumvista demo                       # 运行 v9.0 核心子系统完整终端巡检
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

from . import __version__
from .dag_compiler import QuantumPassManager, run_zx_calculus_benchmark_suite
from .hardware import (
    calibrate_qubit_pipeline,
    dispatch_circuit_to_qcontrolos,
    get_backend,
    is_qcontrolos_bridge_available,
)
from .qec import simulate_3d_spacetime_surface_code, simulate_surface_code_shot
from .security import (
    run_hybrid_qkd_pqc_session,
    run_mlkem_session_demo,
    run_quantum_repeater_network_simulation,
    sign_quantum_job_receipt,
)
from .server import run_production_server
from .simulators import benchmark_quantum_engines, cpp_core_info
from .simulators.cpp_engine import (
    _CORE,
    run_lih_8q_uccsd_pes_cpp,
    run_magic_state_15to1_and_color_code_cpp,
    run_photonic_boson_sampling_cpp,
    run_quantum_annealing_cd_12q_cpp,
    run_soft_iq_llr_qec_decoder_cpp,
)
from .statevector import QuantumCircuit
from .verticals import (
    benchmark_quantum_volume,
    compare_jw_vs_bk_h2,
    run_adapt_vqe_h2,
    run_hhl_linear_solver,
    solve_quantum_qft_spectral_pde_benchmark,
)


def _ensure_utf8() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


EXPECTED_CPP20_SYMBOLS: List[str] = [
    "qv_sv_run_circuit",
    "qv_stab_run_shots",
    "qv_mps_run_circuit",
    "qv_mlkem_batch_poly_mul",
    "qv_surface_code_monte_carlo",
    "qv_spacetime_qec_monte_carlo",
    "qv_qldpc_bposd_monte_carlo",
    "qv_dm_run_noisy_circuit",
    "qv_vqa_optimize_vqe_adam",
    "qv_mpo_run_noisy_circuit",
    "qv_pauli_twirl_ptm_analyze",
    "qv_tebd_spin_chain_dynamics",
    "qv_lanczos_pauli_fci",
    "qv_magic_state_15to1_monte_carlo",
    "qv_bosonic_gkp_cat_wigner_and_qec",
    "qv_rydberg_udmis_evolve",
    "qv_fermi_hubbard_12q_mott_quench",
    "qv_floquet_discrete_time_crystal_12q",
    "qv_quantum_gibbs_tfd_and_qbm",
    "qv_photonic_boson_sampling_benchmark",
    "qv_majorana_topological_braiding_benchmark",
    "qv_2d_ising_4x4_phase_transition_lanczos",
    "qv_lih_8q_uccsd_fci_pes_benchmark",
    "qv_soft_iq_llr_qec_decoder_benchmark",
    "qv_quantum_annealing_cd_12q_benchmark",
    "qv_shor_ecdlp_statevector",
]

EXTRA_CRYPTANALYSIS_SYMBOLS: List[str] = [
    "qv_ec_affine_scalar_mul",
    "qv_grover_pow_preimage",
    "qv_ftqc_bitcoin_resource_estimate",
]


def run_doctor_check() -> Dict[str, Any]:
    """Verify native 26-engine C++20 DLL symbol exports, SIMD/OpenMP flags, bridge, and React dist."""
    repo_root = Path(__file__).resolve().parents[1]
    info = cpp_core_info()
    cpp_files = sorted(p.name for p in (repo_root / "cpp_core").glob("*.cpp"))
    present_syms = [s for s in EXPECTED_CPP20_SYMBOLS if _CORE.lib is not None and hasattr(_CORE.lib, s)]
    missing_syms = [s for s in EXPECTED_CPP20_SYMBOLS if s not in present_syms]
    extra_missing = [s for s in EXTRA_CRYPTANALYSIS_SYMBOLS if _CORE.lib is None or not hasattr(_CORE.lib, s)]
    web_dist_ok = (repo_root / "web_dist" / "index.html").is_file()
    bench_json_ok = (repo_root / "benchmarks" / "results_20core.json").is_file()

    healthy = bool(
        info["native_cpp_loaded"]
        and len(missing_syms) == 0
        and len(extra_missing) == 0
        and len(cpp_files) == len(EXPECTED_CPP20_SYMBOLS)
        and web_dist_ok
    )
    return {
        "platform": f"QuantumVista Studio v{__version__}",
        "edition": "Pure-Software Quantum Simulation, Compilation, Cryptanalysis & Optimization Workbench",
        "pure_software_mode": True,
        "healthy": healthy,
        "cpu_logical_cores": os.cpu_count(),
        "cpp_core_info": info,
        "cpp20_source_engines": len(cpp_files),
        "exported_kernel_symbols": f"{len(present_syms)}/{len(EXPECTED_CPP20_SYMBOLS)}",
        "missing_symbols": missing_syms + extra_missing,
        "simulator_engines": {
            "statevector_avx2": "24Q SoA AVX2+FMA+OpenMP",
            "stabilizer_bitpacked": "2048Q 64-bit POPCNT Clifford",
            "mps_tebd": "96Q MPS / 32Q TEBD Tensor Network",
            "density_matrix_kraus": "10Q Exact T1/T2 + Depolarizing Kraus",
            "mpo_noisy": "24Q Noisy MPO Tensor Network",
        },
        "qcontrolos_live_bridge_available": is_qcontrolos_bridge_available(),
        "react_web_dist_ready": web_dist_ok,
        "benchmark_telemetry_present": bench_json_ok,
    }


def cmd_bench_summary() -> None:
    _ensure_utf8()
    path = Path(__file__).resolve().parents[1] / "benchmarks" / "results_20core.json"
    if not path.is_file():
        print(f"[WARN] Benchmark file not found: {path}. Run `python benchmarks/run_qv4_benchmarks.py` first.")
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    e20 = data.get("cpp20_engines_8_to_20", {})
    fr = data.get("frontier_verticals_and_compilers", {})
    sv20 = next((r for r in data.get("statevector_scaling", []) if r["qubits"] == 20), {})
    st2048 = next((r for r in data.get("stabilizer_scaling", []) if r["qubits"] == 2048), {})
    mps96 = next((r for r in data.get("mps_scaling", []) if r["qubits"] == 96), {})
    sc = data.get("surface_code_2d_threshold", {})

    print("=" * 88)
    print(f"  {data.get('suite', 'QuantumVista 20-Core Benchmark')}")
    print(f"  Timestamp: {data.get('timestamp_utc')} | Wall: {data.get('total_suite_wall_sec')} s | Cores: {data.get('hardware', {}).get('cpu_count_logical')}")
    print("=" * 88)
    print(f"  - 20Q Statevector (AVX2+OMP)   : {sv20.get('cpp20_median_ms')} ms")
    print(f"  - 2048Q Stabilizer (512 shots) : {st2048.get('elapsed_ms')} ms (GHZ={st2048.get('ghz_triple_correlation')})")
    print(f"  - 96Q Non-Clifford MPS         : {mps96.get('elapsed_ms')} ms (F>={mps96.get('truncation_fidelity_bound')})")
    print(f"  - 2D Surface Code (1.1M shots) : {sc.get('wall_total_sec')} s ({sc.get('overall_trials_per_sec'):,} decodes/s)")
    if e20:
        print(f"  - 15-to-1 MSD + Color d=5      : {e20['magic_state_15to1_and_color_d5']['trials_per_sec']:,} trials/s ({e20['magic_state_15to1_and_color_d5']['msd_suppression_at_1pct']}x @ p=1%)")
        print(f"  - 18x18 Boson Sampling Perm    : {e20['photonic_boson_sampling_18x18']['n18_permanent_ms']} ms ({e20['photonic_boson_sampling_18x18']['max_n_glynn_gops']} GOPS)")
        print(f"  - 12-Majorana / 16Q 2D Ising   : Majorana {e20.get('majorana_12mzm_braiding', {}).get('topo_protection_gain_at_2p5um', '-')}x | 2D Ising res={e20.get('ising_2d_4x4_16q_qpt_lanczos', {}).get('max_eigenpair_residual', '-')}")
        if "lih_8q_givens_uccsd_pes" in e20:
            lih = e20["lih_8q_givens_uccsd_pes"]
            print(f"  - 8Q LiH Givens-UCCSD PES      : {lih['elapsed_ms']} ms | Max err={lih['max_uccsd_error_mha']} mHa vs RHF +{lih['rhf_breakdown_at_3p2a_mha']} mHa")
        if "soft_iq_llr_spacetime_qec" in e20:
            siq = e20["soft_iq_llr_spacetime_qec"]
            print(f"  - Analog Soft-IQ LLR MAP QEC   : {siq['shots_per_sec']:,} shots/s | SNR=1.8 {siq['snr_1p8_suppression_factor']}x / Peak {siq['peak_suppression_factor']}x LER cut")
        if "counterdiabatic_anneal_12q_spin_glass" in e20:
            cda = e20["counterdiabatic_anneal_12q_spin_glass"]
            print(f"  - 12Q 1+2-Body CD Annealing    : {cda['elapsed_ms']} ms | T=1.0 P_GS gain {cda['t1p0_cd_probability_gain']}x (norm err {cda['max_unitary_norm_err']})")
    if fr:
        print(f"  - ZX / QFT-PDE / XZZX QEC      : ZX -{fr['zx_calculus_optimizer']['overall_gate_reduction_pct']}% | QFT-PDE F={fr['quantum_qft_spectral_pde_and_burgers']['qft_state_fidelity']} | XZZX p=10% {fr.get('xzzx_biased_noise_qec', {}).get('p0p10_suppression_factor', '-')}x")
    print("=" * 88)


def cmd_enterprise_demo() -> None:
    _ensure_utf8()
    print("=" * 90)
    print(f"  QuantumVista Studio v{__version__} — 26-Engine C++20 HPC / Shor ECDLP / FTQC / PQC 全栈巡检")
    print("=" * 90)

    # 1. C++20 AVX2/FMA/OpenMP Heterogeneous Quantum Engines
    bench = benchmark_quantum_engines(max_sv_qubits=16, stabilizer_qubits=512, mps_qubits=40)
    sv16 = bench["statevector_scaling"][-1]
    st512 = bench["stabilizer_benchmark"]
    mps40 = bench["mps_benchmark"]
    print("\n[1/8] C++20 AVX2+FMA+OpenMP 异构量子仿真内核 (26-Engine Core)")
    print(f"  - 内核版本: {bench['core_info']['engine_version']} (AVX2={bench['core_info']['avx2_fma']}, OpenMP={bench['core_info']['openmp']})")
    print(f"  - 16Q Statevector ({sv16['amplitudes']:,} 振幅): {sv16['cpp20_ms']} ms | 512Q Stabilizer: {st512['elapsed_ms']} ms | 40Q MPS: {mps40['elapsed_ms']} ms")

    # 2. 2D/3D Rotated Surface Code + 15-to-1 Magic State Distillation & [[19,1,5]] Color Code
    sc = simulate_surface_code_shot(distance=5, injected_errors={6: "X", 12: "Z"}, decoder="both")
    st3d = simulate_3d_spacetime_surface_code(distance=3, rounds=3, data_error_rate=0.02, meas_error_rate=0.02, trials=150, seed=42)
    msd = run_magic_state_15to1_and_color_code_cpp(trials_per_point=25000, seed=2026)
    print("\n[2/8] 2D/3D 表面码 + 15-to-1 魔态蒸馏 + [[19,1,5]] 彩色码 FTQC 引擎")
    print(
        f"  - d=5 Surface Code: MWPM={sc['decoders']['mwpm']['logical_preserved']} ({sc['decoders']['mwpm']['elapsed_us']} us) | "
        f"3D LER={st3d['logical_error_rate']:.4f}"
    )
    print(
        f"  - 15-to-1 MSD @ p=1%: {msd['magic_state_15to1']['suppression_at_p_0p01_factor']}x 立方抑制 | "
        f"[[19,1,5]] d=5 校验={msd['color_code_2d']['d5_distance5_verified']} ({msd['trials_per_sec']:,} trials/s)"
    )

    # 3. NIST FIPS 203/204 PQC + Hybrid QKD-PQC + 400 km Quantum Repeater
    kem = run_mlkem_session_demo("ML-KEM-768", seed=42)
    dsa = sign_quantum_job_receipt({"job": f"qv-{__version__}-demo"}, "ML-DSA-44", seed=42)
    hyb = run_hybrid_qkd_pqc_session(seed=42)
    rep = run_quantum_repeater_network_simulation()
    print("\n[3/8] NIST FIPS 203/204 后量子密码 + Hybrid QKD-PQC + 400km 多跳量子中继")
    print(
        f"  - ML-KEM-768={kem['keys_match']} ({kem['timings_ms']['total_ms']} ms) | "
        f"ML-DSA-44 验签={dsa['signature_valid']} | Hybrid={hyb['verdict']} ({hyb['total_elapsed_ms']} ms)"
    )
    print(f"  - 400 km 量子中继网络 (DEJMPS): 耗时={rep['elapsed_ms']} ms")

    # 4. SABRE O3 + ZX-Calculus Graphical Optimizer
    wukong = get_backend("wukong_12q_grid")
    qc = QuantumCircuit(4, name="bench_4q").h(0).ry(0.8, 1).cx(0, 3).cz(1, 3).ccx(0, 2, 3)
    o3 = QuantumPassManager(wukong, optimization_level=3).compile(qc)
    zx = run_zx_calculus_benchmark_suite()
    print("\n[4/8] 7-Pass SABRE O3 拓扑路由 & ZX-Calculus 图形化电路优化器")
    print(f"  - Wukong-12Q O3: SWAP={o3.inserted_swaps}, 保真度={o3.estimated_fidelity:.2%}, VZ={o3.schedule_bundle['virtual_z_zero_time_gates']}, XY4-DD={o3.schedule_bundle['xy4_dd_sequences_inserted']}")
    print(f"  - ZX-Calculus: 总门数 -{zx['overall_gate_reduction_pct']}%, 2Q门 -{zx['overall_2q_reduction_pct']}%, T门 -{zx['overall_t_reduction_pct']}% (精确酉等价={zx['all_unitaries_verified_exact']})")

    # 5. Quantum Chemistry (8Q LiH + H2) & 12Q Counterdiabatic Annealing
    chem = compare_jw_vs_bk_h2()
    lih = run_lih_8q_uccsd_pes_cpp(max_iters=180)
    cda = run_quantum_annealing_cd_12q_cpp()
    print("\n[5/8] 第一性原理量子化学 (8Q LiH Givens-UCCSD / H2) & 12Q 反绝热退火")
    print(f"  - 8Q LiH PES ({lih['elapsed_ms']} ms): R_eq={lih['kpis']['equilibrium_r_angstrom']} A | Max UCCSD err={lih['kpis']['max_uccsd_error_mha']} mHa | H2 FCI={chem['exact_fci_ground_energy_ha']} Ha")
    print(f"  - 12Q 1+2体反绝热自旋玻璃 ({cda['elapsed_ms']} ms): T=1.0 P_GS {cda['kpis']['t1p0_ground_prob_adiabatic']} -> {cda['kpis']['t1p0_ground_prob_cd']} ({cda['kpis']['t1p0_cd_probability_gain']}x)")

    # 6. Photonic Boson Sampling 18x18 & Analog Soft-IQ LLR MAP Spacetime QEC
    bos = run_photonic_boson_sampling_cpp(max_perm_n=18, seed=2026)
    siq = run_soft_iq_llr_qec_decoder_cpp(trials_per_point=8000, seed=2026)
    print("\n[6/8] 20号/24号 C++20 引擎：光量子玻色采样 (18x18 积和式) & 模拟 Soft-IQ LLR QEC")
    print(
        f"  - 18x18 积和式={bos['permanent_scaling'][-1]['elapsed_ms']} ms ({bos['max_n_glynn_gops']} GOPS) | "
        f"Soft-IQ LLR QEC: 峰值 {siq['kpis']['peak_suppression_factor']}x LER 压制 ({siq['shots_per_sec']:,} shots/s)"
    )

    # 7. Gate-Level 6Q QFT Spectral PDE & Burgers Carleman Fluid
    pde = solve_quantum_qft_spectral_pde_benchmark(num_qubits=6)
    qft = pde["qft_spectral_pde"]
    print("\n[7/8] 门级 6Q QFT 谱方法量子偏微分方程 & Burgers Carleman 非线性流体")
    print(
        f"  - 344 门量子电路 (C++20 {qft['cpp20_sim_ms']} ms): F={qft['quantum_state_fidelity']} (L2={qft['quantum_l2_error']}) | "
        f"Burgers Carleman K=1->3 误差压缩 {pde['burgers_carleman_fluid']['k1_to_k3_error_reduction_factor']}x"
    )

    # 8. Cloud -> QControlOS Live FPGA Bridge
    br = dispatch_circuit_to_qcontrolos(shots=256, seed=2026)
    print("\n[8/8] 云-机协同桥接：QuantumVista SABRE O3 -> QControlOS 7-Pass FPGA & 250MHz HIL VM")
    print(
        f"  - 桥接模式={br['bridge_mode']} | FPGA周期={br['qcontrolos_hil_vm']['executed_cycles']} cycles @ 250MHz | "
        f"零碰撞={br['qcontrolos_fpga_compiler']['zero_hazard_verified']} | 总耗时={br['total_pipeline_ms']} ms"
    )
    print("\n" + "=" * 90)


def main() -> None:
    _ensure_utf8()
    parser = argparse.ArgumentParser(prog="quantumvista", description=f"QuantumVista Cloud Enterprise v{__version__} CLI")
    sub = parser.add_subparsers(dest="subcommand")

    p_serve = sub.add_parser("serve", help="启动全栈生产级 FastAPI + WebSocket + SQLAlchemy + Web 控制台服务器")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--db", default="data/quantumvista_cloud.db")
    p_serve.add_argument("--database-url", default=None)
    p_serve.add_argument("--redis-url", default=None)
    p_serve.add_argument("--legacy", action="store_true")

    sub.add_parser("doctor", help="诊断 26 引擎 C++20 内核、导出符号表、跨仓库桥接与前端构建完整性")
    sub.add_parser("bench-summary", help="汇总输出 20 核实测 benchmarks/results_20core.json 成绩单")
    sub.add_parser("boson-sampling", help="运行 C++20 光量子玻色采样与 18x18 积和式压测")
    sub.add_parser("qft-pde", help="运行 6Q 门级 QFT 谱方法 PDE 与 Burgers Carleman 求解器")
    sub.add_parser("qasm3-demo", help="运行 OpenQASM 3.0 实时经典前馈量子隐形传态仿真")
    p_bench = sub.add_parser("benchmark", help="运行整机量子体积 (Quantum Volume) 基准认证")
    p_bench.add_argument("--backend", default="heron_12q_heavyhex")
    p_bench.add_argument("--max-width", type=int, default=4)
    p_cal = sub.add_parser("calibrate", help="对指定芯片比特运行四阶段自动测控标定流水线")
    p_cal.add_argument("--backend", default="wukong_12q_grid")
    p_cal.add_argument("--qubit", type=int, default=5)
    p_comp = sub.add_parser("compile", help="运行 O0~O3 多级 DAG/SABRE/XY4-DD 编译报告")
    p_comp.add_argument("--backend", default="wukong_12q_grid")
    p_comp.add_argument("--opt-level", type=int, default=3, choices=[0, 1, 2, 3])
    sub.add_parser("qkms", help="运行 Hybrid QKD + ML-KEM-768 + ML-DSA-44 混合密钥协商")
    sub.add_parser("demo", help=f"运行 v{__version__} 八大核心子系统完整终端巡检")

    args = parser.parse_args()
    cmd = args.subcommand or "demo"

    if cmd == "serve":
        if args.legacy:
            run_production_server(host=args.host, port=args.port, db_path=args.db)
        else:
            from .cloud_api import run_cloud_server

            db_url = args.database_url or f"sqlite:///{args.db}"
            run_cloud_server(host=args.host, port=args.port, database_url=db_url, redis_url=args.redis_url)
    elif cmd == "doctor":
        rep = run_doctor_check()
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        if not rep["healthy"]:
            sys.exit(1)
    elif cmd == "bench-summary":
        cmd_bench_summary()
    elif cmd == "boson-sampling":
        print(json.dumps(run_photonic_boson_sampling_cpp(max_perm_n=18), indent=2, ensure_ascii=False))
    elif cmd == "qft-pde":
        print(json.dumps(solve_quantum_qft_spectral_pde_benchmark(), indent=2, ensure_ascii=False))
    elif cmd == "qasm3-demo":
        from .interop import TELEPORTATION_QASM3_DEMO, simulate_openqasm3

        print(json.dumps(simulate_openqasm3(TELEPORTATION_QASM3_DEMO, shots=512), indent=2, ensure_ascii=False))
    elif cmd == "benchmark":
        print(json.dumps(benchmark_quantum_volume(args.backend, args.max_width), indent=2, ensure_ascii=False))
    elif cmd == "calibrate":
        print(json.dumps(calibrate_qubit_pipeline(get_backend(args.backend), args.qubit), indent=2, ensure_ascii=False))
    elif cmd == "compile":
        qc = QuantumCircuit(4, name="cli_compile").h(0).cx(0, 3).ccx(0, 1, 3)
        art = QuantumPassManager(get_backend(args.backend), optimization_level=args.opt_level).compile(qc)
        print(json.dumps(art.to_summary_dict(), indent=2, ensure_ascii=False))
    elif cmd == "qkms":
        print(json.dumps(run_hybrid_qkd_pqc_session(seed=42), indent=2, ensure_ascii=False))
    else:
        cmd_enterprise_demo()


if __name__ == "__main__":
    main()
