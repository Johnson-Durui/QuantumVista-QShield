"""
Example 11 — QuantumVista Cloud Enterprise v6.0 Batch Primitives Runtime V2 Showcase:
  1. Intelligent Heterogeneous C++20 Engine Auto-Routing across a single mixed batch:
       - Pure Clifford Sampler PUBs       -> C++20 64-Bit Bit-Packed POPCNT Stabilizer
       - General Non-Clifford / Estimator -> C++20 SoA AVX2+FMA Statevector + Native Pauli <P>
       - Noisy PUBs (n <= 10)             -> C++20 Exact Kraus Density Matrix (T1/T2 + Depol)
  2. SHA-256 Compilation Artifact Deduplication across repeated OpenQASM 2.0 workloads.
  3. Exact Pauli Expectation Values (<ZZ>, <XX>, <YY>, <ZI>, <IZ>) and LSB bitstring consistency.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quantumvista.runtime import execute_runtime_batch_pubs

BELL_CLIFFORD_QASM = """
OPENQASM 2.0;
include "qelib1.inc";
qreg q[2];
h q[0];
cx q[0], q[1];
""".strip()

GHZ4_CLIFFORD_QASM = """
OPENQASM 2.0;
include "qelib1.inc";
qreg q[4];
h q[0];
cx q[0], q[1];
cx q[1], q[2];
cx q[2], q[3];
""".strip()

NON_CLIFFORD_RY_BELL_QASM = """
OPENQASM 2.0;
include "qelib1.inc";
qreg q[2];
ry(1.5707963267948966) q[0];
cx q[0], q[1];
""".strip()

ASYM_X0_QASM = """
OPENQASM 2.0;
include "qelib1.inc";
qreg q[2];
x q[0];
""".strip()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 88)
    print("  QuantumVista Cloud Enterprise v6.0 — Batch Primitives Runtime V2 (Sampler & Estimator)")
    print("=" * 88)

    pubs = [
        {
            "pub_id": "pub_01_bell_clifford_sampler",
            "primitive": "sampler",
            "qasm": BELL_CLIFFORD_QASM,
            "shots": 1024,
        },
        {
            "pub_id": "pub_02_bell_noisy_estimator_cached",
            "primitive": "estimator",
            "qasm": BELL_CLIFFORD_QASM,
            "noisy": True,
            "observables": [
                {"pauli": "ZZ", "coeff": 0.5},
                {"pauli": "XX", "coeff": 0.5},
                {"pauli": "YY", "coeff": -0.5},
            ],
        },
        {
            "pub_id": "pub_03_bell_noisy_sampler_cached",
            "primitive": "sampler",
            "qasm": BELL_CLIFFORD_QASM,
            "noisy": True,
            "shots": 512,
        },
        {
            "pub_id": "pub_04_nonclifford_ry_estimator",
            "primitive": "estimator",
            "qasm": NON_CLIFFORD_RY_BELL_QASM,
            "observables": [
                {"pauli": "ZZ", "coeff": 1.0},
                {"pauli": "XX", "coeff": 1.0},
            ],
        },
        {
            "pub_id": "pub_05_ghz4_clifford_sampler",
            "primitive": "sampler",
            "qasm": GHZ4_CLIFFORD_QASM,
            "shots": 1024,
        },
        {
            "pub_id": "pub_06_lsb_x0_stabilizer_check",
            "primitive": "sampler",
            "qasm": ASYM_X0_QASM,
            "shots": 256,
        },
    ]

    report = execute_runtime_batch_pubs(
        pubs=pubs,
        backend_id="wukong_12q_grid",
        opt_level=3,
        seed=2026,
    )

    print(
        f"\nBatch Runtime  : {report['runtime']} | Backend: {report['backend_id']} (O{report['opt_level']})\n"
        f"Total PUBs     : {report['total_pubs']} | Compile Cache Hits: {report['compile_cache_hits']} "
        f"({report['compile_cache_hit_ratio'] * 100.0:.1f}%) | Wall Time: {report['total_batch_ms']:.3f} ms"
    )
    print(f"Engine Routing : {report['engine_routing_histogram']}")

    print("\nPer-PUB Telemetry & Results:")
    for item in report["results"]:
        spans = item["trace_spans_ms"]
        comp = item["compilation"]
        cache_tag = "CACHE-HIT " if item["compile_cache_hit"] else "CACHE-MISS"
        print(
            f"\n  [{item['pub_id']}] primitive={item['primitive']} | {cache_tag} | "
            f"engine={item['routed_engine']}"
        )
        print(
            f"    Compile: depth={comp['compiled_depth']} swaps={comp['inserted_swaps']} "
            f"est_fid={comp['estimated_fidelity']} vz={comp['virtual_z_gates']} | "
            f"Spans(ms): parse={spans['parse_ms']} compile={spans['compile_ms']} exec={spans['exec_ms']}"
        )
        if "noisy_telemetry" in item:
            nt = item["noisy_telemetry"]
            print(
                f"    Kraus DM: fidelity_vs_ideal={nt['state_fidelity_vs_ideal']} | "
                f"purity={nt['purity']} | trace={nt['trace']}"
            )
        if item["primitive"] == "sampler":
            top_counts = dict(sorted(item["counts"].items(), key=lambda kv: (-kv[1], kv[0]))[:4])
            print(f"    Counts  : {top_counts}")
        else:
            terms_str = ", ".join(
                f"{t['coeff']:+.2f}*<{t['pauli']}>={t['expectation']:+.6f}"
                for t in item["observable_terms"]
            )
            print(f"    <H>     : {item['expectation_value']:+.6f}  [{terms_str}]")

    # Sanity assertions so running the example also acts as an end-to-end smoke check
    assert report["total_pubs"] == 6
    assert report["compile_cache_hits"] == 2
    assert len(report["engine_routing_histogram"]) == 3
    assert report["results"][5]["counts"] == {"01": 256}
    assert abs(report["results"][3]["expectation_value"] - 2.0) < 1e-5
    print("\n[OK] All heterogeneous routing, SHA-256 cache dedup, Pauli <H>, and LSB assertions passed!")
    print("=" * 88)


if __name__ == "__main__":
    main()
