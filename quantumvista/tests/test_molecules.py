"""STO-3G integrals and energies of H2 and HeH+ against published and PySCF values; fermion mappings."""

import numpy as np
import pytest

from quantumvista.verticals import (
    bravyi_kitaev_transform, build_h2_sto3g_4q_fermion_hamiltonian, compare_jw_vs_bk_h2,
    compute_h2_dissociation_pes, compute_heh_plus_pes, group_qwc_paulis, jordan_wigner_transform,
    pauli_hamiltonian_to_matrix,
)
from quantumvista.verticals.molecular_pes import HEH_PLUS, sto3g_diatomic


@pytest.mark.parametrize("r,rhf,fci", [(0.74, -1.1167593, -1.1372838), (0.7414, -1.1166844, -1.1372702)])
def test_h2_energies(r, rhf, fci):
    """Reference values in hartree for STO-3G: PySCF at 0.74 angstrom, OpenFermion at 0.7414 angstrom."""
    point = compute_h2_dissociation_pes([r])["curve"][0]
    assert point["rhf_energy_ha"] == pytest.approx(rhf, abs=5e-7)
    assert point["fci_energy_ha"] == pytest.approx(fci, abs=5e-7)
    assert point["fci_energy_ha"] - 1e-9 <= point["vqe_energy_ha"] <= point["rhf_energy_ha"]


def test_h2_dissociates_into_two_hydrogen_atoms():
    point = compute_h2_dissociation_pes([8.0])["curve"][0]
    assert point["fci_energy_ha"] == pytest.approx(2 * -0.46658185, abs=2e-5)  # STO-3G hydrogen atom
    assert point["rhf_energy_ha"] > point["fci_energy_ha"] + 0.2  # restricted Hartree-Fock fails here


def test_heh_plus_matches_the_textbook():
    """Szabo and Ostlund, Modern Quantum Chemistry, section 3.5.3: S12 = 0.4508, E = -2.860662 at 1.4632 bohr."""
    ints = sto3g_diatomic(1.4632, **HEH_PLUS)
    assert ints["overlap"] == pytest.approx(0.4508, abs=1e-4)
    curve = compute_heh_plus_pes([1.4632 * 0.529177210903])["curve"]
    assert curve[0]["rhf_energy_ha"] == pytest.approx(-2.860662, abs=2e-5)
    assert curve[0]["fci_energy_ha"] < curve[0]["rhf_energy_ha"]


def test_both_mappings_have_the_spectrum_of_the_fermions():
    n, terms = build_h2_sto3g_4q_fermion_hamiltonian()
    dim = 1 << n
    # Annihilation operators written down in occupation space, independent of any mapping to qubits.
    a = []
    for q in range(n):
        m = np.zeros((dim, dim))
        for k in range(dim):
            if k >> q & 1:
                m[k ^ 1 << q, k] = (-1) ** bin(k & (1 << q) - 1).count("1")
        a.append(m)
    direct = np.zeros((dim, dim))
    for term in terms:
        product = np.eye(dim)
        for q, dagger in term.ops:
            product = product @ (a[q].T if dagger else a[q])
        direct += np.real(term.coeff) * product
    want = np.linalg.eigvalsh(direct)
    for transform in (jordan_wigner_transform, bravyi_kitaev_transform):
        got = np.linalg.eigvalsh(pauli_hamiltonian_to_matrix(transform(terms, n)))
        assert np.max(np.abs(got - want)) < 1e-10


def test_comparison_report_and_measurement_groups():
    report = compare_jw_vs_bk_h2()
    assert report["ground_energy_ha"] == pytest.approx(-1.13730604, abs=2e-6)
    assert report["max_spectrum_difference"] < 1e-10
    _, terms = build_h2_sto3g_4q_fermion_hamiltonian()
    ham = jordan_wigner_transform(terms, 4)
    groups = group_qwc_paulis(ham)
    text = str(groups)
    assert all(p in text for p in ham if set(p) != {"I"})
