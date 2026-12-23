"""Bivariate bicycle codes and the BP+OSD decoder."""

import numpy as np
import pytest

from quantumvista.native import NativeError
from quantumvista.qec import get_bb_qldpc_code, run_qldpc_bposd_study
from quantumvista.simulators.cpp_engine import run_qldpc_bposd_cpp


@pytest.mark.parametrize("spec,n,k,rank", [("bb_72_12_6", 72, 12, 30), ("bb_144_12_12_gross", 144, 12, 66)])
def test_code_parameters(spec, n, k, rank):
    code = get_bb_qldpc_code(spec)
    s = code.summary()
    assert (s["n_data_qubits"], s["k_logical_qubits"], s["rank_hx"], s["rank_hz"]) == (n, k, rank, rank)
    assert not (code.hx.astype(int) @ code.hz.T % 2).any()
    assert not (code.hx.astype(int) @ code.logical_z.T % 2).any()
    assert set(code.hz.sum(axis=1)) == set(code.hx.sum(axis=1)) == {6}


def test_ordered_statistics_lower_the_error_rate():
    curve = run_qldpc_bposd_study("bb_72_12_6", (0.03, 0.06), trials_per_point=4000)["curve"]
    for point in curve:
        assert point["bposd_block_error_rate"] < point["bp_only_block_error_rate"]
    assert curve[0]["bposd_block_error_rate"] < curve[1]["bposd_block_error_rate"]


def test_no_errors_means_no_failures():
    code = get_bb_qldpc_code("bb_72_12_6")
    run = run_qldpc_bposd_cpp(code.hz, code.logical_z, p_error=0.0, num_trials=200)
    assert run["failures"] == 0


def test_bad_input_is_refused():
    code = get_bb_qldpc_code("bb_72_12_6")
    with pytest.raises(NativeError):
        run_qldpc_bposd_cpp(code.hz, code.logical_z, p_error=1.2)
    with pytest.raises(NativeError):
        run_qldpc_bposd_cpp(code.hz, code.logical_z, p_error=0.01, num_trials=0)
    with pytest.raises(NativeError):
        run_qldpc_bposd_cpp(np.ones((2, 400), np.uint8), np.ones((1, 400), np.uint8), p_error=0.01)
    with pytest.raises(ValueError):
        get_bb_qldpc_code("bb_1_1_1")
