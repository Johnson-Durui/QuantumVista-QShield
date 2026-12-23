"""Messages that end in the middle of a byte, against a Keccak written on lists of bits.

The interesting case: when the first bit of the SHA-3 padding is the last bit of a block, the
closing bit needs a block of its own. One ACVP vector found that this was wrong at first.
"""
import hashlib

import pytest

from qshield import crypto

RATE = {"SHA3-256": 1088, "SHA3-512": 576, "SHAKE-128": 1344}
SUFFIX = {"SHA3-256": [0, 1], "SHA3-512": [0, 1], "SHAKE-128": [1, 1, 1, 1]}


def _rotl(v, n):
    n %= 64
    return ((v << n) | (v >> (64 - n))) & (2**64 - 1) if n else v


def _keccak_f(a):
    lfsr = 1
    for _ in range(24):
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        a = [[a[x][y] ^ c[(x - 1) % 5] ^ _rotl(c[(x + 1) % 5], 1) for y in range(5)] for x in range(5)]
        x, y, cur = 1, 0, a[1][0]
        for t in range(24):
            x, y = y, (2 * x + 3 * y) % 5
            cur, a[x][y] = a[x][y], _rotl(cur, (t + 1) * (t + 2) // 2)
        a = [[a[x][y] ^ (~a[(x + 1) % 5][y] & a[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        for j in range(7):
            if lfsr & 1:
                a[0][0] ^= 1 << (2**j - 1)
            lfsr = (lfsr << 1) ^ (0x171 if lfsr & 0x80 else 0)
    return a


def reference(alg, bits, out_bits):
    """FIPS 202, algorithm 8, on a list of bits."""
    rate = RATE[alg]
    m = bits + SUFFIX[alg] + [1]
    m += [0] * (-(len(m) + 1) % rate) + [1]
    a = [[0] * 5 for _ in range(5)]
    for i in range(0, len(m), rate):
        for k, b in enumerate(m[i:i + rate]):
            a[(k // 64) % 5][k // 320] ^= b << (k % 64)
        a = _keccak_f(a)
    out = []
    while len(out) < out_bits:
        out += [(a[(k // 64) % 5][k // 320] >> (k % 64)) & 1 for k in range(rate)]
        a = _keccak_f(a)
    return out[:out_bits]


def pack(bits):  # FIPS 202, appendix B: the first bit is the lowest
    return bytes(sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8))


def message(n):
    stream = hashlib.sha256(b"bits").digest() * 8
    return [(stream[i // 8] >> (i % 8)) & 1 for i in range(n)]


def test_the_reference_itself_is_right():
    assert pack(reference("SHA3-256", message(800), 256)) == hashlib.sha3_256(pack(message(800))).digest()
    assert pack(reference("SHAKE-128", message(8), 3000)) == hashlib.shake_128(pack(message(8))).digest(375)


@pytest.mark.parametrize("alg,out_bits", [("SHA3-256", 256), ("SHA3-512", 512), ("SHAKE-128", 2003)])
def test_every_length_around_a_block_boundary(alg, out_bits):
    for n in list(range(0, 18)) + list(range(RATE[alg] - 17, RATE[alg] + 10)):
        bits = message(n)
        assert crypto.hash_bits(alg, pack(bits), n, out_bits) == pack(reference(alg, bits, out_bits)), (alg, n)


def test_whole_bytes_agree_with_the_byte_interface():
    data = bytes(range(200))
    for alg in crypto.HASHES:
        out = 40 if alg.startswith("SHAKE") else None
        assert crypto.hash_bits(alg, data, 1600, out and 8 * out) == crypto.hash(alg, data, out)


def test_sha2_reads_the_high_bits():
    a = crypto.hash_bits("SHA2-256", b"\x68", 5)
    assert a == crypto.hash_bits("SHA2-256", b"\x6f", 5), "bits after the end of the message must not count"
    assert a != crypto.hash_bits("SHA2-256", b"\x68", 6)


def test_wrong_lengths_are_refused():
    for bad in (-1, 17):
        with pytest.raises(ValueError):
            crypto.hash_bits("SHA3-256", b"ab", bad)
    with pytest.raises(ValueError):
        crypto.hash_bits("SHA3-256", b"ab", 9, 128)
    with pytest.raises(ValueError):
        crypto.hash_bits("SHAKE-128", b"ab", 9)
