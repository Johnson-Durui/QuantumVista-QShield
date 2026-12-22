"""
QuantumVista Cloud Enterprise v7.0 — Platform Diagnostics & Job Export Formatters
=================================================================================

Provides:
  1. `build_system_doctor_payload`: Combines `run_doctor_check()`, 26-engine C++20 symbol
     health matrix, compact 20-core benchmark summary, SQLAlchemy storage stats, compile cache
     telemetry, tenant token-bucket rate limiter metrics, QControlOS bridge health, and audit trail.
  2. `build_job_export_json` & `build_job_export_csv`: Deterministic structured report &
     RFC-4180 CSV shot/probability distribution exporters for persisted cloud jobs.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .. import __version__
from ..cli import run_doctor_check
from ..native import EXPORTED_SYMBOLS as EXPECTED_CPP20_SYMBOLS
from ..hardware import is_qcontrolos_bridge_available


SYMBOL_DOMAIN_MAP: Dict[str, str] = {
    "qv_sv_run_circuit": "simulation",
    "qv_stab_run_shots": "simulation",
    "qv_mps_run_circuit": "many_body",
    "qv_mlkem_batch_poly_mul": "security",
    "qv_surface_code_monte_carlo": "ftqc_qec",
    "qv_spacetime_qec_monte_carlo": "ftqc_qec",
    "qv_qldpc_bposd_monte_carlo": "ftqc_qec",
    "qv_dm_run_noisy_circuit": "mitigation",
    "qv_vqa_optimize_vqe_adam": "optimization",
    "qv_mpo_run_noisy_circuit": "many_body",
    "qv_pauli_twirl_ptm_analyze": "mitigation",
    "qv_tebd_spin_chain_dynamics": "many_body",
    "qv_lanczos_pauli_fci": "chemistry",
    "qv_magic_state_15to1_monte_carlo": "ftqc_qec",
    "qv_bosonic_gkp_cat_wigner_and_qec": "ftqc_qec",
    "qv_rydberg_udmis_evolve": "optimization",
    "qv_fermi_hubbard_12q_mott_quench": "many_body",
    "qv_floquet_discrete_time_crystal_12q": "many_body",
    "qv_quantum_gibbs_tfd_and_qbm": "optimization",
    "qv_photonic_boson_sampling_benchmark": "many_body",
    "qv_majorana_topological_braiding_benchmark": "many_body",
    "qv_2d_ising_4x4_phase_transition_lanczos": "many_body",
    "qv_lih_8q_uccsd_fci_pes_benchmark": "chemistry",
    "qv_soft_iq_llr_qec_decoder_benchmark": "ftqc_qec",
    "qv_quantum_annealing_cd_12q_benchmark": "optimization",
    "qv_shor_ecdlp_statevector": "cryptanalysis",
}


def _load_benchmark_summary() -> Optional[Dict[str, Any]]:
    path = Path(__file__).resolve().parents[2] / "benchmarks" / "results_20core.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

    sv20 = next((r for r in data.get("statevector_scaling", []) if r.get("qubits") == 20), {})
    st2048 = next((r for r in data.get("stabilizer_scaling", []) if r.get("qubits") == 2048), {})
    mps96 = next((r for r in data.get("mps_scaling", []) if r.get("qubits") == 96), {})
    sc = data.get("surface_code_2d_threshold", {})
    e20 = data.get("cpp20_engines_8_to_20", {})

    return {
        "suite": data.get("suite", "QuantumVista 20-Core Benchmark"),
        "timestamp_utc": data.get("timestamp_utc"),
        "wall_sec": data.get("total_suite_wall_sec"),
        "cpu_cores": data.get("hardware", {}).get("cpu_count_logical"),
        "highlights": {
            "sv_20q_ms": sv20.get("cpp20_median_ms"),
            "stabilizer_2048q_ms": st2048.get("elapsed_ms"),
            "mps_96q_ms": mps96.get("elapsed_ms"),
            "surface_code_decodes_per_sec": sc.get("overall_trials_per_sec"),
            "boson_18x18_gops": e20.get("photonic_boson_sampling_18x18", {}).get("max_n_glynn_gops"),
            "soft_iq_peak_suppression": e20.get("soft_iq_llr_spacetime_qec", {}).get("peak_suppression_factor"),
            "lih_8q_max_err_mha": e20.get("lih_8q_givens_uccsd_pes", {}).get("max_uccsd_error_mha"),
            "cd_anneal_12q_gain": e20.get("counterdiabatic_anneal_12q_spin_glass", {}).get("t1p0_cd_probability_gain"),
        },
    }


def build_system_doctor_payload(
    *,
    uptime_sec: float,
    storage_metrics: Dict[str, Any],
    cache_metrics: Dict[str, Any],
    rate_limiter_stats: Dict[str, Any],
    http_telemetry: Dict[str, Any],
    ws_active_connections: int,
    recent_audit_events: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Assemble full Platform Diagnostics JSON for `GET /api/v1/system/doctor`."""
    base = run_doctor_check()
    missing_set = set(base.get("missing_symbols", []))
    symbols_matrix = [
        {
            "index": idx + 1,
            "symbol": sym,
            "domain": SYMBOL_DOMAIN_MAP.get(sym, "core"),
            "loaded": sym not in missing_set,
        }
        for idx, sym in enumerate(EXPECTED_CPP20_SYMBOLS)
    ]
    bridge_ok = is_qcontrolos_bridge_available()
    loaded_count = sum(1 for item in symbols_matrix if item["loaded"])
    native_ok = bool(base.get("cpp_core_info", {}).get("native_cpp_loaded", False))
    simulator_fabric = {
        "pure_software_ready": bool(native_ok and loaded_count == len(EXPECTED_CPP20_SYMBOLS)),
        "engines_loaded": loaded_count,
        "engines_total": len(EXPECTED_CPP20_SYMBOLS),
        "backends": [
            {"id": "statevector", "name": "C++20 AVX2 态矢仿真器", "max_qubits": 24, "ready": "qv_sv_run_circuit" not in missing_set},
            {"id": "stabilizer", "name": "C++20 位压缩稳定子仿真器", "max_qubits": 2048, "ready": "qv_stab_run_shots" not in missing_set},
            {"id": "mps_tebd", "name": "C++20 MPS / TEBD 张量网络", "max_qubits": 96, "ready": ("qv_mps_run_circuit" not in missing_set and "qv_tebd_spin_chain_dynamics" not in missing_set)},
            {"id": "density_matrix", "name": "C++20 精确 Kraus 密度矩阵", "max_qubits": 10, "ready": "qv_dm_run_noisy_circuit" not in missing_set},
            {"id": "mpo", "name": "C++20 含噪 MPO 张量网络", "max_qubits": 24, "ready": "qv_mpo_run_noisy_circuit" not in missing_set},
        ],
    }
    return {
        **base,
        "version": __version__,
        "pure_software_mode": True,
        "uptime_sec": round(float(uptime_sec), 2),
        "symbols_matrix": symbols_matrix,
        "simulator_fabric": simulator_fabric,
        "bridge": {
            "connected": bridge_ok,
            "target": "Pure-Software Emulated Twin" if not bridge_ok else "Optional External Pulse Twin",
            "mode": "live_qcontrolos_cpp20_fpga_vm" if bridge_ok else "standalone_emulated_pulse_twin",
        },
        "benchmark_summary": _load_benchmark_summary(),
        "storage": storage_metrics,
        "cache": cache_metrics,
        "rate_limiter": rate_limiter_stats,
        "http_telemetry": dict(http_telemetry),
        "ws_active_connections": int(ws_active_connections),
        "recent_audit_events": recent_audit_events,
    }


def _extract_job_distribution(job: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Extract normalized distribution rows and scalar summary from a persisted job record."""
    result = job.get("result") or {}
    shots = int(job.get("shots", 1024))
    rows: List[Dict[str, Any]] = []
    summary: Dict[str, Any] = {
        "job_id": job["job_id"],
        "job_name": job["job_name"],
        "job_type": job["job_type"],
        "backend_id": job["backend_id"],
        "status": job["status"],
        "shots": shots,
        "opt_level": job.get("opt_level"),
        "elapsed_ms": job.get("elapsed_ms"),
    }

    raw_probs = result.get("raw_probabilities")
    mit_probs = result.get("mitigated_probabilities")
    counts = result.get("counts")

    if isinstance(raw_probs, dict) or isinstance(mit_probs, dict):
        rp = raw_probs if isinstance(raw_probs, dict) else {}
        mp = mit_probs if isinstance(mit_probs, dict) else {}
        all_keys = sorted(set(rp.keys()) | set(mp.keys()), key=lambda k: -float(mp.get(k, rp.get(k, 0.0))))
        for bs in all_keys:
            r_val = float(rp.get(bs, 0.0))
            m_val = float(mp.get(bs, r_val))
            rows.append(
                {
                    "key": str(bs),
                    "raw_probability": round(r_val, 6),
                    "mitigated_probability": round(m_val, 6),
                    "estimated_counts": int(round(m_val * shots)),
                }
            )
        comp = result.get("compilation")
        if isinstance(comp, dict):
            summary["inserted_swaps"] = comp.get("inserted_swaps")
            summary["estimated_fidelity"] = comp.get("estimated_fidelity")
            summary["total_duration_ns"] = comp.get("total_duration_ns")
    elif isinstance(counts, dict) and counts:
        total_cnt = max(1, sum(int(v) for v in counts.values()))
        for bs, cnt in sorted(counts.items(), key=lambda kv: -int(kv[1])):
            p_val = int(cnt) / total_cnt
            rows.append(
                {
                    "key": str(bs),
                    "raw_probability": round(p_val, 6),
                    "mitigated_probability": round(p_val, 6),
                    "estimated_counts": int(cnt),
                }
            )
    else:
        for k, v in result.items():
            if isinstance(v, (int, float, str, bool)):
                rows.append(
                    {
                        "key": str(k),
                        "raw_probability": None,
                        "mitigated_probability": None,
                        "estimated_counts": v,
                    }
                )
    return rows, summary


def build_job_export_json(job: Dict[str, Any]) -> Dict[str, Any]:
    rows, summary = _extract_job_distribution(job)
    return {
        "export_format": "json",
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "platform_version": __version__,
        "summary": summary,
        "distribution": rows,
        "job": job,
    }


def build_job_export_csv(job: Dict[str, Any]) -> str:
    rows, _summary = _extract_job_distribution(job)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "job_id",
            "backend_id",
            "job_type",
            "status",
            "bitstring_or_metric",
            "raw_probability",
            "mitigated_probability",
            "count_or_value",
        ]
    )
    if not rows:
        writer.writerow([job["job_id"], job["backend_id"], job["job_type"], job["status"], "N/A", "", "", ""])
    else:
        for r in rows:
            writer.writerow(
                [
                    job["job_id"],
                    job["backend_id"],
                    job["job_type"],
                    job["status"],
                    r["key"],
                    "" if r["raw_probability"] is None else r["raw_probability"],
                    "" if r["mitigated_probability"] is None else r["mitigated_probability"],
                    r["estimated_counts"],
                ]
            )
    return buf.getvalue()
