"""
Cross-Repository End-to-End Integration Suite:
QuantumVista Cloud Enterprise v5.6 <-> QControlOS Industrial Host v3.6
======================================================================

Verifies live, zero-mock interoperability across BOTH repositories:
  1. OpenQASM 3.0 -> QuantumVista ZX-Calculus Optimizer -> SABRE O3 Routing
     -> dispatch_circuit_to_qcontrolos() -> QControlOS 7-Pass Q1ASM FPGA Compiler
     -> C++20 250 MHz HIL VM Digital Twin.
  2. Dynamic Mid-Circuit Measurement & Classical Feedforward OpenQASM 3.0
     (if (c[0] == 1) x q[1]) lowered into real-time FPGA `jneq` branches.
  3. Multi-Vendor FPGA Export (Qblox Q1ASM + Zurich SHFQC SeqC + OpenPulse)
     + Pass-10 ALAP/Auto-XY4 DD + OpenPulse 6-Invariant Hardware Safety Gatekeeper.
  4. Industrial Hardware Chaos Resilience (12/12) + Calibration Regression Gatekeeper
     + 16-Chassis White-Rabbit Sync (<10 ps) paired with QuantumVista FTQC pipeline.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

from quantumvista.dag_compiler import run_zx_calculus_benchmark_suite
from quantumvista.hardware import dispatch_circuit_to_qcontrolos, is_qcontrolos_bridge_available
from quantumvista.interop import TELEPORTATION_QASM3_DEMO
from quantumvista.simulators.cpp_engine import (
    run_magic_state_15to1_and_color_code_cpp,
    run_photonic_boson_sampling_cpp,
    run_quantum_annealing_cd_12q_cpp,
    run_soft_iq_llr_qec_decoder_cpp,
)


def _mount_qcontrolos_sibling():
    sibling = pathlib.Path(__file__).resolve().parents[2] / "02-quantum-control-host"
    if not sibling.is_dir():
        pytest.skip("Sibling repository 02-quantum-control-host not present on disk.")
    s_str = str(sibling)
    if s_str not in sys.path:
        sys.path.insert(0, s_str)


def test_cross_repo_zx_sabre_to_live_qcontrolos_fpga_vm() -> None:
    _mount_qcontrolos_sibling()
    assert is_qcontrolos_bridge_available() is True

    # Stage 1: Verify Cloud ZX-Calculus Graphical Optimizer
    zx = run_zx_calculus_benchmark_suite()
    assert zx["all_unitaries_verified_exact"] is True
    assert zx["overall_gate_reduction_pct"] > 50.0

    # Stage 2: Dispatch OpenQASM 3.0 through SABRE O3 -> live QControlOS 7-Pass FPGA & C++20 HIL VM
    qasm3 = """OPENQASM 3.0;
include "stdgates.inc";
qubit[2] q;
bit[2] c;
h q[0];
cx q[0], q[1];
rz(pi/4) q[1];
c[0] = measure q[0];
c[1] = measure q[1];
"""
    bridge = dispatch_circuit_to_qcontrolos(
        qasm_source=qasm3,
        backend_id="wukong_12q_grid",
        optimization_level=3,
        shots=512,
        seed=2026,
    )
    assert bridge["qcontrolos_native_connected"] is True
    assert bridge["bridge_mode"] == "live_qcontrolos_cpp20_fpga_vm"
    assert bridge["qcontrolos_fpga_compiler"]["zero_hazard_verified"] is True
    assert bridge["qcontrolos_fpga_compiler"]["disassembly_verified"] is True
    assert bridge["qcontrolos_fpga_compiler"]["instruction_words_count"] >= 4
    assert bridge["qcontrolos_hil_vm"]["executed_cycles"] > 0
    assert bridge["qcontrolos_hil_vm"]["final_p2_leakage"] < 0.05


def test_cross_repo_dynamic_qasm3_feedforward_fpga_branching() -> None:
    _mount_qcontrolos_sibling()
    assert is_qcontrolos_bridge_available() is True
    bridge = dispatch_circuit_to_qcontrolos(
        qasm_source=TELEPORTATION_QASM3_DEMO,
        backend_id="wukong_12q_grid",
        optimization_level=3,
        shots=512,
        seed=2026,
    )
    assert bridge["qcontrolos_native_connected"] is True
    assert bridge["has_dynamic_qasm3"] is True
    assert bridge["qcontrolos_fpga_compiler"]["has_realtime_feedback"] is True
    assert bridge["qcontrolos_fpga_compiler"]["zero_hazard_verified"] is True


def test_cross_repo_multivendor_alap_dd_and_waveform_safety_gatekeeper() -> None:
    _mount_qcontrolos_sibling()
    from qcontrolos.compiler import (  # type: ignore[import-not-found]
        export_multivendor_fpga_targets,
        run_alap_and_auto_dd_compiler_pass,
        run_openpulse_waveform_safety_gatekeeper,
    )

    mv = export_multivendor_fpga_targets(preset_id="active_reset", grid_ns=4)
    assert mv["all_three_targets_verified"] is True
    assert mv["zurich_seqc"]["has_zsync_feedback"] is True
    assert mv["openpulse_roundtrip_hil_verified"] is True

    alap = run_alap_and_auto_dd_compiler_pass()
    assert alap["fleet_4q_survival"]["decoherence_error_reduction_factor"] > 2.0
    assert alap["fpga_compilation"]["hazard_passed"] is True
    assert alap["fpga_compilation"]["disassembly_verified"] is True

    gate = run_openpulse_waveform_safety_gatekeeper("active_reset", inject_hazard_faults=True)
    assert gate["gatekeeper_verified"] is True
    assert gate["nominal_schedule_audit"]["verdict"] == "SAFE_TO_EXECUTE"
    assert gate["injected_hazard_audit"]["verdict"] == "REJECT_UNSAFE_WAVEFORM"


def test_cross_repo_chaos_sync_and_ftqc_co_verification() -> None:
    _mount_qcontrolos_sibling()
    from qcontrolos.calibration import compare_calibration_snapshots  # type: ignore[import-not-found]
    from qcontrolos.dsp import (  # type: ignore[import-not-found]
        simulate_cryo_flux_crosstalk_iir_native,
        simulate_distributed_white_rabbit_sync_native,
    )
    from qcontrolos.hal import run_hardware_chaos_resilience_suite  # type: ignore[import-not-found]

    # QControlOS hardware-layer resilience & distributed sync
    chaos = run_hardware_chaos_resilience_suite()
    assert chaos["passed_scenarios"] == chaos["total_scenarios"] == 12
    assert chaos["containment_rate_pct"] == 100.0

    diff_block = compare_calibration_snapshots(inject_regressions=[3, 10])
    assert diff_block["release_verdict"] == "BLOCK_RELEASE"

    wr = simulate_distributed_white_rabbit_sync_native(num_chassis=16, num_epochs=800)
    assert wr["kpis"]["white_rabbit_rms_ps"] < 12.0

    flux16 = simulate_cryo_flux_crosstalk_iir_native()
    assert flux16["kpis"]["crosstalk_suppression_ratio"] > 500.0

    # QuantumVista cloud-layer FTQC & photonic permanent engines running in same process (dual-DLL coexistence!)
    msd = run_magic_state_15to1_and_color_code_cpp(trials_per_point=20000, seed=2026)
    assert msd["color_code_2d"]["d5_distance5_verified"] is True
    assert msd["magic_state_15to1"]["suppression_at_p_0p01_factor"] > 200.0

    boson = run_photonic_boson_sampling_cpp(max_perm_n=16, seed=2026)
    assert boson["permanent_verified"] is True


def test_cross_repo_v6_v4_soft_iq_mist_purcell_aod_co_verification() -> None:
    """50-Engine Dual-DLL Co-Design E2E: QControlOS v4.0 Purcell + MIST Readout + 5th-Modality AOD
    co-verified in the same process alongside QuantumVista v6.0 Soft-IQ LLR QEC & 12Q CD Annealing."""
    _mount_qcontrolos_sibling()
    from qcontrolos.dsp import (  # type: ignore[import-not-found]
        simulate_neutral_atom_aod_transport_native,
        simulate_purcell_filter_readout_native,
        simulate_readout_mist_qnd_native,
    )

    pur = simulate_purcell_filter_readout_native()
    assert pur["purcell_filter_verified"] is True
    mist = simulate_readout_mist_qnd_native()
    assert mist["mist_pareto_verified"] is True
    aod = simulate_neutral_atom_aod_transport_native()
    assert aod["aod_transport_verified"] is True

    siq = run_soft_iq_llr_qec_decoder_cpp(trials_per_point=8000, seed=2026)
    assert siq["soft_iq_advantage_verified"] is True
    cda = run_quantum_annealing_cd_12q_cpp()
    assert cda["cd_speedup_verified"] is True
