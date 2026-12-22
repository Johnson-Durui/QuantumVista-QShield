"""ctypes binding to the QuantumVista native library.

There is no fallback. If the library is missing, every function that needs it
raises :class:`NativeCoreUnavailable` with instructions to build it; if the
library refuses an input it returns a negative code and the call raises
:class:`NativeError`. Nothing here ever substitutes a made-up result.

The library is looked up in this order:
  1. the file named by the environment variable QUANTUMVISTA_LIB;
  2. quantumvista/_native/<name> inside the installed package, where
     `python cpp_core/build_native.py` puts it.
"""

from __future__ import annotations

import ctypes
import os
import platform
import threading
from pathlib import Path
from typing import Dict, List, Optional

__all__ = [
    "NativeCoreUnavailable", "NativeError", "library_name", "library_path", "load", "available", "load_error",
    "check", "info", "EXPORTED_SYMBOLS",
]

PACKAGE_DIR = Path(__file__).resolve().parent

HOW_TO_BUILD = (
    "Build it from source with `python cpp_core/build_native.py` in the quantumvista folder "
    "(needs a C++20 compiler: MSVC 2022, GCC 11+ or Clang 14+), then install the package again "
    "(`pip install .`) or point QUANTUMVISTA_LIB at the built file."
)

# Return codes shared by all engines (cpp_core/qv_common.h, cpp_core/shor_ecdlp.cpp).
ERR_ARG, ERR_CURVE, ERR_POINT, ERR_QUBIT, ERR_GATE, ERR_NUMERIC = -1, -2, -3, -4, -5, -6

_ERRORS = {
    ERR_ARG: "invalid argument (null pointer, or a count, size or value out of range)",
    ERR_CURVE: "not a usable curve (p must be a prime from 5 to 1021 and the curve non-singular)",
    ERR_POINT: "point is not on the curve",
    ERR_QUBIT: "qubit index out of range, or the same qubit used twice in one gate",
    ERR_GATE: "gate not supported by this engine",
    ERR_NUMERIC: "numerical failure (non-finite value or no convergence)",
}


class NativeCoreUnavailable(RuntimeError):
    """The native library could not be loaded; the requested computation cannot run."""


class NativeError(RuntimeError):
    """The native library refused the input (negative return code)."""

    def __init__(self, code: int, where: str):
        self.code = code
        super().__init__(f"{where}: {_ERRORS.get(code, 'error')} (code {code})")


def library_name(system: Optional[str] = None) -> str:
    system = system or platform.system()
    if system == "Windows":
        return "quantumvista_core.dll"
    if system == "Darwin":
        return "libquantumvista_core.dylib"
    return "libquantumvista_core.so"


def library_path() -> Path:
    """QUANTUMVISTA_LIB if set, else the copy inside the package."""
    env = os.environ.get("QUANTUMVISTA_LIB", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return PACKAGE_DIR / "_native" / library_name()


D = ctypes.c_double
I = ctypes.c_int32
U32 = ctypes.c_uint32
U64 = ctypes.c_uint64
DP = ctypes.POINTER(ctypes.c_double)
IP = ctypes.POINTER(ctypes.c_int32)
U32P = ctypes.POINTER(ctypes.c_uint32)
U8P = ctypes.POINTER(ctypes.c_uint8)

# name -> (restype, argtypes). Every function listed here must exist in the library.
_SIGNATURES: Dict[str, tuple] = {
    "qv_core_version": (ctypes.c_char_p, []),
    "qv_core_caps": (I, []),
    # statevector_avx2.cpp
    "qv_sv_run_circuit": (I, [I, DP, DP, IP, IP, IP, IP, DP, DP, DP, I]),
    "qv_sv_pauli_expectation": (I, [I, DP, DP, U8P, DP]),
    "qv_sv_sample_shots": (I, [I, DP, DP, I, U32, U32P]),
    # stabilizer_bitpacked.cpp
    "qv_stab_run_shots": (I, [I, IP, IP, IP, I, I, U32, U8P, I, IP]),
    # mps_engine.cpp
    "qv_mps_run_circuit": (I, [I, I, IP, IP, IP, DP, I, DP, DP, IP, DP, DP]),
    # pqc_ntt_engine.cpp
    "qv_mlkem_ntt": (I, [IP]),
    "qv_mlkem_inv_ntt": (I, [IP]),
    "qv_mlkem_mul_ntts": (I, [IP, IP, IP]),
    "qv_mlkem_batch_poly_mul": (I, [I, IP, IP, IP]),
    "qv_mldsa_ntt": (I, [IP]),
    "qv_mldsa_inv_ntt": (I, [IP]),
    "qv_mldsa_batch_poly_mul": (I, [I, IP, IP, IP]),
    # surface_qec_engine.cpp
    "qv_surface_code_monte_carlo": (I, [I, I, U8P, U8P, D, I, U64, IP, IP, DP, DP]),
    # spacetime_qec_engine.cpp
    "qv_spacetime_qec_monte_carlo": (I, [I, I, U8P, U8P, I, D, D, I, U64, IP, DP, DP]),
    "qv_circuit_level_qec_monte_carlo": (I, [I, I, U8P, U8P, I, D, I, U64, IP, DP, DP]),
    # qldpc_bposd_engine.cpp
    "qv_qldpc_bposd_monte_carlo": (I, [I, I, I, U8P, U8P, D, I, I, I, U64, IP, IP, DP]),
    # density_matrix_engine.cpp
    "qv_dm_run_noisy_circuit": (I, [I, DP, DP, IP, IP, IP, IP, DP, DP, DP, I, D, D, D, D, D, D, DP, DP]),
    # vqa_gradient_engine.cpp
    "qv_vqa_energy_and_grad": (I, [I, I, I, DP, I, DP, U8P, DP, DP]),
    "qv_vqa_optimize_vqe_adam": (I, [I, I, I, I, DP, U8P, D, I, DP, DP, DP]),
    # mpo_noisy_engine.cpp
    "qv_mpo_run_noisy_circuit": (I, [I, I, IP, IP, IP, DP, I, D, D, D, D, D, D, DP, DP, DP, IP, DP, DP, DP]),
    # pauli_twirling_engine.cpp
    "qv_pauli_twirl_ptm_analyze": (I, [D, D, D, D, DP, DP, DP, DP]),
    "qv_randomized_compiling_depth_bench": (I, [IP, I, I, D, D, D, D, U64, DP, DP, DP, DP]),
    # dmrg_and_tebd_engine.cpp
    "qv_tebd_spin_chain_dynamics": (I, [I, I, I, D, D, D, D, I, DP, DP, DP, IP]),
    # fermion_fci_davidson.cpp
    "qv_lanczos_pauli_fci": (I, [I, I, DP, U8P, I, U64, DP, DP, DP, IP]),
    # magic_state_distill_engine.cpp
    "qv_magic_state_15to1_monte_carlo": (I, [DP, I, I, U64, DP, DP, DP]),
    "qv_color_code_qec_monte_carlo": (I, [DP, I, I, U64, DP, DP, IP]),
    # bosonic_gkp_cat_engine.cpp
    "qv_bosonic_gkp_cat_wigner_and_qec": (I, [I, D, I, D, DP, DP, DP, DP, DP, DP, DP, DP]),
    # rydberg_neutral_atom_engine.cpp
    "qv_rydberg_udmis_evolve": (I, [I, DP, DP, D, D, D, D, D, I, DP, DP, IP, DP]),
    "qv_rydberg_z2_phase_sweep": (I, [I, D, D, D, DP, I, DP, DP, DP]),
    # fermion_hubbard_trotter.cpp
    "qv_fermi_hubbard_12q_mott_quench": (I, [DP, I, I, D, DP, DP, DP, DP, DP, DP]),
    # floquet_time_crystal_engine.cpp
    "qv_floquet_discrete_time_crystal_12q": (I, [I, I, D, I, U64, DP, DP, DP, DP, DP, DP, DP, DP]),
    # quantum_boltzmann_qbm.cpp
    "qv_quantum_gibbs_tfd_and_qbm": (I, [D, I, D, DP, DP, DP, DP, DP, DP]),
    # bose_hubbard_boson_sampling.cpp
    "qv_photonic_boson_sampling_benchmark": (I, [I, U64, IP, DP, DP, DP, DP, DP, DP]),
    # topological_majorana_braiding.cpp
    "qv_majorana_topological_braiding_benchmark": (I, [D, D, DP, DP, DP, DP, DP, DP]),
    # tensor_network_peps_2d.cpp
    "qv_2d_ising_4x4_phase_transition_lanczos": (I, [I, DP, DP, DP, DP, DP, DP, DP, DP]),
    # quantum_chemistry_uccsd_engine.cpp
    "qv_lih_8q_uccsd_fci_pes_benchmark": (I, [I, DP, DP, DP, DP, DP, DP]),
    # qec_neural_mwpm_fusion.cpp
    "qv_soft_iq_llr_qec_decoder_benchmark": (I, [D, I, U64, DP, DP, DP, DP, DP, DP]),
    # quantum_annealing_spin_glass.cpp
    "qv_quantum_annealing_cd_12q_benchmark": (I, [DP, DP, DP, DP, DP, DP]),
    # shor_ecdlp_grover_engine.cpp
    "qv_ec_affine_scalar_mul": (I, [I, I, I, I, I, I, IP, IP, IP]),
    "qv_shor_ecdlp_statevector": (I, [I, I, I, I, I, I, I, I, D, DP, I, IP, IP, DP, IP, IP, I, IP, IP, DP]),
    "qv_grover_pow_preimage": (I, [I, I, U32, I, DP, DP, I, IP, U32P, DP, IP, DP]),
    "qv_ftqc_bitcoin_resource_estimate": (I, [D, D, D, DP, DP, DP]),
    # shor_ecdlp.cpp
    "qv_ec_points": (I, [I, I, I, IP, I]),
    "qv_ec_mul": (I, [I, I, I, I, I, I, IP, IP]),
    "qv_ec_order": (I, [I, I, I, I, I]),
    "qv_shor_distribution": (I, [I, I, I, I, I, I, I, I, I, U32, DP, IP]),
    "qv_shor_recover": (I, [I, I, I, I, I, I, I, I, I, I, I, I, IP]),
    "qv_shor_success": (I, [I, I, I, I, I, I, I, I, I, DP, DP, DP]),
}

EXPORTED_SYMBOLS: List[str] = sorted(_SIGNATURES)

_lock = threading.Lock()
_lib: Optional[ctypes.CDLL] = None


def _bind(lib: ctypes.CDLL) -> None:
    missing = [name for name in _SIGNATURES if not hasattr(lib, name)]
    if missing:
        raise AttributeError(f"the library lacks {', '.join(missing[:5])}{' ...' if len(missing) > 5 else ''}; "
                             "it was built from older sources")
    for name, (restype, argtypes) in _SIGNATURES.items():
        fn = getattr(lib, name)
        fn.restype = restype
        fn.argtypes = argtypes


def load() -> ctypes.CDLL:
    """Return the loaded library or raise NativeCoreUnavailable."""
    global _lib
    if _lib is not None:
        return _lib
    with _lock:
        if _lib is not None:
            return _lib
        path = library_path()
        if not path.is_file():
            raise NativeCoreUnavailable(f"The QuantumVista native library is missing ({path.name} not found "
                                        f"in {path.parent}). {HOW_TO_BUILD}")
        try:
            lib = ctypes.CDLL(str(path))
            _bind(lib)
        except (OSError, AttributeError) as exc:
            raise NativeCoreUnavailable(f"The QuantumVista native library {path.name} could not be loaded "
                                        f"({exc}). {HOW_TO_BUILD}") from exc
        _lib = lib
        return lib


def available() -> bool:
    try:
        load()
        return True
    except NativeCoreUnavailable:
        return False


def load_error() -> Optional[str]:
    try:
        load()
    except NativeCoreUnavailable as exc:
        return str(exc)
    return None


def _reset_for_tests() -> None:
    """Forget the loaded library (tests use this to simulate a missing file)."""
    global _lib
    with _lock:
        _lib = None


def check(rc: int, where: str) -> int:
    """Return rc when it is not negative, else raise NativeError (ValueError-like codes included)."""
    if rc >= 0:
        return rc
    raise NativeError(int(rc), where)


def info() -> dict:
    """Version and build options of the loaded library (no file system path)."""
    lib = load()
    caps = int(lib.qv_core_caps())
    return {
        "native_cpp_loaded": True,
        "engine_version": lib.qv_core_version().decode("utf-8"),
        "library_file": library_path().name,
        "avx2": bool(caps & 1),
        "openmp": bool(caps & 2),
        "exported_functions": len(_SIGNATURES),
    }
