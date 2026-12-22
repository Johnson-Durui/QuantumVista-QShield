"""Bitcoin address encodings: Base58Check, Bech32 (BIP-173), Bech32m (BIP-350).

Pure Python. Base58Check checksums use hashlib's SHA-256 by default.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence

B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
BECH32_CONST = 1
BECH32M_CONST = 0x2BC830A3

P2PKH_VERSION_MAINNET = b"\x00"
P2SH_VERSION_MAINNET = b"\x05"

HashFn = Callable[[bytes], bytes]


def _py_sha256d(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


# ---------------------------------------------------------------------------
# Base58 / Base58Check
# ---------------------------------------------------------------------------
def base58_encode(data: bytes) -> str:
    n = int.from_bytes(data, "big")
    out = ""
    while n > 0:
        n, rem = divmod(n, 58)
        out = B58_ALPHABET[rem] + out
    pad = len(data) - len(data.lstrip(b"\x00"))
    return "1" * pad + out


def base58_decode(text: str) -> bytes:
    n = 0
    for ch in text:
        idx = B58_ALPHABET.find(ch)
        if idx < 0:
            raise ValueError(f"invalid Base58 character {ch!r}")
        n = n * 58 + idx
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(text) - len(text.lstrip("1"))
    return b"\x00" * pad + body


def base58check_encode(version: bytes, payload: bytes, sha256d: HashFn | None = None) -> str:
    h = sha256d or _py_sha256d
    data = version + payload
    return base58_encode(data + h(data)[:4])


def base58check_decode(text: str, sha256d: HashFn | None = None) -> bytes:
    h = sha256d or _py_sha256d
    raw = base58_decode(text)
    if len(raw) < 5:
        raise ValueError("Base58Check data too short")
    body, checksum = raw[:-4], raw[-4:]
    if h(body)[:4] != checksum:
        raise ValueError("Base58Check checksum mismatch")
    return body


# ---------------------------------------------------------------------------
# BIP-173 Bech32 / BIP-350 Bech32m
# ---------------------------------------------------------------------------
def bech32_polymod(values: Sequence[int]) -> int:
    generator = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for value in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ value
        for i in range(5):
            if (top >> i) & 1:
                chk ^= generator[i]
    return chk


def bech32_hrp_expand(hrp: str) -> list[int]:
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def bech32_create_checksum(hrp: str, data: Sequence[int], const: int) -> list[int]:
    polymod = bech32_polymod(bech32_hrp_expand(hrp) + list(data) + [0] * 6) ^ const
    return [(polymod >> (5 * (5 - i))) & 31 for i in range(6)]


def bech32_encode(hrp: str, data: Sequence[int], const: int) -> str:
    combined = list(data) + bech32_create_checksum(hrp, data, const)
    return hrp + "1" + "".join(BECH32_CHARSET[d] for d in combined)


def bech32_decode(bech: str) -> tuple[str, list[int], int]:
    if any(ord(c) < 33 or ord(c) > 126 for c in bech):
        raise ValueError("Bech32 string contains invalid characters")
    if bech.lower() != bech and bech.upper() != bech:
        raise ValueError("Bech32 string mixes upper and lower case")
    bech = bech.lower()
    pos = bech.rfind("1")
    if pos < 1 or pos + 7 > len(bech) or len(bech) > 90:
        raise ValueError("Bech32 separator or length invalid")
    hrp = bech[:pos]
    data = []
    for c in bech[pos + 1:]:
        idx = BECH32_CHARSET.find(c)
        if idx < 0:
            raise ValueError(f"invalid Bech32 character {c!r}")
        data.append(idx)
    const = bech32_polymod(bech32_hrp_expand(hrp) + data)
    if const not in (BECH32_CONST, BECH32M_CONST):
        raise ValueError("Bech32/Bech32m checksum mismatch")
    return hrp, data[:-6], const


def convertbits(data: Sequence[int], frombits: int, tobits: int, pad: bool = True) -> list[int]:
    acc = 0
    bits = 0
    ret: list[int] = []
    maxv = (1 << tobits) - 1
    max_acc = (1 << (frombits + tobits - 1)) - 1
    for value in data:
        if value < 0 or (value >> frombits):
            raise ValueError("convertbits: value out of range")
        acc = ((acc << frombits) | value) & max_acc
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            ret.append((acc >> bits) & maxv)
    if pad:
        if bits:
            ret.append((acc << (tobits - bits)) & maxv)
    elif bits >= frombits or ((acc << (tobits - bits)) & maxv):
        raise ValueError("convertbits: invalid padding")
    return ret


def segwit_encode(hrp: str, witver: int, witprog: bytes) -> str:
    const = BECH32_CONST if witver == 0 else BECH32M_CONST
    addr = bech32_encode(hrp, [witver] + convertbits(witprog, 8, 5), const)
    segwit_decode(hrp, addr)  # self-check per BIP-173/350 reference
    return addr


def segwit_decode(hrp: str, addr: str) -> tuple[int, bytes]:
    hrp_got, data, const = bech32_decode(addr)
    if hrp_got != hrp:
        raise ValueError(f"wrong human-readable part: expected {hrp}, got {hrp_got}")
    if not data:
        raise ValueError("empty SegWit data")
    witver = data[0]
    prog = bytes(convertbits(data[1:], 5, 8, False))
    if len(prog) < 2 or len(prog) > 40:
        raise ValueError("invalid witness program length")
    if witver > 16:
        raise ValueError("invalid witness version")
    if witver == 0 and len(prog) not in (20, 32):
        raise ValueError("a version 0 witness program must be 20 or 32 bytes")
    if (witver == 0 and const != BECH32_CONST) or (witver != 0 and const != BECH32M_CONST):
        raise ValueError("witness version does not match Bech32/Bech32m (BIP-350)")
    return witver, prog


# ---------------------------------------------------------------------------
# scriptPubKey builders & addresses
# ---------------------------------------------------------------------------
def p2pk_script(pubkey: bytes) -> bytes:
    if len(pubkey) not in (33, 65):
        raise ValueError("a P2PK public key must be 33 or 65 bytes")
    return bytes([len(pubkey)]) + pubkey + b"\xac"


def p2pkh_script(h160: bytes) -> bytes:
    return b"\x76\xa9\x14" + h160 + b"\x88\xac"


def p2wpkh_script(h160: bytes) -> bytes:
    return b"\x00\x14" + h160


def p2tr_script(output_xonly: bytes) -> bytes:
    return b"\x51\x20" + output_xonly


def p2pkh_address(h160: bytes, sha256d: HashFn | None = None) -> str:
    return base58check_encode(P2PKH_VERSION_MAINNET, h160, sha256d)


def p2sh_address(script_hash160: bytes, sha256d: HashFn | None = None) -> str:
    return base58check_encode(P2SH_VERSION_MAINNET, script_hash160, sha256d)


def p2wpkh_address(h160: bytes, hrp: str = "bc") -> str:
    return segwit_encode(hrp, 0, h160)


def p2tr_address(output_xonly: bytes, hrp: str = "bc") -> str:
    return segwit_encode(hrp, 1, output_xonly)


def p2mr_address(merkle_root: bytes, hrp: str = "bc") -> str:
    """BIP-360 Pay-to-Merkle-Root: SegWit version 2, addresses start with bc1z."""
    if len(merkle_root) != 32:
        raise ValueError("a P2MR program is a 32-byte Merkle root")
    return segwit_encode(hrp, 2, merkle_root)
