"""Fermion-to-qubit mappings and measurement grouping.

* Jordan-Wigner and Bravyi-Kitaev (Seeley, Richard and Love, 2012) transformations of
  second-quantised Hamiltonians. Both give operators with the same spectrum; Bravyi-Kitaev
  strings act on O(log n) qubits instead of O(n).
* Grouping of Pauli strings that commute qubit by qubit, so that one measurement basis
  serves a whole group (greedy DSATUR graph colouring; not guaranteed to be minimal).

Pauli strings list qubit 0 first.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np

# Pauli multiplication table: (p1, p2) -> (phase, product_char)
_PAULI_MUL: Dict[Tuple[str, str], Tuple[complex, str]] = {
    ("I", "I"): (1.0 + 0j, "I"),
    ("I", "X"): (1.0 + 0j, "X"),
    ("I", "Y"): (1.0 + 0j, "Y"),
    ("I", "Z"): (1.0 + 0j, "Z"),
    ("X", "I"): (1.0 + 0j, "X"),
    ("Y", "I"): (1.0 + 0j, "Y"),
    ("Z", "I"): (1.0 + 0j, "Z"),
    ("X", "X"): (1.0 + 0j, "I"),
    ("Y", "Y"): (1.0 + 0j, "I"),
    ("Z", "Z"): (1.0 + 0j, "I"),
    ("X", "Y"): (1j, "Z"),
    ("Y", "X"): (-1j, "Z"),
    ("Y", "Z"): (1j, "X"),
    ("Z", "Y"): (-1j, "X"),
    ("Z", "X"): (1j, "Y"),
    ("X", "Z"): (-1j, "Y"),
}

_PAULI_MAT: Dict[str, np.ndarray] = {
    "I": np.array([[1, 0], [0, 1]], dtype=np.complex128),
    "X": np.array([[0, 1], [1, 0]], dtype=np.complex128),
    "Y": np.array([[0, -1j], [1j, 0]], dtype=np.complex128),
    "Z": np.array([[1, 0], [0, -1]], dtype=np.complex128),
}


@dataclass(frozen=True)
class FermionTerm:
    """Second-quantized term coeff * prod_{(p, action)} a_p^(action), action=1 (dagger) or 0."""

    coeff: complex
    ops: Tuple[Tuple[int, int], ...]


PauliSum = Dict[str, complex]


def multiply_pauli_strings(s1: str, s2: str) -> Tuple[complex, str]:
    """Multiply two n-qubit Pauli strings (little-endian char index = qubit index)."""
    phase: complex = 1.0 + 0j
    chars: List[str] = []
    for c1, c2 in zip(s1, s2):
        p, out = _PAULI_MUL[(c1, c2)]
        phase *= p
        chars.append(out)
    return phase, "".join(chars)


def multiply_pauli_sums(a: PauliSum, b: PauliSum, tol: float = 1e-13) -> PauliSum:
    out: PauliSum = {}
    for sa, ca in a.items():
        if abs(ca) < tol:
            continue
        for sb, cb in b.items():
            if abs(cb) < tol:
                continue
            ph, s_out = multiply_pauli_strings(sa, sb)
            out[s_out] = out.get(s_out, 0j) + ca * cb * ph
    return {k: v for k, v in out.items() if abs(v) >= tol}


def _pauli_from_sets(n_qubits: int, x_set: Sequence[int], z_set: Sequence[int]) -> Tuple[complex, str]:
    """Construct (phase, pauli_str) for (prod_{k in x_set} X_k) * (prod_{k in z_set} Z_k)."""
    x_s = set(x_set)
    z_s = set(z_set)
    phase: complex = 1.0 + 0j
    chars = ["I"] * n_qubits
    for q in range(n_qubits):
        has_x = q in x_s
        has_z = q in z_s
        if has_x and has_z:
            # X * Z = -i * Y
            phase *= -1j
            chars[q] = "Y"
        elif has_x:
            chars[q] = "X"
        elif has_z:
            chars[q] = "Z"
    return phase, "".join(chars)


def _bk_beta_matrix(n: int) -> np.ndarray:
    """Bravyi-Kitaev basis matrix beta_n over GF(2): qubit k stores the parity of the orbitals in row k."""
    m = 1
    while m < n:
        m <<= 1
    mat = np.array([[1]], dtype=np.int64)
    size = 1
    while size < m:
        nxt = np.zeros((2 * size, 2 * size), dtype=np.int64)
        nxt[:size, :size] = mat
        nxt[size:, size:] = mat
        nxt[2 * size - 1, :size] = 1
        mat = nxt
        size *= 2
    return mat[:n, :n].copy()


def _gf2_inverse(mat: np.ndarray) -> np.ndarray:
    """Invert a lower-triangular binary matrix over GF(2)."""
    n = mat.shape[0]
    aug = np.hstack([mat.copy() & 1, np.eye(n, dtype=np.int64)])
    for col in range(n):
        pivot = col
        while pivot < n and aug[pivot, col] == 0:
            pivot += 1
        if pivot == n:
            raise ValueError("Matrix is singular over GF(2).")
        if pivot != col:
            aug[[col, pivot]] = aug[[pivot, col]]
        for row in range(n):
            if row != col and aug[row, col] == 1:
                aug[row] ^= aug[col]
    return aug[:, n:] & 1


def _jw_single_op(n_qubits: int, mode: int, action: int) -> PauliSum:
    """
    Jordan-Wigner mapping:
      a_j^dagger = 0.5 * (X_j + X_j Z_j) * prod_{k<j} Z_k = 0.5 * (X_j - i Y_j) * prod_{k<j} Z_k
      a_j        = 0.5 * (X_j - X_j Z_j) * prod_{k<j} Z_k = 0.5 * (X_j + i Y_j) * prod_{k<j} Z_k
    """
    z_prefix = list(range(mode))
    ph1, s1 = _pauli_from_sets(n_qubits, [mode], z_prefix)
    ph2, s2 = _pauli_from_sets(n_qubits, [mode], z_prefix + [mode])
    sign = 1.0 if action == 1 else -1.0
    out: PauliSum = {}
    out[s1] = out.get(s1, 0j) + 0.5 * ph1
    out[s2] = out.get(s2, 0j) + 0.5 * sign * ph2
    return out


def _bk_single_op(n_qubits: int, mode: int, action: int, beta: np.ndarray, beta_inv: np.ndarray) -> PauliSum:
    """
    Bravyi-Kitaev mapping from the change of basis |n> -> |beta n (mod 2)>:
      X_j^JW -> prod_{k in {j} U U(j)} X_k
      Z_j^JW -> prod_{k in {j} U F(j)} Z_k
      prod_{i<j} Z_i^JW -> prod_{k in P(j)} Z_k
    """
    x_support = [k for k in range(n_qubits) if beta[k, mode] == 1]
    occ_z = {k for k in range(n_qubits) if beta_inv[mode, k] == 1}

    # Parity vector for i < mode in BK basis
    pi_row = np.zeros(n_qubits, dtype=np.int64)
    pi_row[:mode] = 1
    par_vec = (pi_row @ beta_inv) & 1
    p_set = {k for k in range(n_qubits) if par_vec[k] == 1}

    # Term 1: X_support * Z_{P(j)}
    ph1, s1 = _pauli_from_sets(n_qubits, x_support, sorted(p_set))
    # Term 2: X_support * Z_{occ_z XOR P(j)}
    ph2, s2 = _pauli_from_sets(n_qubits, x_support, sorted(occ_z ^ p_set))
    sign = 1.0 if action == 1 else -1.0
    out: PauliSum = {}
    out[s1] = out.get(s1, 0j) + 0.5 * ph1
    out[s2] = out.get(s2, 0j) + 0.5 * sign * ph2
    return out


def _map_fermion_hamiltonian(
    terms: Sequence[FermionTerm], n_qubits: int, mode: str, tol: float = 1e-11
) -> Dict[str, float]:
    beta = _bk_beta_matrix(n_qubits) if mode == "bravyi_kitaev" else None
    beta_inv = _gf2_inverse(beta) if beta is not None else None

    total: PauliSum = {}
    ident = "I" * n_qubits

    for term in terms:
        if abs(term.coeff) < tol:
            continue
        acc: PauliSum = {ident: complex(term.coeff)}
        for orbital, action in term.ops:
            if mode == "jordan_wigner":
                op_sum = _jw_single_op(n_qubits, orbital, action)
            else:
                assert beta is not None and beta_inv is not None
                op_sum = _bk_single_op(n_qubits, orbital, action, beta, beta_inv)
            acc = multiply_pauli_sums(acc, op_sum, tol=tol)
        for p_str, val in acc.items():
            total[p_str] = total.get(p_str, 0j) + val

    cleaned: Dict[str, float] = {}
    for p_str, val in sorted(total.items()):
        if abs(val) >= tol:
            if abs(val.imag) > 1e-7:
                raise ValueError(f"Non-Hermitian residual imaginary coefficient {val} on {p_str}")
            cleaned[p_str] = float(val.real)
    return cleaned


def jordan_wigner_transform(terms: Sequence[FermionTerm], n_qubits: int) -> Dict[str, float]:
    """Map second-quantized fermionic Hamiltonian to qubit Pauli Hamiltonian via Jordan-Wigner."""
    return _map_fermion_hamiltonian(terms, n_qubits, mode="jordan_wigner")


def bravyi_kitaev_transform(terms: Sequence[FermionTerm], n_qubits: int) -> Dict[str, float]:
    """Map second-quantized fermionic Hamiltonian to qubit Pauli Hamiltonian via Bravyi-Kitaev."""
    return _map_fermion_hamiltonian(terms, n_qubits, mode="bravyi_kitaev")


def pauli_hamiltonian_to_matrix(pauli_ham: Dict[str, float]) -> np.ndarray:
    """Dense 2^n x 2^n matrix of a Pauli sum (qubit 0 = least significant bit)."""
    if not pauli_ham:
        return np.zeros((1, 1), dtype=np.complex128)
    n = len(next(iter(pauli_ham)))
    mat = np.zeros((1 << n, 1 << n), dtype=np.complex128)
    for p_str, coeff in pauli_ham.items():
        # Kronecker order: qubit (n-1) kron ... kron qubit 0 so bit 0 is LSB (matches StatevectorSimulator)
        term = np.array([[1.0 + 0j]])
        for q in range(n - 1, -1, -1):
            term = np.kron(term, _PAULI_MAT[p_str[q]])
        mat += coeff * term
    return mat


def pauli_weight_stats(pauli_ham: Dict[str, float]) -> Dict[str, float]:
    non_id = [s for s in pauli_ham if any(c != "I" for c in s)]
    if not non_id:
        return {"num_terms": len(pauli_ham), "avg_pauli_weight": 0.0, "max_pauli_weight": 0}
    weights = [sum(1 for c in s if c != "I") for s in non_id]
    return {
        "num_terms": len(pauli_ham),
        "non_identity_terms": len(non_id),
        "avg_pauli_weight": round(sum(weights) / len(weights), 3),
        "max_pauli_weight": max(weights),
    }


def are_qwc(p1: str, p2: str) -> bool:
    """True if on every qubit the two letters are equal or one of them is I (qubit-wise commuting)."""
    return all(c1 == "I" or c2 == "I" or c1 == c2 for c1, c2 in zip(p1, p2))


def group_qwc_paulis(pauli_ham: Dict[str, float]) -> Dict[str, object]:
    """
    Colour the graph whose edges join strings that do not commute qubit by qubit (greedy DSATUR).
    All strings of one colour can be measured in the same product basis.
    """
    non_id = [p for p in pauli_ham if any(c != "I" for c in p)]
    m = len(non_id)
    if m == 0:
        return {
            "original_terms": len(pauli_ham),
            "non_identity_terms": 0,
            "qwc_groups_count": 0,
            "measurement_reduction_factor": 1.0,
            "groups": [],
        }

    # Build conflict adjacency lists
    adj: List[set[int]] = [set() for _ in range(m)]
    for i in range(m):
        for j in range(i + 1, m):
            if not are_qwc(non_id[i], non_id[j]):
                adj[i].add(j)
                adj[j].add(i)

    # DSATUR greedy coloring
    colors = [-1] * m
    neighbor_colors: List[set[int]] = [set() for _ in range(m)]
    uncolored = set(range(m))

    while uncolored:
        # Pick vertex with highest saturation degree, tie-break by conflict degree
        u = max(uncolored, key=lambda v: (len(neighbor_colors[v]), len(adj[v])))
        c = 0
        while c in neighbor_colors[u]:
            c += 1
        colors[u] = c
        uncolored.remove(u)
        for nb in adj[u]:
            if colors[nb] == -1:
                neighbor_colors[nb].add(c)

    num_groups = max(colors) + 1
    groups_out: List[Dict[str, object]] = []
    n_q = len(non_id[0])
    for g_id in range(num_groups):
        members = [non_id[i] for i in range(m) if colors[i] == g_id]
        # Shared measurement basis string (first non-I char per qubit, else 'Z')
        basis = []
        for q in range(n_q):
            ch = "I"
            for s in members:
                if s[q] != "I":
                    ch = s[q]
                    break
            basis.append(ch if ch != "I" else "Z")
        groups_out.append(
            {
                "group_id": g_id,
                "measurement_basis": "".join(basis),
                "terms": members,
                "term_count": len(members),
            }
        )

    return {
        "original_terms": len(pauli_ham),
        "non_identity_terms": m,
        "qwc_groups_count": num_groups,
        "measurement_reduction_factor": round(m / max(1, num_groups), 2),
        "groups": groups_out,
    }


def build_h2_sto3g_4q_fermion_hamiltonian(bond_length_angstrom: float = 0.735) -> Tuple[int, List[FermionTerm]]:
    """H2 in the STO-3G basis on four spin orbitals (integrals from molecular_pes.py)."""
    from .molecular_pes import BOHR_PER_ANGSTROM, H2, diatomic_fermion_hamiltonian, sto3g_diatomic

    return 4, diatomic_fermion_hamiltonian(sto3g_diatomic(bond_length_angstrom * BOHR_PER_ANGSTROM, **H2))


def compare_jw_vs_bk_h2() -> Dict[str, object]:
    """Jordan-Wigner and Bravyi-Kitaev side by side on H2 (four qubits)."""
    n_q, fermion_terms = build_h2_sto3g_4q_fermion_hamiltonian()
    jw_ham = jordan_wigner_transform(fermion_terms, n_q)
    bk_ham = bravyi_kitaev_transform(fermion_terms, n_q)

    jw_eigs = np.sort(np.linalg.eigvalsh(pauli_hamiltonian_to_matrix(jw_ham)))
    bk_eigs = np.sort(np.linalg.eigvalsh(pauli_hamiltonian_to_matrix(bk_ham)))
    max_spec_diff = float(np.max(np.abs(jw_eigs - bk_eigs)))

    jw_qwc = group_qwc_paulis(jw_ham)
    bk_qwc = group_qwc_paulis(bk_ham)

    return {
        "molecule": "H2, STO-3G, 0.735 angstrom, 4 spin orbitals",
        "num_qubits": n_q,
        "ground_energy_ha": float(jw_eigs[0]),
        "max_spectrum_difference": max_spec_diff,
        "jordan_wigner": {
            **pauli_weight_stats(jw_ham),
            "qwc_groups_count": jw_qwc["qwc_groups_count"],
            "measurement_reduction_factor": jw_qwc["measurement_reduction_factor"],
            "hamiltonian": jw_ham,
        },
        "bravyi_kitaev": {
            **pauli_weight_stats(bk_ham),
            "qwc_groups_count": bk_qwc["qwc_groups_count"],
            "measurement_reduction_factor": bk_qwc["measurement_reduction_factor"],
            "hamiltonian": bk_ham,
        },
        "long_range_hopping_8_modes": compare_jw_vs_bk_scaling(8),
    }


def compare_jw_vs_bk_scaling(n_modes: int = 8) -> Dict[str, object]:
    """
    Pauli weights of both mappings for all-to-all hopping, sum_{i<j} (a_i^dag a_j + h.c.) / (4 |i - j|).
    """
    terms: List[FermionTerm] = []
    for i in range(n_modes):
        for j in range(i + 1, n_modes):
            c = 0.25 / (j - i)
            terms.append(FermionTerm(c, ((i, 1), (j, 0))))
            terms.append(FermionTerm(c, ((j, 1), (i, 0))))
    jw = jordan_wigner_transform(terms, n_modes)
    bk = bravyi_kitaev_transform(terms, n_modes)
    jw_s = pauli_weight_stats(jw)
    bk_s = pauli_weight_stats(bk)
    return {
        "n_modes": n_modes,
        "jw_avg_pauli_weight": jw_s["avg_pauli_weight"],
        "jw_max_pauli_weight": jw_s["max_pauli_weight"],
        "bk_avg_pauli_weight": bk_s["avg_pauli_weight"],
        "bk_max_pauli_weight": bk_s["max_pauli_weight"],
        "bk_weight_reduction_pct": round(
            (1.0 - bk_s["avg_pauli_weight"] / max(1e-9, jw_s["avg_pauli_weight"])) * 100.0, 1
        ),
    }
