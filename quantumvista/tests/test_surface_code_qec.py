"""Rotated surface code: layout, guaranteed corrections, and error rates below and above threshold."""

import itertools

import numpy as np
import pytest

from quantumvista.native import NativeError
from quantumvista.qec import (
    RotatedSurfaceCode,
    evaluate_surface_code_threshold,
    run_phenomenological_study,
    simulate_surface_code_shot,
)
from quantumvista.qec.surface_code import get_surface_code
from quantumvista.simulators.cpp_engine import run_phenomenological_qec_cpp, run_surface_code_monte_carlo_cpp


def logical_z(code) -> np.ndarray:
    row = np.zeros(code.num_data, dtype=np.uint8)
    row[list(code.logical_z_qubits)] = 1
    return row


@pytest.mark.parametrize("d,total", [(3, 17), (5, 49), (7, 97), (9, 161)])
def test_layout(d, total):
    layout = RotatedSurfaceCode(distance=d).lattice_layout_dict()
    assert layout["total_physical_qubits"] == total
    assert layout["num_data_qubits"] == d * d
    assert layout["num_z_stabilizers"] == layout["num_x_stabilizers"] == (d * d - 1) // 2


def test_distance_3_corrects_every_single_error():
    for q, pauli in itertools.product(range(9), "XYZ"):
        decoders = simulate_surface_code_shot(3, {q: pauli})["decoders"]
        assert decoders["mwpm"]["logical_preserved"] and decoders["union_find"]["logical_preserved"], (q, pauli)


def test_distance_5_corrects_every_pair_of_x_errors():
    for a, b in itertools.combinations(range(25), 2):
        decoders = simulate_surface_code_shot(5, {a: "X", b: "X"})["decoders"]
        assert decoders["mwpm"]["logical_preserved"] and decoders["union_find"]["logical_preserved"], (a, b)


def test_distance_7_corrects_three_errors_with_matching():
    rng = np.random.default_rng(2026)
    for _ in range(60):
        errors = {int(q): str(rng.choice(list("XYZ"))) for q in rng.choice(49, 3, replace=False)}
        decoders = simulate_surface_code_shot(7, errors)["decoders"]
        assert decoders["mwpm"]["logical_preserved"], errors
        assert decoders["union_find"]["in_codespace"], errors


def test_python_and_native_decoders_see_the_same_failures():
    """Every error pattern of weight 3 on distance 3 is decoded alike, apart from ties between equal weights."""
    code = get_surface_code(3)
    from quantumvista.simulators.cpp_engine import mwpm_decode_cpp
    for qubits in itertools.combinations(range(9), 3):
        shot = simulate_surface_code_shot(3, {q: "X" for q in qubits}, "mwpm")
        weight, _ = mwpm_decode_cpp(code.hz, logical_z(code), (code.hz[:, list(qubits)].sum(axis=1) % 2)[None, :])
        assert weight[0] == sum(c["weight"] for c in shot["decoders"]["mwpm"]["x_chains"])


def test_larger_codes_help_below_threshold_and_hurt_above():
    curves = evaluate_surface_code_threshold((3, 5, 7), (0.03, 0.16), trials_per_point=20_000)["curves"]
    for decoder in ("mwpm", "uf"):
        low, high = ([c["points"][k][f"{decoder}_logical_error_rate"] for c in curves] for k in (0, 1))
        assert low[0] > low[1] > low[2]
        assert high[0] < high[1] < high[2]


def test_distance_3_error_rate_matches_the_sum_over_all_patterns():
    """512 error patterns can be added up exactly: the Monte Carlo rate must agree with that sum."""
    code, p = get_surface_code(3), 0.08
    from quantumvista.simulators.cpp_engine import mwpm_decode_cpp
    patterns = (np.arange(512)[:, None] >> np.arange(9) & 1).astype(np.uint8)
    _, flip = mwpm_decode_cpp(code.hz, logical_z(code), patterns @ code.hz.T % 2)
    wrong = flip != (patterns @ logical_z(code) % 2).astype(bool)
    weight = patterns.sum(axis=1)
    exact = float(np.sum(p ** weight[wrong] * (1 - p) ** (9 - weight[wrong])))
    n = 200_000
    rate = run_surface_code_monte_carlo_cpp(code.hz, logical_z(code), p, num_trials=n)["mwpm_logical_error_rate"]
    assert abs(rate - exact) < 4.5 * (exact * (1 - exact) / n) ** 0.5


def test_repeated_measurement_suppresses_errors_with_distance():
    study = run_phenomenological_study((3, 5, 7), (0.01,), trials_per_point=20_000)
    rates = [c["points"][0]["logical_error_rate"] for c in study["curves"]]
    assert rates[0] > rates[1] > rates[2] > 0


def test_one_round_without_measurement_errors_is_the_code_capacity_model():
    code, n = get_surface_code(5), 40_000
    a = run_phenomenological_qec_cpp(code.hz, logical_z(code), 1, 0.08, 0.0, n)["logical_error_rate_total"]
    b = run_surface_code_monte_carlo_cpp(code.hz, logical_z(code), 0.08, n)["mwpm_logical_error_rate"]
    assert abs(a - b) < 4.5 * (2 * b * (1 - b) / n) ** 0.5


def test_measurement_errors_alone_never_flip_the_logical_qubit():
    code = get_surface_code(3)
    run = run_phenomenological_qec_cpp(code.hz, logical_z(code), 5, 0.0, 0.05, 5000)
    assert run["failures"] == 0 and run["avg_detection_events"] > 0


def test_bad_input_is_refused():
    code = get_surface_code(3)
    for bad in (-0.1, 1.5, float("nan")):
        with pytest.raises(NativeError):
            run_surface_code_monte_carlo_cpp(code.hz, logical_z(code), bad)
        with pytest.raises(NativeError):
            run_phenomenological_qec_cpp(code.hz, logical_z(code), 3, bad, 0.01)
    with pytest.raises(NativeError):
        run_surface_code_monte_carlo_cpp(code.hz, logical_z(code), 0.1, num_trials=0)
    with pytest.raises(NativeError):
        run_phenomenological_qec_cpp(code.hz, logical_z(code), 0)
    with pytest.raises(ValueError):
        simulate_surface_code_shot(3, {9: "X"})
    with pytest.raises(ValueError):
        simulate_surface_code_shot(3, {0: "Q"})
    with pytest.raises(ValueError):
        simulate_surface_code_shot(4)
