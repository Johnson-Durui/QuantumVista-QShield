"""
Example 12 — QuantumVista Cloud Enterprise v7.0 Full-Stack Product Showcase:
  1. Persistent Saved Workspace Circuits CRUD (4 seeded engineering starters + create/update/delete).
  2. Live QPU Coupling-Map Topology & Per-Qubit/Coupler Calibration Telemetry.
  3. Interactive Transpiler Pipeline Diff (7-Pass SABRE O3 + Optional ZX-Calculus Reduction).
  4. Batch Primitives Runtime V2 (Sampler & Estimator PUBs with SHA-256 compile cache dedup).
  5. 50-Mode Enterprise Domain Solver Catalog (5 domains) + live C++20 8Q LiH UCCSD PES run.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quantumvista import __version__
from quantumvista.cloud_api import (
    CloudRepository,
    build_fleet_topology_payload,
    get_solvers_catalog,
    inspect_compilation_pipeline,
    parse_qasm_circuit,
)
from quantumvista.runtime import execute_runtime_batch_pubs
from quantumvista.simulators.cpp_engine import run_lih_8q_uccsd_pes_cpp


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 90)
    print(f"  QuantumVista Cloud Enterprise v{__version__} — Workspaces, Transpiler Diff & 50-Solver Catalog")
    print("=" * 90)

    # 1. Persistent Saved Workspace Circuits CRUD (isolated temp SQLite WAL DB)
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_url = f"sqlite:///{(Path(tmp_dir) / 'example12_cloud_v7.db').as_posix()}"
        repo = CloudRepository(database_url=db_url)
        try:
            starters = repo.list_workspace_circuits()
            print(f"\n[1/5] Saved Workspaces CRUD (SQLAlchemy {repo.driver_name})")
            print(f"  - Seeded engineering starter templates: {len(starters)}")
            for s in starters:
                assert "\u2192" not in s["qasm"], f"Unicode arrow detected in starter '{s['name']}'"
                print(f"      * {s['name']:34s} | {s['num_qubits']}Q | {s['gate_count']:2d} gates | {s['backend_id']}")

            custom_qasm = (
                'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\ncreg c[4];\n'
                "h q[0];\nt q[0];\ncx q[0],q[1];\nt q[0];\ncx q[0],q[1];\ntdg q[0];\ntdg q[0];\n"
                "h q[1];\nx q[1];\nh q[1];\nz q[1];\ncx q[0],q[3];\nmeasure q[0] -> c[0];"
            )
            parsed = parse_qasm_circuit(custom_qasm)
            created = repo.create_workspace_circuit(
                name="4Q ZX-SABRE Telemetry Probe",
                description="Example 12 saved circuit project",
                qasm=custom_qasm,
                backend_id="wukong_12q_grid",
                tags=["compiler", "zx-opt"],
                num_qubits=parsed.num_qubits,
                gate_count=len(parsed.ops),
            )
            updated = repo.update_workspace_circuit(created["id"], name="4Q ZX-SABRE Probe (Updated)")
            assert updated is not None and updated["name"] == "4Q ZX-SABRE Probe (Updated)"
            deleted = repo.delete_workspace_circuit(created["id"])
            assert deleted is True
            print(f"  - CRUD lifecycle verified (created -> updated -> deleted id={created['id']})")

            # 2. QPU Coupling-Map Topology & Calibration Telemetry
            topo = build_fleet_topology_payload(
                all_job_stats=repo.backend_job_stats(),
                calibrations_fetcher=repo.list_calibrations,
            )
            print(f"\n[2/5] QPU Fleet Topology & Live Calibration ({len(topo['backends'])} backends)")
            for b in topo["backends"]:
                sm = b["summary"]
                print(
                    f"  - {b['display_name']:12s} ({b['num_qubits']:2d}Q, {len(b['edges']):2d} couplers): "
                    f"Median T1={sm['median_t1_us']} us | Avg 2Q Fid={sm['avg_2q_fidelity']:.4f} | Status={b['status']}"
                )
        finally:
            repo.close()

    # 3. Interactive Transpiler Pipeline Diff (O3 vs O3 + ZX-Calculus)
    rep_no_zx = inspect_compilation_pipeline(custom_qasm, backend_id="wukong_12q_grid", opt_level=3, enable_zx=False)
    rep_zx = inspect_compilation_pipeline(custom_qasm, backend_id="wukong_12q_grid", opt_level=3, enable_zx=True)
    assert "\u2192" not in rep_zx["compiled_qasm"]
    print("\n[3/5] Transpiler Pipeline Diff (7-Pass SABRE O3 vs O3 + ZX-Calculus)")
    print(
        f"  - Input Circuit   : {rep_no_zx['original']['total_gates']} gates "
        f"(2Q={rep_no_zx['original']['two_qubit_gates']}, T={rep_no_zx['original']['t_count']}, depth={rep_no_zx['original']['dag_depth']})"
    )
    print(
        f"  - O3 (SABRE only) : {rep_no_zx['compiled']['total_gates']} native gates, "
        f"SWAPs={rep_no_zx['routing']['inserted_swaps']}, F_est={rep_no_zx['routing']['estimated_fidelity']:.4f}"
    )
    print(
        f"  - O3 + ZX-Opt     : {rep_zx['compiled']['total_gates']} native gates, "
        f"SWAPs={rep_zx['routing']['inserted_swaps']}, F_est={rep_zx['routing']['estimated_fidelity']:.4f}, "
        f"ZX exact={rep_zx['zx_summary']['verified_exact']}"
    )

    # 4. Batch Primitives Runtime V2 (SHA-256 compile cache + heterogeneous C++20 routing)
    bell_qasm = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0],q[1];'
    batch = execute_runtime_batch_pubs(
        pubs=[
            {"pub_id": "bell_stab", "primitive": "sampler", "execution_mode": "stabilizer", "qasm": bell_qasm, "shots": 512},
            {"pub_id": "bell_dm_est", "primitive": "estimator", "execution_mode": "density_matrix", "qasm": bell_qasm, "observables": ["ZZ", "XX"]},
            {"pub_id": "bell_sv_samp", "primitive": "sampler", "execution_mode": "statevector", "qasm": bell_qasm, "shots": 512},
        ],
        backend_id="wukong_12q_grid",
        opt_level=3,
        seed=2026,
    )
    print("\n[4/5] Batch Primitives Runtime V2")
    print(
        f"  - PUBs={batch['total_pubs']} | SHA-256 Cache Hits={batch['compile_cache_hits']} "
        f"({batch['compile_cache_hit_ratio'] * 100:.1f}%) | Wall={batch['total_batch_ms']} ms"
    )
    print(f"  - Engine Routing  : {batch['engine_routing_histogram']}")

    # 5. 50-Mode Enterprise Domain Solver Catalog + Live C++20 8Q LiH Solver
    catalog = get_solvers_catalog()
    lih = run_lih_8q_uccsd_pes_cpp(max_iters=140)
    print(f"\n[5/5] Domain Solver Catalog ({catalog['total_solvers']} modes across {len(catalog['domains'])} domains)")
    for d in catalog["domains"]:
        print(f"  - {d['id']:13s} ({d['count']:2d} solvers) : {d['name']}")
    print(
        f"  - Live C++20 8Q LiH UCCSD PES: R_eq={lih['kpis']['equilibrium_r_angstrom']} A | "
        f"Max UCCSD err={lih['kpis']['max_uccsd_error_mha']} mHa ({lih['elapsed_ms']} ms)"
    )
    print("\n" + "=" * 90)


if __name__ == "__main__":
    main()
