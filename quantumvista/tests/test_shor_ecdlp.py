"""Shor's algorithm for elliptic-curve logarithms against NumPy, with the oracle written down from the secret."""

import math

import numpy as np
import pytest

from quantumvista.native import NativeError
from quantumvista.verticals.shor_ecdlp import CURVE_PRESETS, curve_points, multiply_point, point_order, run_shor_ecdlp


def add(p, a, P, Q):
    """Chord and tangent, independent of the C++ code; None is the point at infinity."""
    if P is None or Q is None:
        return P or Q
    (x1, y1), (x2, y2) = P, Q
    if x1 == x2 and (y1 + y2) % p == 0:
        return None
    s = (3 * x1 * x1 + a) * pow(2 * y1, -1, p) if P == Q else (y2 - y1) * pow(x2 - x1, -1, p)
    x = (s * s - x1 - x2) % p
    return x, (s * (x1 - x) - y1) % p


def exact_distribution(r: int, d: int, m: int) -> np.ndarray:
    """|x1, x2, x2 - d x1 mod r>, inverse Fourier transform on both registers, point register summed over."""
    size = 1 << m
    x1, x2 = np.meshgrid(np.arange(size), np.arange(size), indexing="ij")
    k = (x2 - d * x1) % r
    return sum(np.abs(np.fft.fft2(k == v)) ** 2 for v in range(r)) / size ** 4


def rates(prob: np.ndarray, r: int, d: int):
    size = prob.shape[0]
    single = nine = 0.0
    for j1 in range(size):
        for j2 in range(size):
            # rounding first, then floor and ceiling of j r / 2^m
            k1s = [(2 * j1 * r + size) // (2 * size), j1 * r // size, -(-j1 * r // size)]
            k2s = [(2 * j2 * r + size) // (2 * size), j2 * r // size, -(-j2 * r // size)]
            hits = [(k1 + d * k2) % r == 0 and math.gcd(k2 % r, r) == 1 for k1 in k1s for k2 in k2s]
            single += prob[j1, j2] * hits[0]
            nine += prob[j1, j2] * any(hits)
    return single, nine


@pytest.mark.parametrize("p,m", [(13, 5), (43, 6), (43, 7), (79, 7), (97, 7)])  # (43, 7) is the plate of the web page
def test_distribution_and_both_success_rates(p, m):
    g = max(curve_points(p, 0, 7), key=lambda pt: point_order(p, 0, 7, pt))
    r = point_order(p, 0, 7, g)
    for d in {1, r // 3 + 1, r - 1}:
        run = run_shor_ecdlp(p, 0, 7, g, d, m, runs=0)
        want = exact_distribution(r, d, m)
        assert np.max(np.abs(np.array(run["probability_map"]) - want)) < 1e-12
        single, nine = rates(want, r, d)
        assert run["success_probability_one_rounding"] == pytest.approx(single, abs=1e-12)
        assert run["success_probability_up_to_nine_candidates"] == pytest.approx(nine, abs=1e-12)
        assert run["success_probability_one_rounding"] <= run["success_probability_up_to_nine_candidates"] + 1e-15


@pytest.mark.parametrize("p,a,b", [(11, 0, 7), (43, 0, 7), (97, 2, 3)])
def test_curve_arithmetic(p, a, b):
    points = curve_points(p, a, b)
    assert sorted(points) == [(x, y) for x in range(p) for y in range(p) if (y * y - x ** 3 - a * x - b) % p == 0]
    g = points[len(points) // 2]
    q, k = None, 0
    while True:
        q, k = add(p, a, q, g), k + 1
        assert multiply_point(p, a, b, g, k) == q
        if q is None:
            break
    assert point_order(p, a, b, g) == k
    assert (len(points) + 1) % k == 0


@pytest.mark.parametrize("name", CURVE_PRESETS)
def test_presets_and_sampled_runs(name):
    c = CURVE_PRESETS[name]
    d = 3
    run = run_shor_ecdlp(c["p"], c["a"], c["b"], c["g"], d, c["m"], runs=300)
    assert run["probability_sum"] == pytest.approx(1.0, abs=1e-12)
    assert run["success_probability_one_rounding"] > 0.1
    for item in run["sampled_runs"] + run["top_readings"]:
        assert item["d_one_rounding"] in (None, d) and item["d_up_to_nine_candidates"] in (None, d)
    share = np.mean([item["d_up_to_nine_candidates"] == d for item in run["sampled_runs"]])
    assert share == pytest.approx(run["success_probability_up_to_nine_candidates"], abs=0.15)


def test_exact_case_without_rounding():
    """If the order divides 2^m every reading is exact: success means only that k2 is odd, 1/2 for r = 8."""
    run = run_shor_ecdlp(7, 4, 0, (3, 2), 5, 3, runs=0)
    assert run["success_probability_one_rounding"] == pytest.approx(0.5, abs=1e-12)


def test_bad_input_is_refused():
    good = dict(p=13, a=0, b=7, g=(11, 5), secret_d=5, register_bits=4)
    for bad in ({"p": 15}, {"p": 3}, {"p": 1031}, {"b": 0}, {"g": (1, 1)}, {"g": (40, 5)}):
        with pytest.raises(NativeError):
            run_shor_ecdlp(**{**good, **bad})
    for bad in ({"secret_d": 0}, {"secret_d": 7}, {"register_bits": 0}, {"register_bits": 10}, {"runs": -1}):
        with pytest.raises(ValueError):
            run_shor_ecdlp(**{**good, **bad})
