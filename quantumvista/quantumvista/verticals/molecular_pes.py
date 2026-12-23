"""H2 and HeH+ in the STO-3G basis, from the integrals up.

One- and two-electron integrals of contracted 1s Gaussians are evaluated in
closed form (Szabo and Ostlund, Modern Quantum Chemistry, appendix A and
section 3.5), the restricted Hartree-Fock equations are iterated to
self-consistency, and the Hamiltonian is mapped to four qubits with the
Jordan-Wigner transformation. "fci" is the exact ground energy in this basis
(two electrons, S_z = 0). "vqe" is the minimum over a small ansatz evaluated on
an exact state vector: one double excitation, plus a single excitation for
HeH+. H2 has only two configurations of the right symmetry, so for H2 the
one-parameter ansatz is exact by construction, not an achievement.

STO-3G is a minimal basis: these energies are far from those of the real
molecules.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from .fermion_mapper import FermionTerm, jordan_wigner_transform, pauli_hamiltonian_to_matrix

__all__ = ["BOHR_PER_ANGSTROM", "sto3g_diatomic", "diatomic_fermion_hamiltonian", "compute_h2_dissociation_pes",
           "compute_heh_plus_pes"]

BOHR_PER_ANGSTROM = 1.8897261246257702
CHEMICAL_ACCURACY_MHA = 1.6

# STO-3G 1s primitives for zeta = 1 (Szabo and Ostlund, table 3.3) and the scale factors used for molecules.
_ALPHA = np.array([0.109818, 0.405771, 2.22766])
_COEFF = np.array([0.444635, 0.535328, 0.154329])
H2 = {"zetas": (1.24, 1.24), "charges": (1.0, 1.0)}
HEH_PLUS = {"zetas": (2.0925, 1.24), "charges": (2.0, 1.0)}

# Two electrons with S_z = 0; spin orbitals are (orbital 0 up, orbital 0 down, orbital 1 up, orbital 1 down).
_SECTOR = [0b0011, 0b0110, 0b1001, 0b1100]


def _boys_f0(x: float) -> float:
    if x < 1e-8:
        return 1.0 - x / 3.0 + x * x / 10.0
    return 0.5 * math.sqrt(math.pi / x) * math.erf(math.sqrt(x))


def sto3g_diatomic(r_bohr: float, zetas: Sequence[float], charges: Sequence[float]) -> Dict[str, Any]:
    """Integrals and restricted Hartree-Fock solution of a two-electron diatomic molecule, atoms r_bohr apart."""
    if not 0.3 <= r_bohr <= 40.0:
        raise ValueError("the bond length must be between 0.3 and 40 bohr")
    centers = (0.0, float(r_bohr))
    # primitives[atom] = [(exponent, coefficient including the normalisation), ...]
    prim = [[(a * z * z, c * (2.0 * a * z * z / math.pi) ** 0.75) for a, c in zip(_ALPHA, _COEFF)] for z in zetas]
    s_ao, t_ao, v_ao = np.zeros((2, 2)), np.zeros((2, 2)), np.zeros((2, 2))
    pairs: Dict[Tuple[int, int], List[Tuple[float, float, float]]] = {}
    for a in range(2):
        for b in range(2):
            r2 = (centers[a] - centers[b]) ** 2
            pairs[a, b] = []
            for ai, ci in prim[a]:
                for bj, cj in prim[b]:
                    p = ai + bj
                    mu = ai * bj / p
                    rp = (ai * centers[a] + bj * centers[b]) / p
                    k = ci * cj * math.exp(-mu * r2)
                    pairs[a, b].append((p, rp, k))
                    s = (math.pi / p) ** 1.5 * k
                    s_ao[a, b] += s
                    t_ao[a, b] += mu * (3.0 - 2.0 * mu * r2) * s
                    for z, rc in zip(charges, centers):
                        v_ao[a, b] -= z * (2.0 * math.pi / p) * k * _boys_f0(p * (rp - rc) ** 2)
    eri = np.zeros((2, 2, 2, 2))  # chemists' notation (ab|cd)
    for (a, b), left in pairs.items():
        for (c, d), right in pairs.items():
            eri[a, b, c, d] = sum(
                k1 * k2 * 2.0 * math.pi ** 2.5 / (p * q * math.sqrt(p + q)) * _boys_f0(p * q / (p + q) * (rp - rq) ** 2)
                for p, rp, k1 in left for q, rq, k2 in right)

    h_core = t_ao + v_ao
    e_nuc = charges[0] * charges[1] / r_bohr
    w, v = np.linalg.eigh(s_ao)
    x = v @ np.diag(w ** -0.5) @ v.T  # symmetric orthogonalisation
    density = np.zeros((2, 2))
    e_rhf, converged, iterations = 0.0, False, 0
    c_mo = np.eye(2)
    for iterations in range(1, 201):
        fock = h_core + np.einsum("rs,pqrs->pq", density, eri) - 0.5 * np.einsum("rs,prqs->pq", density, eri)
        _, c_orth = np.linalg.eigh(x.T @ fock @ x)
        c_mo = x @ c_orth
        new = 2.0 * np.outer(c_mo[:, 0], c_mo[:, 0])
        fock_new = h_core + np.einsum("rs,pqrs->pq", new, eri) - 0.5 * np.einsum("rs,prqs->pq", new, eri)
        e_new = float(e_nuc + 0.5 * np.sum(new * (h_core + fock_new)))
        converged = float(np.max(np.abs(new - density))) < 1e-10
        density, e_rhf = new, e_new
        if converged:
            break
    if not converged:
        raise RuntimeError(f"the Hartree-Fock iteration did not converge at R = {r_bohr} bohr")
    return {
        "overlap": float(s_ao[0, 1]),
        "e_nuclear": float(e_nuc),
        "rhf_energy": e_rhf,
        "scf_iterations": iterations,
        "h_mo": c_mo.T @ h_core @ c_mo,
        "eri_mo": np.einsum("pi,qj,rk,sl,pqrs->ijkl", c_mo, c_mo, c_mo, c_mo, eri),
    }


def diatomic_fermion_hamiltonian(ints: Dict[str, Any]) -> List[FermionTerm]:
    """Second-quantised Hamiltonian on four spin orbitals; spin orbital 2k + s is orbital k with spin s."""
    h, eri = ints["h_mo"], ints["eri_mo"]
    terms = [FermionTerm(ints["e_nuclear"], ())]
    for p in range(4):
        for q in range(4):
            if p % 2 == q % 2 and abs(h[p // 2, q // 2]) > 1e-12:
                terms.append(FermionTerm(float(h[p // 2, q // 2]), ((p, 1), (q, 0))))
    for p in range(4):
        for q in range(4):
            for r in range(4):
                for s in range(4):
                    if p == q or r == s or p % 2 != s % 2 or q % 2 != r % 2:
                        continue
                    v = float(eri[p // 2, s // 2, q // 2, r // 2])
                    if abs(v) > 1e-12:
                        terms.append(FermionTerm(0.5 * v, ((p, 1), (q, 1), (r, 0), (s, 0))))
    return terms


def _rotate(psi: np.ndarray, pauli: np.ndarray, theta: float) -> np.ndarray:
    """exp(i theta P) |psi> for a Pauli string P."""
    return math.cos(theta) * psi + 1j * math.sin(theta) * (pauli @ psi)


def _curve(bond_lengths: Sequence[float], atoms: Dict[str, Any], with_singles: bool) -> List[Dict[str, float]]:
    double = pauli_hamiltonian_to_matrix({"XYXX": 1.0})
    single_up = pauli_hamiltonian_to_matrix({"YZXI": 1.0})
    single_dn = pauli_hamiltonian_to_matrix({"IYZX": 1.0})
    hf = np.zeros(16, dtype=np.complex128)
    hf[0b0011] = 1.0
    out: List[Dict[str, float]] = []
    for r_ang in bond_lengths:
        ints = sto3g_diatomic(float(r_ang) * BOHR_PER_ANGSTROM, **atoms)
        h_mat = pauli_hamiltonian_to_matrix(jordan_wigner_transform(diatomic_fermion_hamiltonian(ints), 4))
        e_fci = float(np.linalg.eigvalsh(h_mat[np.ix_(_SECTOR, _SECTOR)])[0])

        def energy(td: float, ts: float) -> float:
            psi = _rotate(_rotate(_rotate(hf, single_up, ts), single_dn, ts), double, td)
            return float(np.real(np.vdot(psi, h_mat @ psi)))

        # Pattern search with shrinking steps; the energy is smooth with one minimum near (0, 0).
        td = ts = 0.0
        best, step = energy(0.0, 0.0), 0.25
        while step > 1e-9:
            for dd, ds in ((step, 0.0), (-step, 0.0)) + (((0.0, step), (0.0, -step)) if with_singles else ()):
                e = energy(td + dd, ts + ds)
                if e < best:
                    best, td, ts = e, td + dd, ts + ds
                    break
            else:
                step *= 0.5
        out.append({
            "bond_length_angstrom": float(r_ang),
            "rhf_energy_ha": ints["rhf_energy"],
            "fci_energy_ha": e_fci,
            "vqe_energy_ha": best,
            "vqe_error_mha": (best - e_fci) * 1000.0,
            "correlation_energy_mha": (ints["rhf_energy"] - e_fci) * 1000.0,
            "scf_iterations": ints["scf_iterations"],
        })
    return out


def _summary(molecule: str, ansatz: str, curve: List[Dict[str, float]], t0: float) -> Dict[str, Any]:
    lowest = min(curve, key=lambda pt: pt["fci_energy_ha"])
    worst = max(pt["vqe_error_mha"] for pt in curve)
    return {
        "molecule": molecule,
        "method": "STO-3G integrals, restricted Hartree-Fock, Jordan-Wigner, exact diagonalisation",
        "vqe_ansatz": ansatz,
        "lowest_point_angstrom": lowest["bond_length_angstrom"],
        "lowest_point_rhf_ha": lowest["rhf_energy_ha"],
        "lowest_point_fci_ha": lowest["fci_energy_ha"],
        "max_vqe_error_mha": worst,
        "vqe_within_chemical_accuracy": worst < CHEMICAL_ACCURACY_MHA,
        "curve": curve,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }


def compute_h2_dissociation_pes(
    bond_lengths: Sequence[float] = (0.40, 0.50, 0.60, 0.735, 0.90, 1.10, 1.35, 1.60, 1.90, 2.20, 2.60),
) -> Dict[str, Any]:
    """Energy of H2 against bond length (angstrom): Hartree-Fock, exact in the basis, and the one-parameter ansatz."""
    t0 = time.perf_counter()
    return _summary("H2, STO-3G (zeta 1.24)", "one double excitation (exact for H2 in this basis)",
                    _curve(bond_lengths, H2, with_singles=False), t0)


def compute_heh_plus_pes(
    bond_lengths: Sequence[float] = (0.50, 0.65, 0.774, 0.95, 1.20, 1.50, 1.90, 2.40),
) -> Dict[str, Any]:
    """The same for HeH+ (zeta 2.0925 and 1.24, as in Szabo and Ostlund, section 3.5.3)."""
    t0 = time.perf_counter()
    return _summary("HeH+, STO-3G (zeta 2.0925 and 1.24)", "one double and one spin-symmetric single excitation",
                    _curve(bond_lengths, HEH_PLUS, with_singles=True), t0)
