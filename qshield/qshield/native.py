"""ctypes binding to the QShield native library.

There is no fallback. If the library is missing, every call raises
:class:`NativeCoreUnavailable` with instructions; if the library refuses an
input, the call raises. Nothing here ever returns made-up bytes.
"""

from __future__ import annotations

import ctypes
import json
import os
import platform
import threading
from pathlib import Path
from typing import Optional

__all__ = [
    "NativeCoreUnavailable", "CryptoError", "AuthenticationFailed", "InvalidKey", "RandomnessUnavailable",
    "library_name", "library_path", "load", "info", "available",
]

PACKAGE_DIR = Path(__file__).resolve().parent

QS_OK = 0
_ERRORS = {
    -1: "invalid argument",
    -2: "output buffer too small",
    -3: "authentication failed",
    -4: "internal error",
    -5: "cryptographic failure",
    -6: "the operating system did not provide randomness",
    -7: "invalid key",
    -8: "not supported in this build",
}


class NativeCoreUnavailable(RuntimeError):
    """The native library could not be loaded. No cryptography is possible."""


class CryptoError(RuntimeError):
    def __init__(self, code: int, where: str):
        self.code = code
        super().__init__(f"{where}: {_ERRORS.get(code, 'error')} (code {code})")


class AuthenticationFailed(CryptoError):
    """AES-GCM or envelope tag mismatch: the data was changed or the key is wrong."""


class InvalidKey(CryptoError):
    """A key failed the checks of FIPS 203 / FIPS 204 or is not a valid curve point."""


class RandomnessUnavailable(CryptoError):
    pass


def library_name(system: Optional[str] = None) -> str:
    system = system or platform.system()
    if system == "Windows":
        return "qshield_pqc_core.dll"
    if system == "Darwin":
        return "libqshield_pqc_core.dylib"
    return "libqshield_pqc_core.so"


def library_path() -> Path:
    """QSHIELD_LIB if set, else the copy inside the package."""
    env = os.environ.get("QSHIELD_LIB", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return PACKAGE_DIR / "_native" / library_name()


_HOW_TO_BUILD = (
    "Build it from source with `python cpp_core/build_native.py` in the qshield folder "
    "(needs a C++20 compiler), or install a release wheel, which contains it."
)

_lock = threading.Lock()
_lib: Optional[ctypes.CDLL] = None
_load_error: Optional[str] = None

P = ctypes.c_char_p
Z = ctypes.c_size_t
I = ctypes.c_int32
IP = ctypes.POINTER(ctypes.c_int32)

_SIGNATURES: dict[str, list] = {
    "qs_core_info": [ctypes.c_char_p, I],
    "qs_random_bytes": [P, Z],
    "qs_sha3_256": [P, Z, P], "qs_sha3_512": [P, Z, P],
    "qs_shake128": [P, Z, P, Z], "qs_shake256": [P, Z, P, Z],
    "qs_hash": [I, P, Z, P, Z], "qs_hash_bits": [I, P, ctypes.c_uint64, P, ctypes.c_uint64],
    "qs_hmac_sha3_256": [P, Z, P, Z, P], "qs_hmac_sha256": [P, Z, P, Z, P],
    "qs_hkdf_sha3_256": [P, Z, P, Z, P, Z, P, Z],
    "qs_aes256_gcm_encrypt": [P, P, Z, P, Z, P, Z, P, P],
    "qs_aes256_gcm_decrypt": [P, P, Z, P, Z, P, Z, P, P],
    "qs_x25519_keygen": [P, P, P], "qs_x25519_shared_secret": [P, P, P],
    "qs_mlkem_sizes": [I, IP, IP, IP, IP],
    "qs_mlkem_keygen": [I, P, P, I, P, I],
    "qs_mlkem_encaps": [I, P, I, P, P, I, P],
    "qs_mlkem_decaps": [I, P, I, P, I, P],
    "qs_mlkem_check_ek": [I, P, I], "qs_mlkem_check_dk": [I, P, I],
    "qs_mldsa_sizes": [I, IP, IP, IP],
    "qs_mldsa_keygen": [I, P, P, I, P, I],
    "qs_mldsa_sign_ex": [I, P, I, I, I, P, Z, P, Z, P, P, I, IP],
    "qs_mldsa_verify_ex": [I, P, I, I, I, P, Z, P, Z, P, I],
    "qs_slhdsa_sizes": [I, IP, IP, IP],
    "qs_slhdsa_keygen": [I, P, I, P, I, P, I],
    "qs_slhdsa_sign_ex": [I, P, I, I, I, P, Z, P, Z, P, I, P, I, IP],
    "qs_slhdsa_verify_ex": [I, P, I, I, I, P, Z, P, Z, P, I],
    "qs_hybrid_sizes": [IP, IP, IP, IP, IP, IP],
    "qs_hybrid_keygen": [P, P, I, P, I],
    "qs_hybrid_encrypt": [P, I, P, Z, P, Z, P, P, P, P, P, P],
    "qs_hybrid_decrypt": [P, I, P, P, P, P, P, Z, P, Z, P],
    "qs_sha256": [P, Z, P], "qs_sha256d": [P, Z, P], "qs_ripemd160": [P, Z, P], "qs_hash160": [P, Z, P],
    "qs_bip340_tagged_hash": [ctypes.c_char_p, P, Z, P],
    "qs_secp256k1_pubkey": [P, P, P, P],
    "qs_secp256k1_taproot_tweak": [P, P, P, IP],
    "qs_ecdsa_secp256k1_sign": [P, P, P],
    "qs_ecdsa_secp256k1_verify": [P, I, P, P],
    "qs_ecdsa_secp256k1_verify_der": [P, I, P, P, I],
    "qs_ecdsa_sig_to_der": [P, P, I, IP],
    "qs_bip340_schnorr_sign": [P, P, P, P], "qs_bip340_schnorr_verify": [P, P, P],
    "qs_bip340_sign_msg": [P, P, Z, P, P], "qs_bip340_verify_msg": [P, P, Z, P],
    "qs_tapleaf_hash": [I, P, Z, P], "qs_tapbranch_hash": [P, P, P],
    "qs_p2mr_root_from_control": [P, Z, P, Z, P],
    "qs_p2mr_verify_control_block": [P, P, Z, P, Z],
    "qs_dualsig_pqc_sizes": [I, IP, IP, IP],
    "qs_dualsig_commitment": [I, P, P, I, P],
    "qs_dualsig_sign": [I, P, P, I, P, I, P, P, P, P, P, P, P, I, IP],
    "qs_dualsig_verify": [I, P, P, I, P, P, P, P, I, IP, IP, IP],
}


def _bind(lib: ctypes.CDLL) -> None:
    for name, argtypes in _SIGNATURES.items():
        fn = getattr(lib, name)  # AttributeError -> library too old or wrong file
        fn.argtypes = argtypes
        fn.restype = ctypes.c_int32


def load() -> ctypes.CDLL:
    """Return the loaded library or raise NativeCoreUnavailable."""
    global _lib, _load_error
    if _lib is not None:
        return _lib
    with _lock:
        if _lib is not None:
            return _lib
        path = library_path()
        if not path.is_file():
            _load_error = f"The QShield native library is missing: {path}. {_HOW_TO_BUILD}"
            raise NativeCoreUnavailable(_load_error)
        try:
            lib = ctypes.CDLL(str(path))
            _bind(lib)
        except (OSError, AttributeError) as exc:
            _load_error = f"The QShield native library at {path} could not be loaded ({exc}). {_HOW_TO_BUILD}"
            raise NativeCoreUnavailable(_load_error) from exc
        _lib = lib
        _load_error = None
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
    if rc >= 0:
        return rc
    if rc == -3:
        raise AuthenticationFailed(rc, where)
    if rc == -7:
        raise InvalidKey(rc, where)
    if rc == -6:
        raise RandomnessUnavailable(rc, where)
    if rc == -1:
        raise ValueError(f"{where}: invalid argument")
    raise CryptoError(rc, where)


def info() -> dict:
    lib = load()
    buf = ctypes.create_string_buffer(2048)
    n = check(lib.qs_core_info(buf, len(buf)), "qs_core_info")
    data = json.loads(buf.raw[:n].decode("utf-8"))
    data["path"] = str(library_path())
    return data
