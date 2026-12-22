"""Bitcoin address & script encodings: Base58Check, BIP-173 Bech32, BIP-350 Bech32m, scriptPubKey builders.

Pure Python, zero dependencies. Hash callbacks are injectable so the C++20 Engine 7 SHA256d can be used.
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

# BIP-360 (P2QRH) is a draft proposal; QShield encodes P2QRH outputs as SegWit v3 (bech32m "bc1r...")
# with a 32-byte SHA3-256 commitment program, mirroring the original BIP-360 P2QRH witness version.
P2QRH_WITNESS_VERSION = 3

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
            raise ValueError(f"非法 Base58 字符：{ch!r}")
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
        raise ValueError("Base58Check 数据过短")
    body, checksum = raw[:-4], raw[-4:]
    if h(body)[:4] != checksum:
        raise ValueError("Base58Check 校验和不匹配")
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
        raise ValueError("Bech32 含非法字符")
    if bech.lower() != bech and bech.upper() != bech:
        raise ValueError("Bech32 大小写混用")
    bech = bech.lower()
    pos = bech.rfind("1")
    if pos < 1 or pos + 7 > len(bech) or len(bech) > 90:
        raise ValueError("Bech32 分隔符或长度非法")
    hrp = bech[:pos]
    data = []
    for c in bech[pos + 1:]:
        idx = BECH32_CHARSET.find(c)
        if idx < 0:
            raise ValueError(f"Bech32 非法字符：{c!r}")
        data.append(idx)
    const = bech32_polymod(bech32_hrp_expand(hrp) + data)
    if const not in (BECH32_CONST, BECH32M_CONST):
        raise ValueError("Bech32/Bech32m 校验和不匹配")
    return hrp, data[:-6], const


def convertbits(data: Sequence[int], frombits: int, tobits: int, pad: bool = True) -> list[int]:
    acc = 0
    bits = 0
    ret: list[int] = []
    maxv = (1 << tobits) - 1
    max_acc = (1 << (frombits + tobits - 1)) - 1
    for value in data:
        if value < 0 or (value >> frombits):
            raise ValueError("convertbits 输入越界")
        acc = ((acc << frombits) | value) & max_acc
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            ret.append((acc >> bits) & maxv)
    if pad:
        if bits:
            ret.append((acc << (tobits - bits)) & maxv)
    elif bits >= frombits or ((acc << (tobits - bits)) & maxv):
        raise ValueError("convertbits 填充非法")
    return ret


def segwit_encode(hrp: str, witver: int, witprog: bytes) -> str:
    const = BECH32_CONST if witver == 0 else BECH32M_CONST
    addr = bech32_encode(hrp, [witver] + convertbits(witprog, 8, 5), const)
    segwit_decode(hrp, addr)  # self-check per BIP-173/350 reference
    return addr


def segwit_decode(hrp: str, addr: str) -> tuple[int, bytes]:
    hrp_got, data, const = bech32_decode(addr)
    if hrp_got != hrp:
        raise ValueError(f"HRP 不匹配：期望 {hrp}，实际 {hrp_got}")
    if not data:
        raise ValueError("SegWit 数据为空")
    witver = data[0]
    prog = bytes(convertbits(data[1:], 5, 8, False))
    if len(prog) < 2 or len(prog) > 40:
        raise ValueError("见证程序长度非法")
    if witver > 16:
        raise ValueError("见证版本非法")
    if witver == 0 and len(prog) not in (20, 32):
        raise ValueError("v0 见证程序必须为 20 或 32 字节")
    if (witver == 0 and const != BECH32_CONST) or (witver != 0 and const != BECH32M_CONST):
        raise ValueError("见证版本与 Bech32/Bech32m 编码不匹配 (BIP-350)")
    return witver, prog


# ---------------------------------------------------------------------------
# scriptPubKey builders & addresses
# ---------------------------------------------------------------------------
def p2pk_script(pubkey: bytes) -> bytes:
    if len(pubkey) not in (33, 65):
        raise ValueError("P2PK 公钥必须为 33 或 65 字节")
    return bytes([len(pubkey)]) + pubkey + b"\xac"


def p2pkh_script(h160: bytes) -> bytes:
    return b"\x76\xa9\x14" + h160 + b"\x88\xac"


def p2wpkh_script(h160: bytes) -> bytes:
    return b"\x00\x14" + h160


def p2tr_script(output_xonly: bytes) -> bytes:
    return b"\x51\x20" + output_xonly


def p2qrh_script(commitment32: bytes) -> bytes:
    return bytes([0x50 + P2QRH_WITNESS_VERSION, 0x20]) + commitment32


def p2pkh_address(h160: bytes, sha256d: HashFn | None = None) -> str:
    return base58check_encode(P2PKH_VERSION_MAINNET, h160, sha256d)


def p2sh_address(script_hash160: bytes, sha256d: HashFn | None = None) -> str:
    return base58check_encode(P2SH_VERSION_MAINNET, script_hash160, sha256d)


def p2wpkh_address(h160: bytes, hrp: str = "bc") -> str:
    return segwit_encode(hrp, 0, h160)


def p2tr_address(output_xonly: bytes, hrp: str = "bc") -> str:
    return segwit_encode(hrp, 1, output_xonly)


def p2qrh_address(commitment32: bytes, hrp: str = "bc") -> str:
    return segwit_encode(hrp, P2QRH_WITNESS_VERSION, commitment32)


def classify_address(addr: str) -> str:
    """Best-effort script-type classification of a mainnet address string."""
    a = addr.strip()
    low = a.lower()
    if low.startswith("bc1"):
        try:
            ver, prog = segwit_decode("bc", a)
        except ValueError:
            return "UNKNOWN"
        if ver == 0:
            return "P2WPKH" if len(prog) == 20 else "P2WSH"
        if ver == 1 and len(prog) == 32:
            return "P2TR"
        if ver == P2QRH_WITNESS_VERSION:
            return "P2QRH"
        return "UNKNOWN"
    if a.startswith("1"):
        return "P2PKH"
    if a.startswith("3"):
        return "P2SH"
    return "UNKNOWN"
