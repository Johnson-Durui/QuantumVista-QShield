"""Example 06: Ab-Initio Molecular Spectroscopy & Strongly Correlated Matter —
H2 STO-3G VQD All-4-State Spectrum + 12Q Fermi-Hubbard Mott Quench + 14Q Lanczos FCI.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantumvista.simulators.cpp_engine import (
    benchmark_lanczos_14q_and_8q_validation,
    run_fermi_hubbard_12q_mott_quench_cpp,
)
from quantumvista.verticals import run_vqd_excited_states_h2


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 80)
    print("  QuantumVista v5.6 Example 06: Ab-Initio VQD, Fermi-Hubbard & 14Q Lanczos FCI")
    print("=" * 80)

    vqd = run_vqd_excited_states_h2()
    print(f"[1] VQD H2 STO-3G (S0/T1/S1/S2): max error={vqd['max_abs_error_all_states_ha']:.3e} Ha | orthogonality={vqd['max_orthogonality_overlap']:.2e}")

    hub = run_fermi_hubbard_12q_mott_quench_cpp()
    print(f"[2] 12Q Fermi-Hubbard Mott Quench ({hub['elapsed_ms']} ms): Mott doublon suppression={hub['mott_doublon_suppression_ratio']}x | U(1) err={hub['max_n_up_conservation_err']}")

    lan = benchmark_lanczos_14q_and_8q_validation()
    l14 = lan["lanczos_14q"]
    print(f"[3] 14Q Matrix-Free Lanczos FCI ({l14['elapsed_ms']} ms): E0={l14['ground_energy_e0']} | RAM {l14['matrix_free_ram_mb']} MB vs {l14['dense_eigh_ram_gb']} GB dense")


if __name__ == "__main__":
    main()
