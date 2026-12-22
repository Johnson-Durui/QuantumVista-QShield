"""
QuantumVista Enterprise — NIST FIPS 204 ML-DSA (Module-Lattice-Based Digital Signature Algorithm)
=================================================================================================

Exact mathematical implementation of NIST FIPS 204 (formerly CRYSTALS-Dilithium) over the
cyclotomic ring R_q = Z_8380417[X] / (X^256 + 1) using Fiat-Shamir with Aborts, supporting
ML-DSA-44 (NIST Security Level 2) and ML-DSA-65 (NIST Security Level 3).

Implemented components:
1. Complete 256-point Radix-2 NTT / INTT over Z_8380417 (q = 2^23 - 2^13 + 1, zeta = 1753)
2. Exact FIPS 204 Power2Round, Decompose (HighBits / LowBits), MakeHint / UseHint
3. Deterministic SHAKE-256 SampleInBall challenge generation (exact Hamming weight tau)
4. Fiat-Shamir-with-Aborts rejection sampling loop ensuring zero secret-key leakage
5. Post-Quantum signed Quantum Cloud Job Receipts & QKD Session Certificates
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

Q_DSA = 8380417  # 2^23 - 2^13 + 1
N_DSA = 256
D_DROP = 13
ZETA_DSA = 1753  # Primitive 512th root of unity mod 8380417: 1753^256 == -1 (mod Q_DSA)
INV_256_MOD_Q = pow(256, -1, Q_DSA)


def _bitrev8(x: int) -> int:
    r = 0
    for _ in range(8):
        r = (r << 1) | (x & 1)
        x >>= 1
    return r


ZETAS_DSA: Tuple[int, ...] = tuple(pow(ZETA_DSA, _bitrev8(k), Q_DSA) for k in range(256))
INV_ZETAS_DSA: Tuple[int, ...] = tuple(pow(z, -1, Q_DSA) for z in ZETAS_DSA)


@dataclass(frozen=True)
class MLDSAParams:
    name: str
    nist_level: int
    k: int
    l: int
    eta: int
    tau: int
    gamma1: int
    gamma2: int
    omega: int
    c_tilde_bytes: int

    @property
    def beta(self) -> int:
        return self.tau * self.eta


ML_DSA_PARAMS: Dict[str, MLDSAParams] = {
    "ML-DSA-44": MLDSAParams(
        name="ML-DSA-44",
        nist_level=2,
        k=4,
        l=4,
        eta=2,
        tau=39,
        gamma1=1 << 17,
        gamma2=(Q_DSA - 1) // 88,  # 95232
        omega=80,
        c_tilde_bytes=32,
    ),
    "ML-DSA-65": MLDSAParams(
        name="ML-DSA-65",
        nist_level=3,
        k=6,
        l=5,
        eta=4,
        tau=49,
        gamma1=1 << 19,
        gamma2=(Q_DSA - 1) // 32,  # 261888
        omega=55,
        c_tilde_bytes=48,
    ),
}


def get_mldsa_params(variant: str = "ML-DSA-44") -> MLDSAParams:
    key = variant.strip().upper()
    if key in ("44", "DILITHIUM2", "DILITHIUM-2"):
        key = "ML-DSA-44"
    elif key in ("65", "DILITHIUM3", "DILITHIUM-3"):
        key = "ML-DSA-65"
    if key not in ML_DSA_PARAMS:
        raise ValueError(f"Unsupported ML-DSA variant '{variant}'. Choose from {list(ML_DSA_PARAMS)}.")
    return ML_DSA_PARAMS[key]


# ==============================================================================
# Exact 256-Point NTT / INTT over Z_8380417[X] / (X^256 + 1)
# ==============================================================================


def ntt_dsa(f: Sequence[int]) -> List[int]:
    """FIPS 204 Algorithm 41: Forward Radix-2 NTT over Z_8380417."""
    w = [x % Q_DSA for x in f]
    m = 0
    length = 128
    while length >= 1:
        for start in range(0, N_DSA, 2 * length):
            m += 1
            z = ZETAS_DSA[m]
            for j in range(start, start + length):
                t = (z * w[j + length]) % Q_DSA
                wj = w[j]
                w[j + length] = (wj - t) % Q_DSA
                w[j] = (wj + t) % Q_DSA
        length >>= 1
    return w


def inv_ntt_dsa(w_hat: Sequence[int]) -> List[int]:
    """Exact Inverse Radix-2 Gentleman-Sande NTT over Z_8380417."""
    w = [x % Q_DSA for x in w_hat]
    length = 1
    while length < N_DSA:
        base = 128 // length
        blk = 0
        for start in range(0, N_DSA, 2 * length):
            z_inv = INV_ZETAS_DSA[base + blk]
            blk += 1
            for j in range(start, start + length):
                t = w[j]
                wjl = w[j + length]
                w[j] = (t + wjl) % Q_DSA
                w[j + length] = (z_inv * (t - wjl)) % Q_DSA
        length <<= 1
    return [(x * INV_256_MOD_Q) % Q_DSA for x in w]


def poly_mul_ntt_dsa(a_hat: Sequence[int], b_hat: Sequence[int]) -> List[int]:
    return [(x * y) % Q_DSA for x, y in zip(a_hat, b_hat)]


def poly_add_dsa(a: Sequence[int], b: Sequence[int]) -> List[int]:
    return [(x + y) % Q_DSA for x, y in zip(a, b)]


def poly_sub_dsa(a: Sequence[int], b: Sequence[int]) -> List[int]:
    return [(x - y) % Q_DSA for x, y in zip(a, b)]


def poly_neg_dsa(a: Sequence[int]) -> List[int]:
    return [(-x) % Q_DSA for x in a]


def _center_mod_q(x: int) -> int:
    r = x % Q_DSA
    return r - Q_DSA if r > (Q_DSA >> 1) else r


def _inf_norm_poly(poly: Sequence[int]) -> int:
    return max(abs(_center_mod_q(x)) for x in poly)


def _inf_norm_vec(vec: Sequence[Sequence[int]]) -> int:
    return max(_inf_norm_poly(p) for p in vec)


# ==============================================================================
# FIPS 204 Rounding, Decomposition & Hints
# ==============================================================================


def power2round_coeff(r: int) -> Tuple[int, int]:
    """FIPS 204 Algorithm 35: Power2Round(r) -> (r1, r0) with r == r1*2^13 + r0 (mod q)."""
    r_plus = r % Q_DSA
    half = 1 << (D_DROP - 1)
    mod_d = 1 << D_DROP
    r0 = r_plus & (mod_d - 1)
    if r0 > half:
        r0 -= mod_d
    r1 = (r_plus - r0) >> D_DROP
    return r1, r0


def decompose_coeff(r: int, gamma2: int) -> Tuple[int, int]:
    """FIPS 204 Algorithm 36: Decompose(r) -> (r1, r0)."""
    r_plus = r % Q_DSA
    alpha = 2 * gamma2
    r0 = r_plus % alpha
    if r0 > gamma2:
        r0 -= alpha
    if r_plus - r0 == Q_DSA - 1:
        return 0, r0 - 1
    return (r_plus - r0) // alpha, r0


def high_bits_poly(poly: Sequence[int], gamma2: int) -> List[int]:
    return [decompose_coeff(x, gamma2)[0] for x in poly]


def low_bits_poly(poly: Sequence[int], gamma2: int) -> List[int]:
    return [decompose_coeff(x, gamma2)[1] for x in poly]


def make_hint_poly(z_poly: Sequence[int], r_poly: Sequence[int], gamma2: int) -> List[int]:
    """FIPS 204 Algorithm 39: MakeHint(z, r)."""
    hints: List[int] = []
    for z, r in zip(z_poly, r_poly):
        r1 = decompose_coeff(r, gamma2)[0]
        v1 = decompose_coeff((r + z) % Q_DSA, gamma2)[0]
        hints.append(1 if r1 != v1 else 0)
    return hints


def use_hint_poly(h_poly: Sequence[int], r_poly: Sequence[int], gamma2: int) -> List[int]:
    """FIPS 204 Algorithm 40: UseHint(h, r)."""
    m = (Q_DSA - 1) // (2 * gamma2)
    out: List[int] = []
    for h, r in zip(h_poly, r_poly):
        r1, r0 = decompose_coeff(r, gamma2)
        if h == 1:
            if r0 > 0:
                out.append((r1 + 1) % m)
            else:
                out.append((r1 - 1) % m)
        else:
            out.append(r1)
    return out


# ==============================================================================
# FIPS 204 Sampling & Matrix Expansion (SHAKE-128 / SHAKE-256)
# ==============================================================================


def _rej_ntt_poly(rho: bytes, s_idx: int, r_idx: int) -> List[int]:
    """FIPS 204 Algorithm 30: RejNTTPoly via SHAKE-128."""
    stream = hashlib.shake_128(rho + bytes([s_idx, r_idx])).digest(960)
    a_hat: List[int] = []
    pos = 0
    while len(a_hat) < N_DSA:
        if pos + 3 > len(stream):
            stream = hashlib.shake_128(rho + bytes([s_idx, r_idx])).digest(len(stream) + 504)
        b0, b1, b2 = stream[pos], stream[pos + 1], stream[pos + 2]
        pos += 3
        val = b0 | (b1 << 8) | ((b2 & 0x7F) << 16)
        if val < Q_DSA:
            a_hat.append(val)
    return a_hat


def _rej_bounded_poly(rho_prime: bytes, nonce: int, eta: int) -> List[int]:
    """FIPS 204 Algorithm 31: RejBoundedPoly via SHAKE-256 in [-eta, eta]."""
    stream = hashlib.shake_256(rho_prime + nonce.to_bytes(2, "little")).digest(408)
    poly: List[int] = []
    pos = 0
    while len(poly) < N_DSA:
        if pos >= len(stream):
            stream = hashlib.shake_256(rho_prime + nonce.to_bytes(2, "little")).digest(len(stream) + 272)
        byte = stream[pos]
        pos += 1
        z0 = byte & 0x0F
        z1 = byte >> 4
        if eta == 2:
            if z0 < 15:
                poly.append((2 - (z0 % 5)) % Q_DSA)
            if z1 < 15 and len(poly) < N_DSA:
                poly.append((2 - (z1 % 5)) % Q_DSA)
        else:  # eta == 4
            if z0 < 9:
                poly.append((4 - z0) % Q_DSA)
            if z1 < 9 and len(poly) < N_DSA:
                poly.append((4 - z1) % Q_DSA)
    return poly


def _expand_mask_poly(rho_pp: bytes, kappa_plus_r: int, gamma1: int) -> List[int]:
    """FIPS 204 Algorithm 34: ExpandMask sampling polynomial in [-(gamma1-1), gamma1]."""
    bits_per_coeff = 18 if gamma1 == (1 << 17) else 20
    n_bytes = 32 * bits_per_coeff
    raw = hashlib.shake_256(rho_pp + kappa_plus_r.to_bytes(2, "little")).digest(n_bytes)
    acc = int.from_bytes(raw, "little")
    mask = (1 << bits_per_coeff) - 1
    out = [0] * N_DSA
    for i in range(N_DSA):
        v = acc & mask
        acc >>= bits_per_coeff
        out[i] = (gamma1 - v) % Q_DSA
    return out


def sample_in_ball(c_tilde: bytes, tau: int) -> List[int]:
    """FIPS 204 Algorithm 29: SampleInBall generating polynomial in {-1,0,1}^256 of weight tau."""
    stream = hashlib.shake_256(c_tilde).digest(272)
    sign_bits = int.from_bytes(stream[:8], "little")
    c = [0] * N_DSA
    pos = 8
    for i in range(N_DSA - tau, N_DSA):
        while True:
            if pos >= len(stream):
                stream = hashlib.shake_256(c_tilde).digest(len(stream) + 136)
            j = stream[pos]
            pos += 1
            if j <= i:
                break
        c[i] = c[j]
        c[j] = (Q_DSA - 1) if (sign_bits & 1) else 1
        sign_bits >>= 1
    return c


def _expand_matrix_a(rho: bytes, k: int, l: int) -> List[List[List[int]]]:
    return [[_rej_ntt_poly(rho, j, i) for j in range(l)] for i in range(k)]


def _mat_vec_mul_ntt(a_hat: List[List[List[int]]], v_hat: List[List[int]]) -> List[List[int]]:
    out: List[List[int]] = []
    for row in a_hat:
        acc = [0] * N_DSA
        for a_ij, v_j in zip(row, v_hat):
            for idx in range(N_DSA):
                acc[idx] = (acc[idx] + a_ij[idx] * v_j[idx]) % Q_DSA
        out.append(acc)
    return out


def _encode_w1_vec(w1_vec: Sequence[Sequence[int]], gamma2: int) -> bytes:
    """Compact bit-packing of w1 vector per FIPS 204."""
    bits = 6 if gamma2 == (Q_DSA - 1) // 88 else 4
    chunks: List[bytes] = []
    for poly in w1_vec:
        acc = 0
        shift = 0
        for coeff in poly:
            acc |= (coeff & ((1 << bits) - 1)) << shift
            shift += bits
        chunks.append(acc.to_bytes(32 * bits, "little"))
    return b"".join(chunks)


def _pack_poly_signed(poly: Sequence[int], bound: int, n_bits: int) -> bytes:
    acc = 0
    shift = 0
    mask = (1 << n_bits) - 1
    for x in poly:
        centered = _center_mod_q(x)
        acc |= ((bound - centered) & mask) << shift
        shift += n_bits
    return acc.to_bytes(32 * n_bits, "little")


def _unpack_poly_signed(buf: bytes, bound: int, n_bits: int) -> List[int]:
    acc = int.from_bytes(buf, "little")
    mask = (1 << n_bits) - 1
    out = [0] * N_DSA
    for i in range(N_DSA):
        v = acc & mask
        acc >>= n_bits
        out[i] = (bound - v) % Q_DSA
    return out


def _pack_poly_t1(poly: Sequence[int]) -> bytes:
    acc = 0
    shift = 0
    for x in poly:
        acc |= (x & 0x3FF) << shift
        shift += 10
    return acc.to_bytes(320, "little")


def _unpack_poly_t1(buf: bytes) -> List[int]:
    acc = int.from_bytes(buf, "little")
    out = [0] * N_DSA
    for i in range(N_DSA):
        out[i] = acc & 0x3FF
        acc >>= 10
    return out


def _pack_hints(h_vec: Sequence[Sequence[int]], omega: int, k: int) -> bytes:
    buf = bytearray(omega + k)
    idx = 0
    for i in range(k):
        for j in range(N_DSA):
            if h_vec[i][j] == 1:
                buf[idx] = j
                idx += 1
        buf[omega + i] = idx
    return bytes(buf)


def _unpack_hints(buf: bytes, omega: int, k: int) -> Optional[List[List[int]]]:
    if len(buf) != omega + k:
        return None
    h_vec = [[0] * N_DSA for _ in range(k)]
    idx = 0
    for i in range(k):
        limit = buf[omega + i]
        if limit < idx or limit > omega:
            return None
        prev = -1
        for pos in range(idx, limit):
            j = buf[pos]
            if j <= prev:
                return None
            h_vec[i][j] = 1
            prev = j
        idx = limit
    # Remaining hint slots must be zero (canonical encoding check)
    for pos in range(idx, omega):
        if buf[pos] != 0:
            return None
    return h_vec


# ==============================================================================
# FIPS 204 ML-DSA KeyGen / Sign / Verify
# ==============================================================================


def mldsa_keygen(
    variant: str = "ML-DSA-44",
    seed: Optional[bytes] = None,
) -> Tuple[bytes, bytes]:
    """FIPS 204 Algorithm 1: ML-DSA.KeyGen() -> (pk, sk)."""
    params = get_mldsa_params(variant)
    xi = os.urandom(32) if seed is None else seed
    if len(xi) != 32:
        raise ValueError("ML-DSA KeyGen seed xi must be 32 bytes.")

    expanded = hashlib.shake_256(xi + bytes([params.k, params.l])).digest(128)
    rho, rho_prime, cap_k = expanded[:32], expanded[32:96], expanded[96:128]

    a_hat = _expand_matrix_a(rho, params.k, params.l)
    s1 = [_rej_bounded_poly(rho_prime, r, params.eta) for r in range(params.l)]
    s2 = [_rej_bounded_poly(rho_prime, params.l + r, params.eta) for r in range(params.k)]

    s1_hat = [ntt_dsa(p) for p in s1]
    a_s1 = [inv_ntt_dsa(p) for p in _mat_vec_mul_ntt(a_hat, s1_hat)]
    t = [poly_add_dsa(a_s1[i], s2[i]) for i in range(params.k)]

    t1: List[List[int]] = []
    t0: List[List[int]] = []
    for poly in t:
        p1, p0 = [], []
        for coeff in poly:
            r1, r0 = power2round_coeff(coeff)
            p1.append(r1)
            p0.append(r0 % Q_DSA)
        t1.append(p1)
        t0.append(p0)

    pk = rho + b"".join(_pack_poly_t1(p) for p in t1)
    tr = hashlib.shake_256(pk).digest(64)

    eta_bits = 3 if params.eta == 2 else 4
    sk = (
        rho
        + cap_k
        + tr
        + b"".join(_pack_poly_signed(p, params.eta, eta_bits) for p in s1)
        + b"".join(_pack_poly_signed(p, params.eta, eta_bits) for p in s2)
        + b"".join(_pack_poly_signed(p, 1 << (D_DROP - 1), D_DROP) for p in t0)
    )
    return pk, sk


def mldsa_sign(
    sk: bytes,
    message: bytes,
    variant: str = "ML-DSA-44",
    context: bytes = b"",
    rnd: Optional[bytes] = None,
) -> Tuple[bytes, int]:
    """
    FIPS 204 Algorithm 2/7: ML-DSA.Sign(sk, M) -> (signature_bytes, rejection_attempts).
    Returns exact signature and count of Fiat-Shamir-with-Aborts iterations performed.
    """
    params = get_mldsa_params(variant)
    eta_bits = 3 if params.eta == 2 else 4
    s_poly_len = 32 * eta_bits
    t0_poly_len = 32 * D_DROP

    expected_sk_len = 128 + (params.l + params.k) * s_poly_len + params.k * t0_poly_len
    if len(sk) != expected_sk_len:
        raise ValueError(f"Invalid ML-DSA secret key length {len(sk)} != {expected_sk_len}.")

    pos = 0
    rho = sk[pos : pos + 32]; pos += 32
    cap_k = sk[pos : pos + 32]; pos += 32
    tr = sk[pos : pos + 64]; pos += 64

    s1 = []
    for _ in range(params.l):
        s1.append(_unpack_poly_signed(sk[pos : pos + s_poly_len], params.eta, eta_bits))
        pos += s_poly_len
    s2 = []
    for _ in range(params.k):
        s2.append(_unpack_poly_signed(sk[pos : pos + s_poly_len], params.eta, eta_bits))
        pos += s_poly_len
    t0 = []
    for _ in range(params.k):
        t0.append(_unpack_poly_signed(sk[pos : pos + t0_poly_len], 1 << (D_DROP - 1), D_DROP))
        pos += t0_poly_len

    a_hat = _expand_matrix_a(rho, params.k, params.l)
    s1_hat = [ntt_dsa(p) for p in s1]
    s2_hat = [ntt_dsa(p) for p in s2]
    t0_hat = [ntt_dsa(p) for p in t0]

    # FIPS 204 domain separation prefix: M' = 0x00 || len(ctx) || ctx || M
    m_prime = bytes([0, len(context)]) + context + message
    mu = hashlib.shake_256(tr + m_prime).digest(64)
    rnd_bytes = bytes(32) if rnd is None else rnd
    rho_pp = hashlib.shake_256(cap_k + rnd_bytes + mu).digest(64)

    kappa = 0
    attempts = 0
    z_bits = 18 if params.gamma1 == (1 << 17) else 20

    while True:
        attempts += 1
        y = [_expand_mask_poly(rho_pp, kappa + r, params.gamma1) for r in range(params.l)]
        kappa += params.l

        y_hat = [ntt_dsa(p) for p in y]
        w = [inv_ntt_dsa(p) for p in _mat_vec_mul_ntt(a_hat, y_hat)]
        w1 = [high_bits_poly(p, params.gamma2) for p in w]

        c_tilde = hashlib.shake_256(mu + _encode_w1_vec(w1, params.gamma2)).digest(params.c_tilde_bytes)
        c_poly = sample_in_ball(c_tilde, params.tau)
        c_hat = ntt_dsa(c_poly)

        cs1 = [inv_ntt_dsa(poly_mul_ntt_dsa(c_hat, p)) for p in s1_hat]
        z = [poly_add_dsa(y[i], cs1[i]) for i in range(params.l)]
        if _inf_norm_vec(z) >= params.gamma1 - params.beta:
            continue

        cs2 = [inv_ntt_dsa(poly_mul_ntt_dsa(c_hat, p)) for p in s2_hat]
        w_minus_cs2 = [poly_sub_dsa(w[i], cs2[i]) for i in range(params.k)]
        r0 = [low_bits_poly(p, params.gamma2) for p in w_minus_cs2]
        if _inf_norm_vec(r0) >= params.gamma2 - params.beta:
            continue

        ct0 = [inv_ntt_dsa(poly_mul_ntt_dsa(c_hat, p)) for p in t0_hat]
        if _inf_norm_vec(ct0) >= params.gamma2:
            continue

        h = [
            make_hint_poly(poly_neg_dsa(ct0[i]), poly_add_dsa(w_minus_cs2[i], ct0[i]), params.gamma2)
            for i in range(params.k)
        ]
        hint_weight = sum(sum(poly) for poly in h)
        if hint_weight > params.omega:
            continue

        sig = (
            c_tilde
            + b"".join(_pack_poly_signed(p, params.gamma1, z_bits) for p in z)
            + _pack_hints(h, params.omega, params.k)
        )
        return sig, attempts


def mldsa_verify(
    pk: bytes,
    message: bytes,
    signature: bytes,
    variant: str = "ML-DSA-44",
    context: bytes = b"",
) -> bool:
    """FIPS 204 Algorithm 3/8: ML-DSA.Verify(pk, M, sig) -> bool."""
    params = get_mldsa_params(variant)
    expected_pk_len = 32 + 320 * params.k
    z_bits = 18 if params.gamma1 == (1 << 17) else 20
    z_poly_len = 32 * z_bits
    expected_sig_len = params.c_tilde_bytes + params.l * z_poly_len + params.omega + params.k

    if len(pk) != expected_pk_len or len(signature) != expected_sig_len:
        return False

    rho = pk[:32]
    t1 = [_unpack_poly_t1(pk[32 + 320 * i : 32 + 320 * (i + 1)]) for i in range(params.k)]

    pos = 0
    c_tilde = signature[pos : pos + params.c_tilde_bytes]; pos += params.c_tilde_bytes
    z = []
    for _ in range(params.l):
        z.append(_unpack_poly_signed(signature[pos : pos + z_poly_len], params.gamma1, z_bits))
        pos += z_poly_len
    h = _unpack_hints(signature[pos:], params.omega, params.k)
    if h is None:
        return False

    if _inf_norm_vec(z) >= params.gamma1 - params.beta:
        return False

    a_hat = _expand_matrix_a(rho, params.k, params.l)
    tr = hashlib.shake_256(pk).digest(64)
    m_prime = bytes([0, len(context)]) + context + message
    mu = hashlib.shake_256(tr + m_prime).digest(64)

    c_poly = sample_in_ball(c_tilde, params.tau)
    c_hat = ntt_dsa(c_poly)
    z_hat = [ntt_dsa(p) for p in z]
    az_hat = _mat_vec_mul_ntt(a_hat, z_hat)

    w_prime_approx: List[List[int]] = []
    for i in range(params.k):
        t1_scaled = [(coeff << D_DROP) % Q_DSA for coeff in t1[i]]
        ct1_hat = poly_mul_ntt_dsa(c_hat, ntt_dsa(t1_scaled))
        diff_hat = poly_sub_dsa(az_hat[i], ct1_hat)
        w_prime_approx.append(inv_ntt_dsa(diff_hat))

    w1_prime = [use_hint_poly(h[i], w_prime_approx[i], params.gamma2) for i in range(params.k)]
    c_tilde_check = hashlib.shake_256(mu + _encode_w1_vec(w1_prime, params.gamma2)).digest(params.c_tilde_bytes)
    return hmac.compare_digest(c_tilde, c_tilde_check)


def sign_quantum_job_receipt(
    job_payload: Dict[str, object],
    variant: str = "ML-DSA-44",
    seed: Optional[int] = None,
    tamper_receipt: bool = False,
) -> Dict[str, object]:
    """Sign a QuantumVista Cloud job execution receipt using NIST FIPS 204 ML-DSA."""
    params = get_mldsa_params(variant)
    seed_bytes = hashlib.sha3_256(f"mldsa-receipt-{seed}-{params.name}".encode()).digest() if seed is not None else None
    canonical = json.dumps(job_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    t0 = time.perf_counter()
    pk, sk = mldsa_keygen(params.name, seed=seed_bytes)
    t1 = time.perf_counter()
    sig, attempts = mldsa_sign(sk, canonical, variant=params.name, context=b"QuantumVista-JobReceipt-v4")
    t2 = time.perf_counter()

    verify_msg = canonical if not tamper_receipt else (canonical + b" ")
    valid = mldsa_verify(pk, verify_msg, sig, variant=params.name, context=b"QuantumVista-JobReceipt-v4")
    t3 = time.perf_counter()

    return {
        "standard": "NIST FIPS 204",
        "algorithm": params.name,
        "nist_security_level": params.nist_level,
        "ring": "Z_8380417[X] / (X^256 + 1)",
        "pk_bytes": len(pk),
        "sk_bytes": len(sk),
        "signature_bytes": len(sig),
        "fiat_shamir_rejection_attempts": attempts,
        "tamper_injected": tamper_receipt,
        "signature_valid": valid,
        "pk_fingerprint_sha3": hashlib.sha3_256(pk).hexdigest()[:24],
        "sig_fingerprint_sha3": hashlib.sha3_256(sig).hexdigest()[:24],
        "timings_ms": {
            "keygen_ms": round((t1 - t0) * 1000.0, 3),
            "sign_ms": round((t2 - t1) * 1000.0, 3),
            "verify_ms": round((t3 - t2) * 1000.0, 3),
        },
    }
