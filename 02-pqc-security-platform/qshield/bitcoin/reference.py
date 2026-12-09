"""Independent pure-Python secp256k1 reference (affine arithmetic over Python big integers).

Used for cross-validating the C++20 Engine 7 in tests and as a graceful fallback when the DLL
is not yet compiled. Deliberately simple and NOT constant-time — never use for real funds.
"""

from __future__ import annotations

import hashlib
import hmac

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)

Point = tuple[int, int] | None


def point_add(p1: Point, p2: Point) -> Point:
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    if p1[0] == p2[0] and (p1[1] + p2[1]) % P == 0:
        return None
    if p1 == p2:
        lam = 3 * p1[0] * p1[0] * pow(2 * p1[1], P - 2, P) % P
    else:
        lam = (p2[1] - p1[1]) * pow(p2[0] - p1[0], P - 2, P) % P
    x3 = (lam * lam - p1[0] - p2[0]) % P
    return x3, (lam * (p1[0] - x3) - p1[1]) % P


def point_mul(pt: Point, k: int) -> Point:
    result: Point = None
    addend = pt
    while k:
        if k & 1:
            result = point_add(result, addend)
        addend = point_add(addend, addend)
        k >>= 1
    return result


def lift_x(x: int) -> Point:
    if x >= P:
        return None
    c = (pow(x, 3, P) + 7) % P
    y = pow(c, (P + 1) // 4, P)
    if y * y % P != c:
        return None
    return x, (y if y % 2 == 0 else P - y)


def tagged_hash(tag: str, msg: bytes) -> bytes:
    th = hashlib.sha256(tag.encode("utf-8")).digest()
    return hashlib.sha256(th + th + msg).digest()


def pubkey_formats(seckey: bytes) -> tuple[bytes, bytes, bytes]:
    d = int.from_bytes(seckey, "big")
    if not 1 <= d < N:
        raise ValueError("私钥超出 secp256k1 有效范围")
    pt = point_mul(G, d)
    assert pt is not None
    x = pt[0].to_bytes(32, "big")
    y = pt[1].to_bytes(32, "big")
    return bytes([2 + (pt[1] & 1)]) + x, b"\x04" + x + y, x


def ecdsa_sign_rfc6979(seckey: bytes, msghash: bytes) -> bytes:
    d = int.from_bytes(seckey, "big")
    z = int.from_bytes(msghash, "big") % N
    h1 = z.to_bytes(32, "big")
    v = b"\x01" * 32
    k_ = b"\x00" * 32
    k_ = hmac.new(k_, v + b"\x00" + seckey + h1, hashlib.sha256).digest()
    v = hmac.new(k_, v, hashlib.sha256).digest()
    k_ = hmac.new(k_, v + b"\x01" + seckey + h1, hashlib.sha256).digest()
    v = hmac.new(k_, v, hashlib.sha256).digest()
    while True:
        v = hmac.new(k_, v, hashlib.sha256).digest()
        k = int.from_bytes(v, "big")
        if 1 <= k < N:
            rp = point_mul(G, k)
            assert rp is not None
            r = rp[0] % N
            s = pow(k, N - 2, N) * (z + r * d) % N
            if r and s:
                if s > N // 2:
                    s = N - s
                return r.to_bytes(32, "big") + s.to_bytes(32, "big")
        k_ = hmac.new(k_, v + b"\x00", hashlib.sha256).digest()
        v = hmac.new(k_, v, hashlib.sha256).digest()


def ecdsa_verify(pub_point: tuple[int, int], msghash: bytes, sig: bytes) -> bool:
    r = int.from_bytes(sig[:32], "big")
    s = int.from_bytes(sig[32:], "big")
    if not (1 <= r < N and 1 <= s <= N // 2):
        return False
    z = int.from_bytes(msghash, "big") % N
    w = pow(s, N - 2, N)
    pt = point_add(point_mul(G, z * w % N), point_mul(pub_point, r * w % N))
    return pt is not None and pt[0] % N == r


def schnorr_sign(seckey: bytes, msg: bytes, aux: bytes) -> bytes:
    d0 = int.from_bytes(seckey, "big")
    pt = point_mul(G, d0)
    assert pt is not None
    d = d0 if pt[1] % 2 == 0 else N - d0
    t = (d ^ int.from_bytes(tagged_hash("BIP0340/aux", aux), "big")).to_bytes(32, "big")
    px = pt[0].to_bytes(32, "big")
    k0 = int.from_bytes(tagged_hash("BIP0340/nonce", t + px + msg), "big") % N
    rp = point_mul(G, k0)
    assert rp is not None
    k = k0 if rp[1] % 2 == 0 else N - k0
    rx = rp[0].to_bytes(32, "big")
    e = int.from_bytes(tagged_hash("BIP0340/challenge", rx + px + msg), "big") % N
    return rx + ((k + e * d) % N).to_bytes(32, "big")


def schnorr_verify(xonly: bytes, msg: bytes, sig: bytes) -> bool:
    pt = lift_x(int.from_bytes(xonly, "big"))
    if pt is None or len(sig) != 64:
        return False
    r = int.from_bytes(sig[:32], "big")
    s = int.from_bytes(sig[32:], "big")
    if r >= P or s >= N:
        return False
    e = int.from_bytes(tagged_hash("BIP0340/challenge", sig[:32] + xonly + msg), "big") % N
    rp = point_add(point_mul(G, s), point_mul(pt, N - e))
    return rp is not None and rp[1] % 2 == 0 and rp[0] == r


def taproot_tweak(internal_xonly: bytes, merkle_root: bytes | None = None) -> tuple[bytes, int]:
    pt = lift_x(int.from_bytes(internal_xonly, "big"))
    if pt is None:
        raise ValueError("内部公钥不在曲线上")
    t = int.from_bytes(tagged_hash("TapTweak", internal_xonly + (merkle_root or b"")), "big")
    if t >= N:
        raise ValueError("TapTweak 越界")
    q = point_add(pt, point_mul(G, t))
    assert q is not None
    return q[0].to_bytes(32, "big"), q[1] & 1
