"""Example 06: Ab-Initio Molecular Spectroscopy & Strongly Correlated Matter —
H2 STO-3G VQD All-4-State Spectrum + 12Q Fermi-Hubbard Mott Quench + 14-site Lanczos.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantumvista.simulators.cpp_engine import (
    run_fermi_hubbard_12q_mott_quench_cpp,
)
from quantumvista.verticals import run_vqd_excited_states_h2
from quantumvista.verticals.spin_models import lowest_levels


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 80)
    print("  QuantumVista v5.6 Example 06: VQD, Fermi-Hubbard and Lanczos")
    print("=" * 80)

    vqd = run_vqd_excited_states_h2()
    print(f"[1] VQD H2 STO-3G (S0/T1/S1/S2): max error={vqd['max_abs_error_all_states_ha']:.3e} Ha | orthogonality={vqd['max_orthogonality_overlap']:.2e}")

    hub = run_fermi_hubbard_12q_mott_quench_cpp()
    print(f"[2] 12Q Fermi-Hubbard Mott Quench ({hub['elapsed_ms']} ms): Mott doublon suppression={hub['mott_doublon_suppression_ratio']}x | U(1) err={hub['max_n_up_conservation_err']}")

    lan = lowest_levels("heisenberg_chain", n=14)
    print(f"[3] 14-site Heisenberg-type chain, Lanczos ({lan['elapsed_ms']} ms): E0={lan['ground_energy']:.9f}, "
          f"residual {lan['residual_norms'][0]:.1e}, converged {lan['ground_energy_converged']}")


if __name__ == "__main__":
    main()
