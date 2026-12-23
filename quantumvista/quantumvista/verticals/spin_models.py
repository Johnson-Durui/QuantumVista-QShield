"""Spin-lattice Hamiltonians as Pauli sums, solved by the native Lanczos engine.

Pauli strings list qubit 0 first. Nothing is tabulated: every number comes
from diagonalising the Hamiltonian written here.
"""

from __future__ import annotations

from typing import Any, Dict

from ..simulators.cpp_engine import run_lanczos_pauli_cpp

__all__ = ["heisenberg_chain", "ising_2d", "lowest_levels"]


def _add(ham: Dict[str, float], n: int, ops: Dict[int, str], c: float) -> None:
    s = "".join(ops.get(q, "I") for q in range(n))
    ham[s] = ham.get(s, 0.0) + c


def heisenberg_chain(n: int, jxy: float = 0.5, jz: float = 0.75, j2z: float = 0.25, hx: float = 0.45) -> Dict[str, float]:
    """Periodic chain: jxy (XX + YY) + jz ZZ on neighbours, j2z ZZ on second neighbours, -hx X on every site."""
    if n < 5:
        raise ValueError("the chain needs at least 5 sites (first and second neighbours must differ)")
    ham: Dict[str, float] = {}
    for i in range(n):
        for p, c in (("X", jxy), ("Y", jxy), ("Z", jz)):
            _add(ham, n, {i: p, (i + 1) % n: p}, c)
        _add(ham, n, {i: "Z", (i + 2) % n: "Z"}, j2z)
        _add(ham, n, {i: "X"}, -hx)
    return ham


def ising_2d(lx: int = 4, ly: int = 4, j: float = 1.0, g: float = 3.0) -> Dict[str, float]:
    """Transverse-field Ising model on an lx by ly torus: -j sum ZZ (each neighbour pair once per bond) - g sum X."""
    n = lx * ly
    if lx < 2 or ly < 2 or n > 16:
        raise ValueError("the lattice needs lx, ly >= 2 and at most 16 sites")
    ham: Dict[str, float] = {}
    for y in range(ly):
        for x in range(lx):
            q = x + lx * y
            _add(ham, n, {q: "Z", (x + 1) % lx + lx * y: "Z"}, -j)
            _add(ham, n, {q: "Z", x + lx * ((y + 1) % ly): "Z"}, -j)
            _add(ham, n, {q: "X"}, -g)
    return ham


def lowest_levels(model: str = "heisenberg_chain", **params: Any) -> Dict[str, Any]:
    """Lowest energies of one of the models above, with residual norms and convergence flags."""
    if model == "heisenberg_chain":
        n = int(params.pop("n", 14))
        ham = heisenberg_chain(n, **params)
    elif model == "ising_2d":
        lx, ly = int(params.pop("lx", 4)), int(params.pop("ly", 4))
        n = lx * ly
        ham = ising_2d(lx, ly, **params)
    else:
        raise ValueError(f"unknown model {model!r}; choose heisenberg_chain or ising_2d")
    out = run_lanczos_pauli_cpp(n, ham)
    out["model"] = model
    out["energy_per_site"] = out["ground_energy"] / n
    return out
