"""The plate of Shor's algorithm in a terminal: what `quantumvista shor` prints.

The curve and the registers are the ones of the web page: y^2 = x^3 + 7 over F_43 (31 points, a prime number) and
two registers of 7 qubits. The simulator is given the public key Q and never the secret; the secret is read off the
printed picture and then checked against Q.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .shor_ecdlp import multiply_point, run_shor_ecdlp

__all__ = ["CURVE", "BITS", "bright_spots", "nearest_spot", "report"]

CURVE = {"p": 43, "a": 0, "b": 7, "g": (2, 12)}
BITS = 7
ROWS = 10  # the picture shows this many steps up and down; every column is shown


def _centred(v: int, r: int) -> int:
    v %= r
    return v - r if 2 * v > r else v


def bright_spots(prob: List[List[float]], r: int) -> Dict[Tuple[int, int], float]:
    """Add up the readings nearest to each whole step (x right, y up) and keep the steps where they pile up."""
    size = len(prob)
    steps: Dict[Tuple[int, int], float] = {}
    for j1, row in enumerate(prob):
        y = _centred(-round(j1 * r / size), r)
        for j2, p in enumerate(row):
            cell = (_centred(round(j2 * r / size), r), y)
            steps[cell] = steps.get(cell, 0.0) + p
    return {cell: p for cell, p in steps.items() if p > 0.5 / r}


def nearest_spot(spots: Dict[Tuple[int, int], float]) -> Tuple[int, int]:
    """The spot for the ruler: near the centre, to the right, and above it when there is a choice."""
    return min((s for s in spots if s[0] > 0 and s[1] != 0), key=lambda s: (s[0] ** 2 + s[1] ** 2) * (1 if s[1] > 0 else 1.5))


def _sum_line(x: int, y: int, d: int, r: int) -> str:
    turns = (x * d - y) // r
    line = f"{x} × {d} = {x * d}"
    if turns:
        line += f" = {'' if turns == 1 else f'{turns} × '}{r} {'+' if y > 0 else '−'} {abs(y)}"
    return line


def report(public_key: Tuple[int, int]) -> Tuple[str, Optional[int]]:
    """The text for one public key, and the secret key read off the plate (None if it does not lead to the public key)."""
    p, a, b, g = CURVE["p"], CURVE["a"], CURVE["b"], CURVE["g"]
    run = run_shor_ecdlp(p, a, b, g, secret_d=None, register_bits=BITS, runs=0, public_key=public_key)
    r = run["curve"]["order_r"]
    spots = bright_spots(run["probability_map"], r)
    x, y = nearest_spot(spots)
    d = y * pow(x, -1, r) % r
    landed = multiply_point(p, a, b, g, d)
    right = landed == tuple(public_key)
    ruler = {(k * x, k * y) for k in range(-r, r + 1) if k}
    half = r // 2
    lines = [f"The curve y² = x³ + 7 (mod {p}) has {r} points.",
             f"Start G = {g}, public key Q = {tuple(public_key)}.",
             f"From G and Q alone, {run['total_qubits']} simulated qubits give {4 ** BITS} readings.", "They pile up here:", ""]
    for v in range(ROWS, -ROWS - 1, -1):
        lines.append("  " + " ".join("+" if (u, v) == (0, 0) else "·" if (u, v) not in spots else "●" if (u, v) in ruler else "○"
                                     for u in range(-half, half + 1)))
    lines += ["",
              f"Measure  {x} right of the centre, {abs(y)} {'up' if y > 0 else 'down'}",
              f"Divide   {_sum_line(x, y, d, r)}",
              f"Check    {d} hops from G land on {'Q: the secret key is ' + str(d) if right else str(landed) + ', which is not Q'}", "",
              f"One reading gives the key with probability {run['success_probability_one_rounding']:.1%},",
              f"or {run['success_probability_up_to_nine_candidates']:.1%} if up to 9 nearby readings are checked against Q."]
    return "\n".join(lines), d if right else None
