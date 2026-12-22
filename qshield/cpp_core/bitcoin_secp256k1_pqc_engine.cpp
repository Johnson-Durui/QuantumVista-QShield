// QShield PQC Enterprise v2.0 — Engine 7: Bitcoin secp256k1 / BIP-340 / BIP-360 P2QRH Hybrid PQC Engine
//
// 100% zero-dependency C++20 (no OpenSSL / libsecp256k1 / external libraries):
//   - NIST FIPS 180-4 SHA-256, Bitcoin SHA256d, BIP-340 tagged hashes, RFC 2104 HMAC-SHA256
//   - ISO/IEC 10118-3 RIPEMD-160 and Bitcoin HASH160(x) = RIPEMD160(SHA256(x))
//   - secp256k1 (p = 2^256 - 2^32 - 977, y^2 = x^3 + 7) with 4x64-bit limbs:
//       field mod-p add/sub/mul/sqr/inv/sqrt, scalar mod-n add/mul/inv,
//       Jacobian projective doubling/addition, 4-bit fixed-window scalar multiplication,
//       64x16 precomputed fixed-base comb table for k*G,
//       compressed (02/03), uncompressed (04) and BIP-340 x-only public keys
//   - RFC 6979 deterministic ECDSA-secp256k1 (HMAC-SHA256 DRBG, low-S canonical, compact r||s)
//   - BIP-340 Schnorr signatures (BIP0340/aux, BIP0340/nonce, BIP0340/challenge)
//   - BIP-341 Taproot key-path output-key tweak (TapTweak)
//   - BIP-360 / P2QRH style hybrid witness: BIP-340 Schnorr + FIPS 204 ML-DSA-44/65/87 or
//     FIPS 205 SLH-DSA-SHAKE-128s/128f bound to a 32-byte sighash through a FIPS 202 SHA3-256 anchor
//   - Native Known-Answer self-test (official NIST / Bitcoin Core / BIP-340 / BIP-341 vectors)
//   - OpenMP batch throughput benchmark
//
// NOTE: scalar multiplication here is a variable-time reference implementation intended for
// defensive migration tooling, auditing and education. Production wallets must use a
// constant-time, side-channel-hardened implementation (e.g. libsecp256k1).

#include "qshield_export.h"

#include <array>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

#if defined(_MSC_VER) && defined(_M_X64)
#include <intrin.h>
#pragma intrinsic(_umul128)
#endif

namespace {

// ============================================================================
// Byte helpers
// ============================================================================
inline uint32_t be32_load(const uint8_t* p) {
    return (static_cast<uint32_t>(p[0]) << 24) | (static_cast<uint32_t>(p[1]) << 16)
         | (static_cast<uint32_t>(p[2]) << 8) | static_cast<uint32_t>(p[3]);
}

inline void be32_store(uint8_t* p, uint32_t v) {
    p[0] = static_cast<uint8_t>((v >> 24) & 0xFFU);
    p[1] = static_cast<uint8_t>((v >> 16) & 0xFFU);
    p[2] = static_cast<uint8_t>((v >> 8) & 0xFFU);
    p[3] = static_cast<uint8_t>(v & 0xFFU);
}

inline void be64_store(uint8_t* p, uint64_t v) {
    for (int i = 0; i < 8; ++i) {
        p[i] = static_cast<uint8_t>((v >> (56 - 8 * i)) & 0xFFU);
    }
}

inline uint32_t le32_load(const uint8_t* p) {
    return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8)
         | (static_cast<uint32_t>(p[2]) << 16) | (static_cast<uint32_t>(p[3]) << 24);
}

inline void le32_store(uint8_t* p, uint32_t v) {
    p[0] = static_cast<uint8_t>(v & 0xFFU);
    p[1] = static_cast<uint8_t>((v >> 8) & 0xFFU);
    p[2] = static_cast<uint8_t>((v >> 16) & 0xFFU);
    p[3] = static_cast<uint8_t>((v >> 24) & 0xFFU);
}

inline void le64_store(uint8_t* p, uint64_t v) {
    for (int i = 0; i < 8; ++i) {
        p[i] = static_cast<uint8_t>((v >> (8 * i)) & 0xFFU);
    }
}

inline uint32_t rotr32(uint32_t x, unsigned int n) { return (x >> n) | (x << (32U - n)); }
inline uint32_t rotl32(uint32_t x, unsigned int n) { return (x << n) | (x >> (32U - n)); }

int hex_nibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

bool hex_decode(const char* hex, uint8_t* out, size_t n) {
    if (std::strlen(hex) != 2U * n) return false;
    for (size_t i = 0; i < n; ++i) {
        const int hi = hex_nibble(hex[2U * i]);
        const int lo = hex_nibble(hex[2U * i + 1U]);
        if (hi < 0 || lo < 0) return false;
        out[i] = static_cast<uint8_t>((hi << 4) | lo);
    }
    return true;
}

bool bytes_eq_hex(const uint8_t* b, size_t n, const char* hex) {
    std::vector<uint8_t> tmp(n);
    if (!hex_decode(hex, tmp.data(), n)) return false;
    return std::memcmp(tmp.data(), b, n) == 0;
}

// ============================================================================
// NIST FIPS 180-4 SHA-256
// ============================================================================
constexpr uint32_t SHA256_K[64] = {
    0x428a2f98U, 0x71374491U, 0xb5c0fbcfU, 0xe9b5dba5U, 0x3956c25bU, 0x59f111f1U, 0x923f82a4U, 0xab1c5ed5U,
    0xd807aa98U, 0x12835b01U, 0x243185beU, 0x550c7dc3U, 0x72be5d74U, 0x80deb1feU, 0x9bdc06a7U, 0xc19bf174U,
    0xe49b69c1U, 0xefbe4786U, 0x0fc19dc6U, 0x240ca1ccU, 0x2de92c6fU, 0x4a7484aaU, 0x5cb0a9dcU, 0x76f988daU,
    0x983e5152U, 0xa831c66dU, 0xb00327c8U, 0xbf597fc7U, 0xc6e00bf3U, 0xd5a79147U, 0x06ca6351U, 0x14292967U,
    0x27b70a85U, 0x2e1b2138U, 0x4d2c6dfcU, 0x53380d13U, 0x650a7354U, 0x766a0abbU, 0x81c2c92eU, 0x92722c85U,
    0xa2bfe8a1U, 0xa81a664bU, 0xc24b8b70U, 0xc76c51a3U, 0xd192e819U, 0xd6990624U, 0xf40e3585U, 0x106aa070U,
    0x19a4c116U, 0x1e376c08U, 0x2748774cU, 0x34b0bcb5U, 0x391c0cb3U, 0x4ed8aa4aU, 0x5b9cca4fU, 0x682e6ff3U,
    0x748f82eeU, 0x78a5636fU, 0x84c87814U, 0x8cc70208U, 0x90befffaU, 0xa4506cebU, 0xbef9a3f7U, 0xc67178f2U
};

struct Sha256Ctx {
    uint32_t st[8];
    uint8_t buf[64];
    uint64_t total;
    size_t blen;

    void init() {
        st[0] = 0x6a09e667U; st[1] = 0xbb67ae85U; st[2] = 0x3c6ef372U; st[3] = 0xa54ff53aU;
        st[4] = 0x510e527fU; st[5] = 0x9b05688cU; st[6] = 0x1f83d9abU; st[7] = 0x5be0cd19U;
        total = 0ULL;
        blen = 0U;
    }

    void compress(const uint8_t* blk) {
        uint32_t w[64];
        for (int i = 0; i < 16; ++i) w[i] = be32_load(blk + 4 * i);
        for (int i = 16; i < 64; ++i) {
            const uint32_t s0 = rotr32(w[i - 15], 7) ^ rotr32(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const uint32_t s1 = rotr32(w[i - 2], 17) ^ rotr32(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        uint32_t a = st[0], b = st[1], c = st[2], d = st[3];
        uint32_t e = st[4], f = st[5], g = st[6], hh = st[7];
        for (int i = 0; i < 64; ++i) {
            const uint32_t S1 = rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25);
            const uint32_t ch = (e & f) ^ (~e & g);
            const uint32_t t1 = hh + S1 + ch + SHA256_K[i] + w[i];
            const uint32_t S0 = rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22);
            const uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
            const uint32_t t2 = S0 + maj;
            hh = g; g = f; f = e; e = d + t1;
            d = c; c = b; b = a; a = t1 + t2;
        }
        st[0] += a; st[1] += b; st[2] += c; st[3] += d;
        st[4] += e; st[5] += f; st[6] += g; st[7] += hh;
    }

    void update(const uint8_t* data, size_t len) {
        total += static_cast<uint64_t>(len);
        while (len > 0U) {
            if (blen == 0U && len >= 64U) {
                compress(data);
                data += 64;
                len -= 64U;
                continue;
            }
            size_t take = 64U - blen;
            if (take > len) take = len;
            std::memcpy(buf + blen, data, take);
            blen += take;
            data += take;
            len -= take;
            if (blen == 64U) {
                compress(buf);
                blen = 0U;
            }
        }
    }

    void finish(uint8_t out[32]) {
        const uint64_t bits = total * 8ULL;
        buf[blen++] = 0x80U;
        if (blen > 56U) {
            std::memset(buf + blen, 0, 64U - blen);
            compress(buf);
            blen = 0U;
        }
        std::memset(buf + blen, 0, 56U - blen);
        be64_store(buf + 56, bits);
        compress(buf);
        for (int i = 0; i < 8; ++i) be32_store(out + 4 * i, st[i]);
    }
};

void sha256(const uint8_t* in, size_t len, uint8_t out[32]) {
    Sha256Ctx c;
    c.init();
    c.update(in, len);
    c.finish(out);
}

void sha256d(const uint8_t* in, size_t len, uint8_t out[32]) {
    uint8_t first[32];
    sha256(in, len, first);
    sha256(first, 32U, out);
}

void hmac_sha256(const uint8_t* key, size_t klen, const uint8_t* msg, size_t mlen, uint8_t out[32]) {
    uint8_t k0[64];
    std::memset(k0, 0, sizeof(k0));
    if (klen > 64U) {
        sha256(key, klen, k0);
    } else if (klen > 0U) {
        std::memcpy(k0, key, klen);
    }
    uint8_t ipad[64];
    uint8_t opad[64];
    for (int i = 0; i < 64; ++i) {
        ipad[i] = static_cast<uint8_t>(k0[i] ^ 0x36U);
        opad[i] = static_cast<uint8_t>(k0[i] ^ 0x5CU);
    }
    uint8_t inner[32];
    Sha256Ctx c;
    c.init();
    c.update(ipad, 64U);
    c.update(msg, mlen);
    c.finish(inner);
    c.init();
    c.update(opad, 64U);
    c.update(inner, 32U);
    c.finish(out);
}

void tagged_hash(const char* tag, const uint8_t* msg, size_t len, uint8_t out[32]) {
    uint8_t th[32];
    sha256(reinterpret_cast<const uint8_t*>(tag), std::strlen(tag), th);
    Sha256Ctx c;
    c.init();
    c.update(th, 32U);
    c.update(th, 32U);
    c.update(msg, len);
    c.finish(out);
}

// ============================================================================
// ISO/IEC 10118-3 RIPEMD-160
// ============================================================================
constexpr uint8_t RMD_RL[80] = {
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
    7, 4, 13, 1, 10, 6, 15, 3, 12, 0, 9, 5, 2, 14, 11, 8,
    3, 10, 14, 4, 9, 15, 8, 1, 2, 7, 0, 6, 13, 11, 5, 12,
    1, 9, 11, 10, 0, 8, 12, 4, 13, 3, 7, 15, 14, 5, 6, 2,
    4, 0, 5, 9, 7, 12, 2, 10, 14, 1, 3, 8, 11, 6, 15, 13
};
constexpr uint8_t RMD_RR[80] = {
    5, 14, 7, 0, 9, 2, 11, 4, 13, 6, 15, 8, 1, 10, 3, 12,
    6, 11, 3, 7, 0, 13, 5, 10, 14, 15, 8, 12, 4, 9, 1, 2,
    15, 5, 1, 3, 7, 14, 6, 9, 11, 8, 12, 2, 10, 0, 4, 13,
    8, 6, 4, 1, 3, 11, 15, 0, 5, 12, 2, 13, 9, 7, 10, 14,
    12, 15, 10, 4, 1, 5, 8, 7, 6, 2, 13, 14, 0, 3, 9, 11
};
constexpr uint8_t RMD_SL[80] = {
    11, 14, 15, 12, 5, 8, 7, 9, 11, 13, 14, 15, 6, 7, 9, 8,
    7, 6, 8, 13, 11, 9, 7, 15, 7, 12, 15, 9, 11, 7, 13, 12,
    11, 13, 6, 7, 14, 9, 13, 15, 14, 8, 13, 6, 5, 12, 7, 5,
    11, 12, 14, 15, 14, 15, 9, 8, 9, 14, 5, 6, 8, 6, 5, 12,
    9, 15, 5, 11, 6, 8, 13, 12, 5, 12, 13, 14, 11, 8, 5, 6
};
constexpr uint8_t RMD_SR[80] = {
    8, 9, 9, 11, 13, 15, 15, 5, 7, 7, 8, 11, 14, 14, 12, 6,
    9, 13, 15, 7, 12, 8, 9, 11, 7, 7, 12, 7, 6, 15, 13, 11,
    9, 7, 15, 11, 8, 6, 6, 14, 12, 13, 5, 14, 13, 13, 7, 5,
    15, 5, 8, 11, 14, 14, 6, 14, 6, 9, 12, 9, 12, 5, 15, 8,
    8, 5, 12, 9, 12, 5, 14, 6, 8, 13, 6, 5, 15, 13, 11, 11
};
constexpr uint32_t RMD_KL[5] = {0x00000000U, 0x5A827999U, 0x6ED9EBA1U, 0x8F1BBCDCU, 0xA953FD4EU};
constexpr uint32_t RMD_KR[5] = {0x50A28BE6U, 0x5C4DD124U, 0x6D703EF3U, 0x7A6D76E9U, 0x00000000U};

inline uint32_t rmd_f(int j, uint32_t x, uint32_t y, uint32_t z) {
    if (j < 16) return x ^ y ^ z;
    if (j < 32) return (x & y) | (~x & z);
    if (j < 48) return (x | ~y) ^ z;
    if (j < 64) return (x & z) | (y & ~z);
    return x ^ (y | ~z);
}

struct Rmd160Ctx {
    uint32_t st[5];
    uint8_t buf[64];
    uint64_t total;
    size_t blen;

    void init() {
        st[0] = 0x67452301U; st[1] = 0xEFCDAB89U; st[2] = 0x98BADCFEU; st[3] = 0x10325476U; st[4] = 0xC3D2E1F0U;
        total = 0ULL;
        blen = 0U;
    }

    void compress(const uint8_t* blk) {
        uint32_t x[16];
        for (int i = 0; i < 16; ++i) x[i] = le32_load(blk + 4 * i);
        uint32_t al = st[0], bl = st[1], cl = st[2], dl = st[3], el = st[4];
        uint32_t ar = st[0], br = st[1], cr = st[2], dr = st[3], er = st[4];
        for (int j = 0; j < 80; ++j) {
            uint32_t t = rotl32(al + rmd_f(j, bl, cl, dl) + x[RMD_RL[j]] + RMD_KL[j / 16], RMD_SL[j]) + el;
            al = el; el = dl; dl = rotl32(cl, 10); cl = bl; bl = t;
            t = rotl32(ar + rmd_f(79 - j, br, cr, dr) + x[RMD_RR[j]] + RMD_KR[j / 16], RMD_SR[j]) + er;
            ar = er; er = dr; dr = rotl32(cr, 10); cr = br; br = t;
        }
        const uint32_t t = st[1] + cl + dr;
        st[1] = st[2] + dl + er;
        st[2] = st[3] + el + ar;
        st[3] = st[4] + al + br;
        st[4] = st[0] + bl + cr;
        st[0] = t;
    }

    void update(const uint8_t* data, size_t len) {
        total += static_cast<uint64_t>(len);
        while (len > 0U) {
            size_t take = 64U - blen;
            if (take > len) take = len;
            std::memcpy(buf + blen, data, take);
            blen += take;
            data += take;
            len -= take;
            if (blen == 64U) {
                compress(buf);
                blen = 0U;
            }
        }
    }

    void finish(uint8_t out[20]) {
        const uint64_t bits = total * 8ULL;
        buf[blen++] = 0x80U;
        if (blen > 56U) {
            std::memset(buf + blen, 0, 64U - blen);
            compress(buf);
            blen = 0U;
        }
        std::memset(buf + blen, 0, 56U - blen);
        le64_store(buf + 56, bits);
        compress(buf);
        for (int i = 0; i < 5; ++i) le32_store(out + 4 * i, st[i]);
    }
};

void ripemd160(const uint8_t* in, size_t len, uint8_t out[20]) {
    Rmd160Ctx c;
    c.init();
    c.update(in, len);
    c.finish(out);
}

void hash160(const uint8_t* in, size_t len, uint8_t out[20]) {
    uint8_t h[32];
    sha256(in, len, h);
    ripemd160(h, 32U, out);
}

// ============================================================================
// 256-bit unsigned integers (4 x 64-bit little-endian limbs)
// ============================================================================
struct U256 {
    uint64_t v[4];
};

constexpr U256 U_ZERO = {{0ULL, 0ULL, 0ULL, 0ULL}};
constexpr U256 U_ONE = {{1ULL, 0ULL, 0ULL, 0ULL}};
constexpr U256 U_SEVEN = {{7ULL, 0ULL, 0ULL, 0ULL}};

inline uint64_t mul64(uint64_t a, uint64_t b, uint64_t& hi) {
#if defined(_MSC_VER) && defined(_M_X64)
    return _umul128(a, b, &hi);
#elif defined(__SIZEOF_INT128__)
    __extension__ typedef unsigned __int128 u128;
    const u128 r = static_cast<u128>(a) * static_cast<u128>(b);
    hi = static_cast<uint64_t>(r >> 64);
    return static_cast<uint64_t>(r);
#else
    const uint64_t a0 = a & 0xFFFFFFFFULL, a1 = a >> 32;
    const uint64_t b0 = b & 0xFFFFFFFFULL, b1 = b >> 32;
    const uint64_t p00 = a0 * b0, p01 = a0 * b1, p10 = a1 * b0, p11 = a1 * b1;
    const uint64_t mid = (p00 >> 32) + (p01 & 0xFFFFFFFFULL) + (p10 & 0xFFFFFFFFULL);
    hi = p11 + (p01 >> 32) + (p10 >> 32) + (mid >> 32);
    return (mid << 32) | (p00 & 0xFFFFFFFFULL);
#endif
}

inline uint64_t addc(uint64_t a, uint64_t b, uint64_t& carry) {
    const uint64_t s1 = a + carry;
    const uint64_t c1 = (s1 < carry) ? 1ULL : 0ULL;
    const uint64_t s2 = s1 + b;
    const uint64_t c2 = (s2 < b) ? 1ULL : 0ULL;
    carry = c1 | c2;
    return s2;
}

inline uint64_t subb(uint64_t a, uint64_t b, uint64_t& borrow) {
    const uint64_t d1 = a - b;
    const uint64_t b1 = (a < b) ? 1ULL : 0ULL;
    const uint64_t d2 = d1 - borrow;
    const uint64_t b2 = (d1 < borrow) ? 1ULL : 0ULL;
    borrow = b1 | b2;
    return d2;
}

inline bool u_is_zero(const U256& a) {
    return (a.v[0] | a.v[1] | a.v[2] | a.v[3]) == 0ULL;
}

inline int u_cmp(const U256& a, const U256& b) {
    for (int i = 3; i >= 0; --i) {
        if (a.v[i] > b.v[i]) return 1;
        if (a.v[i] < b.v[i]) return -1;
    }
    return 0;
}

inline uint64_t u_add(U256& r, const U256& a, const U256& b) {
    uint64_t carry = 0ULL;
    for (int i = 0; i < 4; ++i) r.v[i] = addc(a.v[i], b.v[i], carry);
    return carry;
}

inline uint64_t u_sub(U256& r, const U256& a, const U256& b) {
    uint64_t borrow = 0ULL;
    for (int i = 0; i < 4; ++i) r.v[i] = subb(a.v[i], b.v[i], borrow);
    return borrow;
}

void u_from_be(U256& r, const uint8_t* b) {
    for (int i = 0; i < 4; ++i) {
        uint64_t w = 0ULL;
        for (int j = 0; j < 8; ++j) w = (w << 8) | static_cast<uint64_t>(b[(3 - i) * 8 + j]);
        r.v[i] = w;
    }
}

void u_to_be(const U256& a, uint8_t* b) {
    for (int i = 0; i < 4; ++i) {
        for (int j = 0; j < 8; ++j) {
            b[(3 - i) * 8 + j] = static_cast<uint8_t>((a.v[i] >> (56 - 8 * j)) & 0xFFULL);
        }
    }
}

inline bool u_bit(const U256& a, int i) {
    return ((a.v[i / 64] >> (i % 64)) & 1ULL) != 0ULL;
}

// ============================================================================
// Generic pseudo-Mersenne modular arithmetic (2^256 - c) for p and n
// ============================================================================
struct Modulus {
    U256 m;
    uint64_t c[3];   // 2^256 mod m (little-endian limbs)
    int clen;
    U256 m_minus_2;
};

constexpr uint64_t ALL1 = 0xFFFFFFFFFFFFFFFFULL;

constexpr Modulus FP = {
    {{0xFFFFFFFEFFFFFC2FULL, ALL1, ALL1, ALL1}},
    {0x00000001000003D1ULL, 0ULL, 0ULL},
    1,
    {{0xFFFFFFFEFFFFFC2DULL, ALL1, ALL1, ALL1}}
};

constexpr Modulus FN = {
    {{0xBFD25E8CD0364141ULL, 0xBAAEDCE6AF48A03BULL, 0xFFFFFFFFFFFFFFFEULL, ALL1}},
    {0x402DA1732FC9BEBFULL, 0x4551231950B75FC4ULL, 0x0000000000000001ULL},
    3,
    {{0xBFD25E8CD036413FULL, 0xBAAEDCE6AF48A03BULL, 0xFFFFFFFFFFFFFFFEULL, ALL1}}
};

constexpr U256 N_HALF = {{0xDFE92F46681B20A0ULL, 0x5D576E7357A4501DULL, ALL1, 0x7FFFFFFFFFFFFFFFULL}};
constexpr U256 P_SQRT_EXP = {{0xFFFFFFFFBFFFFF0CULL, ALL1, ALL1, 0x3FFFFFFFFFFFFFFFULL}};  // (p + 1) / 4

void mul_256x256(const U256& a, const U256& b, uint64_t r[8]) {
    for (int i = 0; i < 8; ++i) r[i] = 0ULL;
    for (int i = 0; i < 4; ++i) {
        uint64_t carry = 0ULL;
        for (int j = 0; j < 4; ++j) {
            uint64_t hi = 0ULL;
            const uint64_t lo = mul64(a.v[i], b.v[j], hi);
            uint64_t t = r[i + j] + lo;
            uint64_t c = (t < lo) ? 1ULL : 0ULL;
            t += carry;
            c += (t < carry) ? 1ULL : 0ULL;
            r[i + j] = t;
            carry = hi + c;
        }
        r[i + 4] = carry;
    }
}

void mod_reduce512(const uint64_t in[8], const Modulus& M, U256& out) {
    uint64_t x[8];
    std::memcpy(x, in, sizeof(x));
    while ((x[4] | x[5] | x[6] | x[7]) != 0ULL) {
        uint64_t t[8] = {0ULL, 0ULL, 0ULL, 0ULL, 0ULL, 0ULL, 0ULL, 0ULL};
        for (int i = 0; i < 4; ++i) {
            uint64_t carry = 0ULL;
            for (int j = 0; j < M.clen; ++j) {
                uint64_t hi = 0ULL;
                const uint64_t lo = mul64(x[4 + i], M.c[j], hi);
                uint64_t s = t[i + j] + lo;
                uint64_t c = (s < lo) ? 1ULL : 0ULL;
                s += carry;
                c += (s < carry) ? 1ULL : 0ULL;
                t[i + j] = s;
                carry = hi + c;
            }
            t[i + M.clen] = carry;
        }
        uint64_t carry = 0ULL;
        for (int k = 0; k < 8; ++k) {
            const uint64_t lv = (k < 4) ? x[k] : 0ULL;
            t[k] = addc(t[k], lv, carry);
        }
        std::memcpy(x, t, sizeof(x));
    }
    U256 r = {{x[0], x[1], x[2], x[3]}};
    while (u_cmp(r, M.m) >= 0) u_sub(r, r, M.m);
    out = r;
}

inline void mod_mul(U256& r, const U256& a, const U256& b, const Modulus& M) {
    uint64_t wide[8];
    mul_256x256(a, b, wide);
    mod_reduce512(wide, M, r);
}

inline void mod_add(U256& r, const U256& a, const U256& b, const Modulus& M) {
    U256 s;
    const uint64_t carry = u_add(s, a, b);
    if (carry != 0ULL || u_cmp(s, M.m) >= 0) u_sub(s, s, M.m);
    r = s;
}

inline void mod_sub(U256& r, const U256& a, const U256& b, const Modulus& M) {
    U256 d;
    const uint64_t borrow = u_sub(d, a, b);
    if (borrow != 0ULL) u_add(d, d, M.m);
    r = d;
}

inline void mod_neg(U256& r, const U256& a, const Modulus& M) {
    if (u_is_zero(a)) {
        r = U_ZERO;
        return;
    }
    U256 d;
    u_sub(d, M.m, a);
    r = d;
}

inline void mod_reduce_once(U256& a, const Modulus& M) {
    if (u_cmp(a, M.m) >= 0) u_sub(a, a, M.m);
}

void mod_pow(U256& r, const U256& a, const U256& e, const Modulus& M) {
    U256 result = U_ONE;
    const U256 base = a;
    for (int i = 255; i >= 0; --i) {
        mod_mul(result, result, result, M);
        if (u_bit(e, i)) mod_mul(result, result, base, M);
    }
    r = result;
}

inline void mod_inv(U256& r, const U256& a, const Modulus& M) {
    mod_pow(r, a, M.m_minus_2, M);  // Fermat: a^(m-2) mod m (m prime)
}

// Field (mod p) shorthands
inline void fe_add(U256& r, const U256& a, const U256& b) { mod_add(r, a, b, FP); }
inline void fe_sub(U256& r, const U256& a, const U256& b) { mod_sub(r, a, b, FP); }
inline void fe_mul(U256& r, const U256& a, const U256& b) { mod_mul(r, a, b, FP); }
inline void fe_sqr(U256& r, const U256& a) { mod_mul(r, a, a, FP); }
inline void fe_neg(U256& r, const U256& a) { mod_neg(r, a, FP); }
inline void fe_inv(U256& r, const U256& a) { mod_inv(r, a, FP); }

bool fe_sqrt(U256& r, const U256& a) {
    U256 y;
    mod_pow(y, a, P_SQRT_EXP, FP);
    U256 y2;
    fe_sqr(y2, y);
    if (u_cmp(y2, a) != 0) return false;
    r = y;
    return true;
}

inline bool scalar_valid(const U256& k) {
    return !u_is_zero(k) && u_cmp(k, FN.m) < 0;
}

// ============================================================================
// secp256k1 group: Jacobian projective coordinates (X/Z^2, Y/Z^3), Z = 0 => infinity
// ============================================================================
struct Jac {
    U256 X, Y, Z;
};

struct Aff {
    U256 x, y;
    bool inf;
};

constexpr U256 GX = {{0x59F2815B16F81798ULL, 0x029BFCDB2DCE28D9ULL, 0x55A06295CE870B07ULL, 0x79BE667EF9DCBBACULL}};
constexpr U256 GY = {{0x9C47D08FFB10D4B8ULL, 0xFD17B448A6855419ULL, 0x5DA4FBFC0E1108A8ULL, 0x483ADA7726A3C465ULL}};

inline Jac jac_inf() {
    Jac r;
    r.X = U_ONE;
    r.Y = U_ONE;
    r.Z = U_ZERO;
    return r;
}

inline bool jac_is_inf(const Jac& p) { return u_is_zero(p.Z); }

inline Jac aff_to_jac(const Aff& a) {
    if (a.inf) return jac_inf();
    Jac r;
    r.X = a.x;
    r.Y = a.y;
    r.Z = U_ONE;
    return r;
}

inline Jac generator_jac() {
    Jac r;
    r.X = GX;
    r.Y = GY;
    r.Z = U_ONE;
    return r;
}

void jac_double(Jac& r, const Jac& p) {
    if (jac_is_inf(p) || u_is_zero(p.Y)) {
        r = jac_inf();
        return;
    }
    U256 A, B, C, D, E, F, t, X3, Y3, Z3;
    fe_sqr(A, p.X);
    fe_sqr(B, p.Y);
    fe_sqr(C, B);
    fe_add(t, p.X, B);
    fe_sqr(t, t);
    fe_sub(t, t, A);
    fe_sub(t, t, C);
    fe_add(D, t, t);           // D = 2((X+B)^2 - A - C) = 4XY^2
    fe_add(E, A, A);
    fe_add(E, E, A);           // E = 3X^2  (curve a = 0)
    fe_sqr(F, E);
    fe_add(t, D, D);
    fe_sub(X3, F, t);          // X3 = E^2 - 2D
    fe_sub(t, D, X3);
    fe_mul(Y3, E, t);
    U256 c8;
    fe_add(c8, C, C);
    fe_add(c8, c8, c8);
    fe_add(c8, c8, c8);
    fe_sub(Y3, Y3, c8);        // Y3 = E(D - X3) - 8Y^4
    fe_mul(Z3, p.Y, p.Z);
    fe_add(Z3, Z3, Z3);        // Z3 = 2YZ
    r.X = X3;
    r.Y = Y3;
    r.Z = Z3;
}

void jac_add(Jac& r, const Jac& p, const Jac& q) {
    if (jac_is_inf(p)) {
        r = q;
        return;
    }
    if (jac_is_inf(q)) {
        r = p;
        return;
    }
    U256 z1z1, z2z2, u1, u2, s1, s2, t;
    fe_sqr(z1z1, p.Z);
    fe_sqr(z2z2, q.Z);
    fe_mul(u1, p.X, z2z2);
    fe_mul(u2, q.X, z1z1);
    fe_mul(t, q.Z, z2z2);
    fe_mul(s1, p.Y, t);
    fe_mul(t, p.Z, z1z1);
    fe_mul(s2, q.Y, t);
    U256 H, R;
    fe_sub(H, u2, u1);
    fe_sub(R, s2, s1);
    if (u_is_zero(H)) {
        if (u_is_zero(R)) {
            jac_double(r, p);
        } else {
            r = jac_inf();
        }
        return;
    }
    U256 HH, HHH, V, X3, Y3, Z3;
    fe_sqr(HH, H);
    fe_mul(HHH, H, HH);
    fe_mul(V, u1, HH);
    fe_sqr(X3, R);
    fe_sub(X3, X3, HHH);
    fe_sub(X3, X3, V);
    fe_sub(X3, X3, V);         // X3 = R^2 - H^3 - 2 U1 H^2
    fe_sub(t, V, X3);
    fe_mul(Y3, R, t);
    fe_mul(t, s1, HHH);
    fe_sub(Y3, Y3, t);         // Y3 = R (U1 H^2 - X3) - S1 H^3
    fe_mul(Z3, p.Z, q.Z);
    fe_mul(Z3, Z3, H);         // Z3 = Z1 Z2 H
    r.X = X3;
    r.Y = Y3;
    r.Z = Z3;
}

void jac_to_aff(Aff& a, const Jac& p) {
    if (jac_is_inf(p)) {
        a.x = U_ZERO;
        a.y = U_ZERO;
        a.inf = true;
        return;
    }
    U256 zi, zi2, zi3;
    fe_inv(zi, p.Z);
    fe_sqr(zi2, zi);
    fe_mul(zi3, zi2, zi);
    fe_mul(a.x, p.X, zi2);
    fe_mul(a.y, p.Y, zi3);
    a.inf = false;
}

// 4-bit fixed-window variable-base scalar multiplication
void scalar_mul(Jac& r, const Jac& p, const U256& k) {
    Jac table[16];
    table[0] = jac_inf();
    table[1] = p;
    for (int i = 2; i < 16; ++i) jac_add(table[i], table[i - 1], p);
    Jac acc = jac_inf();
    for (int w = 63; w >= 0; --w) {
        for (int d = 0; d < 4; ++d) jac_double(acc, acc);
        const unsigned int nib = static_cast<unsigned int>((k.v[w / 16] >> ((w % 16) * 4)) & 0xFULL);
        if (nib != 0U) jac_add(acc, acc, table[nib]);
    }
    r = acc;
}

// Fixed-base comb table: t[w][j] = j * 16^w * G (64 windows x 16 entries)
struct GTable {
    Jac t[64][16];
};

const GTable* build_g_table() {
    GTable* tbl = new GTable();
    Jac base = generator_jac();
    for (int w = 0; w < 64; ++w) {
        tbl->t[w][0] = jac_inf();
        tbl->t[w][1] = base;
        for (int j = 2; j < 16; ++j) jac_add(tbl->t[w][j], tbl->t[w][j - 1], base);
        for (int d = 0; d < 4; ++d) jac_double(base, base);
    }
    return tbl;
}

const GTable& g_table() {
    static const GTable* const tbl = build_g_table();  // thread-safe magic static (C++11)
    return *tbl;
}

void scalar_mul_g(Jac& r, const U256& k) {
    const GTable& tbl = g_table();
    Jac acc = jac_inf();
    for (int w = 0; w < 64; ++w) {
        const unsigned int nib = static_cast<unsigned int>((k.v[w / 16] >> ((w % 16) * 4)) & 0xFULL);
        if (nib != 0U) jac_add(acc, acc, tbl.t[w][nib]);
    }
    r = acc;
}

bool on_curve(const U256& x, const U256& y) {
    U256 lhs, rhs;
    fe_sqr(lhs, y);
    fe_sqr(rhs, x);
    fe_mul(rhs, rhs, x);
    fe_add(rhs, rhs, U_SEVEN);
    return u_cmp(lhs, rhs) == 0;
}

// BIP-340 lift_x: unique point with even y for given x
bool lift_x(Aff& out, const U256& x) {
    if (u_cmp(x, FP.m) >= 0) return false;
    U256 c;
    fe_sqr(c, x);
    fe_mul(c, c, x);
    fe_add(c, c, U_SEVEN);
    U256 y;
    if (!fe_sqrt(y, c)) return false;
    if ((y.v[0] & 1ULL) != 0ULL) fe_neg(y, y);
    out.x = x;
    out.y = y;
    out.inf = false;
    return true;
}

bool parse_pubkey(Aff& out, const uint8_t* pk, int32_t len) {
    if (!pk) return false;
    if (len == 33 && (pk[0] == 0x02U || pk[0] == 0x03U)) {
        U256 x;
        u_from_be(x, pk + 1);
        if (!lift_x(out, x)) return false;
        if ((out.y.v[0] & 1ULL) != static_cast<uint64_t>(pk[0] & 1U)) fe_neg(out.y, out.y);
        return true;
    }
    if (len == 65 && pk[0] == 0x04U) {
        U256 x, y;
        u_from_be(x, pk + 1);
        u_from_be(y, pk + 33);
        if (u_cmp(x, FP.m) >= 0 || u_cmp(y, FP.m) >= 0) return false;
        if (!on_curve(x, y)) return false;
        out.x = x;
        out.y = y;
        out.inf = false;
        return true;
    }
    if (len == 32) {
        U256 x;
        u_from_be(x, pk);
        return lift_x(out, x);
    }
    return false;
}

void serialize_pubkey(const Aff& a, uint8_t* c33, uint8_t* u65, uint8_t* x32) {
    if (c33) {
        c33[0] = static_cast<uint8_t>((a.y.v[0] & 1ULL) != 0ULL ? 0x03U : 0x02U);
        u_to_be(a.x, c33 + 1);
    }
    if (u65) {
        u65[0] = 0x04U;
        u_to_be(a.x, u65 + 1);
        u_to_be(a.y, u65 + 33);
    }
    if (x32) u_to_be(a.x, x32);
}

bool derive_pubkey(const uint8_t sk[32], Aff& out) {
    U256 d;
    u_from_be(d, sk);
    if (!scalar_valid(d)) return false;
    Jac P;
    scalar_mul_g(P, d);
    jac_to_aff(out, P);
    return !out.inf;
}

// ============================================================================
// RFC 6979 deterministic ECDSA-secp256k1 (HMAC-SHA256), low-S, compact r||s
// ============================================================================
int32_t ecdsa_sign_impl(const uint8_t sk[32], const uint8_t h32[32], uint8_t sig[64]) {
    U256 d;
    u_from_be(d, sk);
    if (!scalar_valid(d)) return QS_ERR_INVALID_ARG;
    U256 z;
    u_from_be(z, h32);
    mod_reduce_once(z, FN);
    uint8_t h1[32];
    u_to_be(z, h1);  // bits2octets(h1)

    uint8_t V[32];
    uint8_t K[32];
    std::memset(V, 0x01, 32);
    std::memset(K, 0x00, 32);
    uint8_t buf[97];
    std::memcpy(buf, V, 32);
    buf[32] = 0x00U;
    std::memcpy(buf + 33, sk, 32);
    std::memcpy(buf + 65, h1, 32);
    hmac_sha256(K, 32U, buf, 97U, K);
    hmac_sha256(K, 32U, V, 32U, V);
    std::memcpy(buf, V, 32);
    buf[32] = 0x01U;
    hmac_sha256(K, 32U, buf, 97U, K);
    hmac_sha256(K, 32U, V, 32U, V);

    int32_t rc = QS_ERR_CRYPTO;
    for (int iter = 0; iter < 64; ++iter) {
        hmac_sha256(K, 32U, V, 32U, V);
        U256 k;
        u_from_be(k, V);
        if (scalar_valid(k)) {
            Jac Rj;
            scalar_mul_g(Rj, k);
            Aff Ra;
            jac_to_aff(Ra, Rj);
            U256 r = Ra.x;
            mod_reduce_once(r, FN);
            if (!u_is_zero(r)) {
                U256 kinv, rd, sum, s;
                mod_inv(kinv, k, FN);
                mod_mul(rd, r, d, FN);
                mod_add(sum, z, rd, FN);
                mod_mul(s, kinv, sum, FN);
                if (!u_is_zero(s)) {
                    if (u_cmp(s, N_HALF) > 0) mod_neg(s, s, FN);  // low-S canonicalization (BIP-62 / BIP-146)
                    u_to_be(r, sig);
                    u_to_be(s, sig + 32);
                    rc = QS_OK;
                    qshield_internal::ct_secure_zero(&k, sizeof(k));
                    qshield_internal::ct_secure_zero(&kinv, sizeof(kinv));
                    break;
                }
            }
        }
        uint8_t b2[33];
        std::memcpy(b2, V, 32);
        b2[32] = 0x00U;
        hmac_sha256(K, 32U, b2, 33U, K);
        hmac_sha256(K, 32U, V, 32U, V);
    }
    qshield_internal::ct_secure_zero(&d, sizeof(d));
    qshield_internal::ct_secure_zero(K, sizeof(K));
    qshield_internal::ct_secure_zero(V, sizeof(V));
    qshield_internal::ct_secure_zero(buf, sizeof(buf));
    return rc;
}

int32_t ecdsa_verify_aff(const Aff& Q, const uint8_t h32[32], const uint8_t sig[64]) {
    U256 r, s, z;
    u_from_be(r, sig);
    u_from_be(s, sig + 32);
    if (!scalar_valid(r) || !scalar_valid(s)) return 0;
    if (u_cmp(s, N_HALF) > 0) return 0;  // Bitcoin standardness: only low-S accepted
    u_from_be(z, h32);
    mod_reduce_once(z, FN);
    U256 w, u1, u2;
    mod_inv(w, s, FN);
    mod_mul(u1, z, w, FN);
    mod_mul(u2, r, w, FN);
    Jac A, B;
    scalar_mul_g(A, u1);
    scalar_mul(B, aff_to_jac(Q), u2);
    jac_add(A, A, B);
    if (jac_is_inf(A)) return 0;
    Aff Ra;
    jac_to_aff(Ra, A);
    U256 x = Ra.x;
    mod_reduce_once(x, FN);
    return u_cmp(x, r) == 0 ? 1 : 0;
}

int32_t der_encode_int(const uint8_t* x32, uint8_t* out) {
    int start = 0;
    while (start < 31 && x32[start] == 0U) ++start;
    const bool pad = (x32[start] & 0x80U) != 0U;
    const int len = (32 - start) + (pad ? 1 : 0);
    out[0] = 0x02U;
    out[1] = static_cast<uint8_t>(len);
    int pos = 2;
    if (pad) out[pos++] = 0x00U;
    std::memcpy(out + pos, x32 + start, static_cast<size_t>(32 - start));
    return 2 + len;
}

// ============================================================================
// BIP-340 Schnorr signatures (x-only keys)
// ============================================================================
int32_t schnorr_sign_impl(const uint8_t sk[32], const uint8_t msg[32], const uint8_t aux[32], uint8_t sig[64]) {
    U256 d0;
    u_from_be(d0, sk);
    if (!scalar_valid(d0)) return QS_ERR_INVALID_ARG;
    Jac Pj;
    scalar_mul_g(Pj, d0);
    Aff P;
    jac_to_aff(P, Pj);
    U256 d = d0;
    if ((P.y.v[0] & 1ULL) != 0ULL) mod_neg(d, d0, FN);

    uint8_t px[32];
    u_to_be(P.x, px);
    uint8_t dbytes[32];
    u_to_be(d, dbytes);
    uint8_t aux_h[32];
    tagged_hash("BIP0340/aux", aux, 32U, aux_h);
    uint8_t buf[96];
    for (int i = 0; i < 32; ++i) buf[i] = static_cast<uint8_t>(dbytes[i] ^ aux_h[i]);
    std::memcpy(buf + 32, px, 32);
    std::memcpy(buf + 64, msg, 32);
    uint8_t rand[32];
    tagged_hash("BIP0340/nonce", buf, 96U, rand);
    U256 k0;
    u_from_be(k0, rand);
    mod_reduce_once(k0, FN);
    if (u_is_zero(k0)) return QS_ERR_CRYPTO;
    Jac Rj;
    scalar_mul_g(Rj, k0);
    Aff R;
    jac_to_aff(R, Rj);
    U256 k = k0;
    if ((R.y.v[0] & 1ULL) != 0ULL) mod_neg(k, k0, FN);

    uint8_t rx[32];
    u_to_be(R.x, rx);
    std::memcpy(buf, rx, 32);
    std::memcpy(buf + 32, px, 32);
    std::memcpy(buf + 64, msg, 32);
    uint8_t eh[32];
    tagged_hash("BIP0340/challenge", buf, 96U, eh);
    U256 e;
    u_from_be(e, eh);
    mod_reduce_once(e, FN);
    U256 ed, s;
    mod_mul(ed, e, d, FN);
    mod_add(s, k, ed, FN);
    std::memcpy(sig, rx, 32);
    u_to_be(s, sig + 32);

    qshield_internal::ct_secure_zero(&d, sizeof(d));
    qshield_internal::ct_secure_zero(&d0, sizeof(d0));
    qshield_internal::ct_secure_zero(&k, sizeof(k));
    qshield_internal::ct_secure_zero(&k0, sizeof(k0));
    qshield_internal::ct_secure_zero(dbytes, sizeof(dbytes));
    qshield_internal::ct_secure_zero(buf, sizeof(buf));
    return QS_OK;
}

int32_t schnorr_verify_impl(const uint8_t pk[32], const uint8_t msg[32], const uint8_t sig[64]) {
    U256 px;
    u_from_be(px, pk);
    Aff P;
    if (!lift_x(P, px)) return 0;
    U256 r, s;
    u_from_be(r, sig);
    u_from_be(s, sig + 32);
    if (u_cmp(r, FP.m) >= 0 || u_cmp(s, FN.m) >= 0) return 0;
    uint8_t buf[96];
    std::memcpy(buf, sig, 32);
    std::memcpy(buf + 32, pk, 32);
    std::memcpy(buf + 64, msg, 32);
    uint8_t eh[32];
    tagged_hash("BIP0340/challenge", buf, 96U, eh);
    U256 e;
    u_from_be(e, eh);
    mod_reduce_once(e, FN);
    U256 neg_e;
    mod_neg(neg_e, e, FN);
    Jac sG, eP;
    scalar_mul_g(sG, s);
    scalar_mul(eP, aff_to_jac(P), neg_e);
    Jac Rj;
    jac_add(Rj, sG, eP);
    if (jac_is_inf(Rj)) return 0;
    Aff R;
    jac_to_aff(R, Rj);
    if ((R.y.v[0] & 1ULL) != 0ULL) return 0;
    return u_cmp(R.x, r) == 0 ? 1 : 0;
}

// ============================================================================
// BIP-360 / P2QRH hybrid witness (BIP-340 Schnorr + FIPS 204/205 PQC, SHA3-256 anchor)
// ============================================================================
constexpr char P2QRH_COMMIT_TAG[] = "QShield/P2QRH/v1/commit";
constexpr char P2QRH_ANCHOR_TAG[] = "QShield/P2QRH/v1/anchor";

bool pqc_is_mldsa(int32_t alg) { return alg == 44 || alg == 65 || alg == 87; }
bool pqc_is_slhdsa(int32_t alg) {
    return alg == QS_SLHDSA_SHAKE_128F || alg == QS_SLHDSA_SHAKE_128S || alg == QS_SLHDSA_SHAKE_256F;
}

bool pqc_sizes(int32_t alg, int32_t& pk, int32_t& sk, int32_t& sig) {
    if (pqc_is_mldsa(alg)) return qs_mldsa_sizes(alg, &pk, &sk, &sig) == QS_OK;
    if (pqc_is_slhdsa(alg)) return qs_slhdsa_sizes(alg, &pk, &sk, &sig) == QS_OK;
    return false;
}

void p2qrh_commit_impl(int32_t alg, const uint8_t* pqc_pk, int32_t pk_len, uint8_t out[32]) {
    const size_t tag_len = sizeof(P2QRH_COMMIT_TAG) - 1U;
    std::vector<uint8_t> buf(tag_len + 4U + static_cast<size_t>(pk_len));
    std::memcpy(buf.data(), P2QRH_COMMIT_TAG, tag_len);
    be32_store(buf.data() + tag_len, static_cast<uint32_t>(alg));
    if (pk_len > 0) std::memcpy(buf.data() + tag_len + 4U, pqc_pk, static_cast<size_t>(pk_len));
    qshield_internal::sha3_256(buf.data(), buf.size(), out);
}

void p2qrh_anchor_impl(const uint8_t sighash[32], const uint8_t xonly[32], const uint8_t commit[32], uint8_t out[32]) {
    const size_t tag_len = sizeof(P2QRH_ANCHOR_TAG) - 1U;
    uint8_t buf[128];
    std::memcpy(buf, P2QRH_ANCHOR_TAG, tag_len);
    std::memcpy(buf + tag_len, sighash, 32);
    std::memcpy(buf + tag_len + 32U, xonly, 32);
    std::memcpy(buf + tag_len + 64U, commit, 32);
    qshield_internal::sha3_256(buf, tag_len + 96U, out);
}

int32_t pqc_sign_impl(int32_t alg, const uint8_t* sk, int32_t sk_len, const uint8_t* msg, size_t msg_len,
                      uint8_t* sig, int32_t cap, int32_t* out_len) {
    if (pqc_is_mldsa(alg)) return qs_mldsa_sign(alg, sk, sk_len, msg, msg_len, nullptr, sig, cap, out_len);
    if (pqc_is_slhdsa(alg)) return qs_slhdsa_sign(alg, sk, sk_len, msg, msg_len, nullptr, 0, sig, cap, out_len);
    return QS_ERR_INVALID_ARG;
}

int32_t pqc_verify_impl(int32_t alg, const uint8_t* pk, int32_t pk_len, const uint8_t* msg, size_t msg_len,
                        const uint8_t* sig, int32_t sig_len) {
    if (pqc_is_mldsa(alg)) return qs_mldsa_verify(alg, pk, pk_len, msg, msg_len, sig, sig_len);
    if (pqc_is_slhdsa(alg)) return qs_slhdsa_verify(alg, pk, pk_len, msg, msg_len, sig, sig_len);
    return QS_ERR_INVALID_ARG;
}

int32_t hybrid_verify_impl(int32_t alg, const uint8_t xonly[32], const uint8_t* pqc_pk, int32_t pqc_pk_len,
                           const uint8_t commit[32], const uint8_t sighash[32], const uint8_t schnorr_sig[64],
                           const uint8_t* pqc_sig, int32_t pqc_sig_len,
                           int32_t& commit_ok, int32_t& classical_ok, int32_t& pqc_ok) {
    uint8_t commit_re[32];
    p2qrh_commit_impl(alg, pqc_pk, pqc_pk_len, commit_re);
    commit_ok = qshield_internal::ct_memcmp_eq(commit_re, commit, 32U) ? 1 : 0;
    uint8_t anchor[32];
    p2qrh_anchor_impl(sighash, xonly, commit, anchor);
    classical_ok = schnorr_verify_impl(xonly, anchor, schnorr_sig);
    pqc_ok = (pqc_verify_impl(alg, pqc_pk, pqc_pk_len, anchor, 32U, pqc_sig, pqc_sig_len) == 1) ? 1 : 0;
    return (commit_ok == 1 && classical_ok == 1 && pqc_ok == 1) ? 1 : 0;
}

// ============================================================================
// KAT self-test bookkeeping
// ============================================================================
struct KatSuite {
    std::string name;
    int total;
    int passed;
    std::string detail;

    void check(bool ok) {
        ++total;
        if (ok) ++passed;
    }
};

std::string json_escape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8U);
    for (char c : s) {
        if (c == '"' || c == '\\') {
            out.push_back('\\');
            out.push_back(c);
        } else if (static_cast<unsigned char>(c) < 0x20U) {
            out.push_back(' ');
        } else {
            out.push_back(c);
        }
    }
    return out;
}

bool point_eq_hex(const Jac& p, const char* xhex, const char* yhex) {
    Aff a;
    jac_to_aff(a, p);
    if (a.inf) return false;
    uint8_t xb[32];
    uint8_t yb[32];
    u_to_be(a.x, xb);
    u_to_be(a.y, yb);
    return bytes_eq_hex(xb, 32U, xhex) && bytes_eq_hex(yb, 32U, yhex);
}

void hash_text(const char* text, uint8_t out[32]) {
    sha256(reinterpret_cast<const uint8_t*>(text), std::strlen(text), out);
}

struct Bip340Vector {
    const char* sk;
    const char* pk;
    const char* aux;
    const char* msg;
    const char* sig;
    bool expect;
};

constexpr Bip340Vector BIP340_VECTORS[] = {
    {"0000000000000000000000000000000000000000000000000000000000000003",
     "F9308A019258C31049344F85F89D5229B531C845836F99B08601F113BCE036F9",
     "0000000000000000000000000000000000000000000000000000000000000000",
     "0000000000000000000000000000000000000000000000000000000000000000",
     "E907831F80848D1069A5371B402410364BDF1C5F8307B0084C55F1CE2DCA821525F66A4A85EA8B71E482A74F382D2CE5EBEEE8FDB2172F477DF4900D310536C0",
     true},
    {"B7E151628AED2A6ABF7158809CF4F3C762E7160F38B4DA56A784D9045190CFEF",
     "DFF1D77F2A671C5F36183726DB2341BE58FEAE1DA2DECED843240F7B502BA659",
     "0000000000000000000000000000000000000000000000000000000000000001",
     "243F6A8885A308D313198A2E03707344A4093822299F31D0082EFA98EC4E6C89",
     "6896BD60EEAE296DB48A229FF71DFE071BDE413E6D43F917DC8DCF8C78DE33418906D11AC976ABCCB20B091292BFF4EA897EFCB639EA871CFA95F6DE339E4B0A",
     true},
    {"C90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B14E5C9",
     "DD308AFEC5777E13121FA72B9CC1B7CC0139715309B086C960E18FD969774EB8",
     "C87AA53824B4D7AE2EB035A2B5BBBCCC080E76CDC6D1692C4B0B62D798E6D906",
     "7E2D58D8B3BCDF1ABADEC7829054F90DDA9805AAB56C77333024B9D0A508B75C",
     "5831AAEED7B44BB74E5EAB94BA9D4294C49BCF2A60728D8B4C200F50DD313C1BAB745879A5AD954A72C45A91C3A51D3C7ADEA98D82F8481E0E1E03674A6F3FB7",
     true},
    {"0B432B2677937381AEF05BB02A66ECD012773062CF3FA2549E44F58ED2401710",
     "25D1DFF95105F5253C4022F628A996AD3A0D95FBF21D468A1B33F8C160D8F517",
     "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF",
     "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF",
     "7EB0509757E246F19449885651611CB965ECC1A187DD51B64FDA1EDC9637D5EC97582B9CB13DB3933705B32BA982AF5AF25FD78881EBB32771FC5922EFC66EA3",
     true},
    {nullptr,
     "D69C3509BB99E412E68B0FE8544E72837DFA30746D8BE2AA65975F29D22DC7B9",
     nullptr,
     "4DF3C3F68FCC83B27E9D42C90431A72499F17875C81A599B566C9889B9696703",
     "00000000000000000000003B78CE563F89A0ED9414F5AA28AD0D96D6795F9C6376AFB1548AF603B3EB45C9F8207DEE1060CB71C04E80F593060B07D28308D7F4",
     true},
    {nullptr,
     "EEFDEA4CDB677750A420FEE807EACF21EB9898AE79B9768766E4FAA04A2D4A34",
     nullptr,
     "243F6A8885A308D313198A2E03707344A4093822299F31D0082EFA98EC4E6C89",
     "6CFF5C3BA86C69EA4B7376F31A9BCB4F74C1976089B2D9963DA2E5543E17776969E89B4C5564D00349106B8497785DD7D1D713A8AE82B32FA79D5F7FC407D39B",
     false},
    {nullptr,
     "DFF1D77F2A671C5F36183726DB2341BE58FEAE1DA2DECED843240F7B502BA659",
     nullptr,
     "243F6A8885A308D313198A2E03707344A4093822299F31D0082EFA98EC4E6C89",
     "FFF97BD5755EEEA420453A14355235D382F6472F8568A18B2F057A14602975563CC27944640AC607CD107AE10923D9EF7A73C643E166BE5EBEAFA34B1AC553E2",
     false},
};

struct EcdsaVector {
    const char* sk;
    const char* msg;
    const char* sig;
};

constexpr EcdsaVector ECDSA_VECTORS[] = {
    {"0000000000000000000000000000000000000000000000000000000000000001", "Satoshi Nakamoto",
     "934b1ea10a4b3c1757e2b0c017d0b6143ce3c9a7e6a4a49860d7a6ab210ee3d82442ce9d2b916064108014783e923ec36b49743e2ffa1c4496f01a512aafd9e5"},
    {"0000000000000000000000000000000000000000000000000000000000000001",
     "All those moments will be lost in time, like tears in rain. Time to die...",
     "8600dbd41e348fe5c9465ab92d23e3db8b98b873beecd930736488696438cb6b547fe64427496db33bf66019dacbf0039c04199abb0122918601db38a72cfc21"},
    {"fffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364140", "Satoshi Nakamoto",
     "fd567d121db66e382991534ada77a6bd3106f0a1098c231e47993447cd6af2d06b39cd0eb1bc8603e159ef5c20a5c8ad685a45b06ce9bebed3f153d10d93bed5"},
};

int32_t run_kat_suites(std::vector<KatSuite>& suites) {
    suites.clear();

    // 1. FIPS 180-4 SHA-256
    {
        KatSuite s{"FIPS 180-4 SHA-256", 0, 0, "NIST CSRC: empty, abc, 448-bit, 1,000,000 x 'a'"};
        uint8_t h[32];
        sha256(nullptr, 0U, h);
        s.check(bytes_eq_hex(h, 32U, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"));
        hash_text("abc", h);
        s.check(bytes_eq_hex(h, 32U, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"));
        hash_text("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", h);
        s.check(bytes_eq_hex(h, 32U, "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"));
        Sha256Ctx c;
        c.init();
        uint8_t chunk[1000];
        std::memset(chunk, 'a', sizeof(chunk));
        for (int i = 0; i < 1000; ++i) c.update(chunk, sizeof(chunk));
        c.finish(h);
        s.check(bytes_eq_hex(h, 32U, "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"));
        suites.push_back(s);
    }

    // 2. Bitcoin SHA256d (genesis block header)
    {
        KatSuite s{"Bitcoin SHA256d", 0, 0, "SHA256d('') and Genesis Block #0 header -> 000000000019d6..."};
        uint8_t h[32];
        sha256d(nullptr, 0U, h);
        s.check(bytes_eq_hex(h, 32U, "5df6e0e2761359d30a8275058e299fcc0381534545f55cf43e41983f5d4c9456"));
        uint8_t hdr[80];
        hex_decode("0100000000000000000000000000000000000000000000000000000000000000000000003ba3edfd7a7b12b27ac72c3e"
                   "67768f617fc81bc3888a51323a9fb8aa4b1e5e4a29ab5f49ffff001d1dac2b7c", hdr, 80U);
        sha256d(hdr, 80U, h);
        uint8_t rev[32];
        for (int i = 0; i < 32; ++i) rev[i] = h[31 - i];
        s.check(bytes_eq_hex(rev, 32U, "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f"));
        suites.push_back(s);
    }

    // 3. RIPEMD-160
    {
        KatSuite s{"ISO/IEC 10118-3 RIPEMD-160", 0, 0, "Bosselaers reference vectors: '', a, abc, a..z, 8x'1234567890'"};
        uint8_t h[20];
        ripemd160(nullptr, 0U, h);
        s.check(bytes_eq_hex(h, 20U, "9c1185a5c5e9fc54612808977ee8f548b2258d31"));
        ripemd160(reinterpret_cast<const uint8_t*>("a"), 1U, h);
        s.check(bytes_eq_hex(h, 20U, "0bdc9d2d256b3ee9daae347be6f4dc835a467ffe"));
        ripemd160(reinterpret_cast<const uint8_t*>("abc"), 3U, h);
        s.check(bytes_eq_hex(h, 20U, "8eb208f7e05d987a9b044a8e98c6b087f15a0bfc"));
        const char* az = "abcdefghijklmnopqrstuvwxyz";
        ripemd160(reinterpret_cast<const uint8_t*>(az), std::strlen(az), h);
        s.check(bytes_eq_hex(h, 20U, "f71c27109c692c1b56bbdceb5b9d2865b3708dbc"));
        std::string digits;
        for (int i = 0; i < 8; ++i) digits += "1234567890";
        ripemd160(reinterpret_cast<const uint8_t*>(digits.data()), digits.size(), h);
        s.check(bytes_eq_hex(h, 20U, "9b752e45573d4b39f4dbd3323cab82bf63326bfb"));
        suites.push_back(s);
    }

    // 4. HASH160 of generator public keys
    {
        KatSuite s{"Bitcoin HASH160", 0, 0, "HASH160(G compressed)=751e76e8... (bc1qw508d6...), HASH160(G uncompressed)=91b24bf9..."};
        uint8_t c33[33];
        uint8_t u65[65];
        Aff g{GX, GY, false};
        serialize_pubkey(g, c33, u65, nullptr);
        uint8_t h[20];
        hash160(c33, 33U, h);
        s.check(bytes_eq_hex(h, 20U, "751e76e8199196d454941c45d1b3a323f1433bd6"));
        hash160(u65, 65U, h);
        s.check(bytes_eq_hex(h, 20U, "91b24bf9f5288532960ac687abb035127b1d28a5"));
        suites.push_back(s);
    }

    // 5. secp256k1 group law
    {
        KatSuite s{"secp256k1 Group Law", 0, 0, "G on curve, 2G, 3G, G+2G=3G, (n-1)G=-G, nG=O (4x64 limbs, Jacobian)"};
        s.check(on_curve(GX, GY));
        Jac g2, g3, gsum;
        U256 two = {{2ULL, 0ULL, 0ULL, 0ULL}};
        U256 three = {{3ULL, 0ULL, 0ULL, 0ULL}};
        scalar_mul_g(g2, two);
        s.check(point_eq_hex(g2, "c6047f9441ed7d6d3045406e95c07cd85c778e4b8cef3ca7abac09b95c709ee5",
                             "1ae168fea63dc339a3c58419466ceaeef7f632653266d0e1236431a950cfe52a"));
        scalar_mul(g3, generator_jac(), three);
        s.check(point_eq_hex(g3, "f9308a019258c31049344f85f89d5229b531c845836f99b08601f113bce036f9",
                             "388f7b0f632de8140fe337e62a37f3566500a99934c2231b6cb9fd7584b8e672"));
        jac_add(gsum, generator_jac(), g2);
        s.check(point_eq_hex(gsum, "f9308a019258c31049344f85f89d5229b531c845836f99b08601f113bce036f9",
                             "388f7b0f632de8140fe337e62a37f3566500a99934c2231b6cb9fd7584b8e672"));
        U256 nm1;
        u_sub(nm1, FN.m, U_ONE);
        Jac gneg;
        scalar_mul(gneg, generator_jac(), nm1);
        Aff an;
        jac_to_aff(an, gneg);
        U256 negy;
        fe_neg(negy, GY);
        s.check(!an.inf && u_cmp(an.x, GX) == 0 && u_cmp(an.y, negy) == 0);
        Jac gn;
        jac_add(gn, gneg, generator_jac());
        s.check(jac_is_inf(gn));
        suites.push_back(s);
    }

    // 6. Public key serialization formats
    {
        KatSuite s{"secp256k1 Public Key Formats", 0, 0, "02/03 compressed (33B), 04 uncompressed (65B), BIP-340 x-only (32B)"};
        uint8_t sk1[32];
        std::memset(sk1, 0, 32);
        sk1[31] = 1U;
        Aff a;
        s.check(derive_pubkey(sk1, a));
        uint8_t c33[33];
        uint8_t u65[65];
        uint8_t x32[32];
        serialize_pubkey(a, c33, u65, x32);
        s.check(bytes_eq_hex(c33, 33U, "0279be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798"));
        s.check(bytes_eq_hex(u65, 65U,
                             "0479be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798"
                             "483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8"));
        Aff back;
        s.check(parse_pubkey(back, c33, 33) && u_cmp(back.y, GY) == 0);
        uint8_t sk3[32];
        std::memset(sk3, 0, 32);
        sk3[31] = 3U;
        Aff a3;
        derive_pubkey(sk3, a3);
        uint8_t c3[33];
        serialize_pubkey(a3, c3, nullptr, nullptr);
        s.check(bytes_eq_hex(c3, 33U, "02f9308a019258c31049344f85f89d5229b531c845836f99b08601f113bce036f9"));
        suites.push_back(s);
    }

    // 7. RFC 6979 ECDSA
    {
        KatSuite s{"RFC 6979 ECDSA-secp256k1", 0, 0, "deterministic k (HMAC-SHA256), low-S, verify + 1-bit tamper / high-S rejection"};
        for (const EcdsaVector& v : ECDSA_VECTORS) {
            uint8_t sk[32];
            hex_decode(v.sk, sk, 32U);
            uint8_t h[32];
            hash_text(v.msg, h);
            uint8_t sig[64];
            const bool signed_ok = ecdsa_sign_impl(sk, h, sig) == QS_OK;
            s.check(signed_ok && bytes_eq_hex(sig, 64U, v.sig));
            Aff Q;
            derive_pubkey(sk, Q);
            s.check(ecdsa_verify_aff(Q, h, sig) == 1);
            uint8_t bad[64];
            std::memcpy(bad, sig, 64);
            bad[40] ^= 0x01U;
            uint8_t badh[32];
            std::memcpy(badh, h, 32);
            badh[0] ^= 0x80U;
            s.check(ecdsa_verify_aff(Q, h, bad) == 0 && ecdsa_verify_aff(Q, badh, sig) == 0);
        }
        // High-S malleated twin must be rejected
        {
            uint8_t sk[32];
            hex_decode(ECDSA_VECTORS[0].sk, sk, 32U);
            uint8_t h[32];
            hash_text(ECDSA_VECTORS[0].msg, h);
            uint8_t sig[64];
            ecdsa_sign_impl(sk, h, sig);
            U256 sv;
            u_from_be(sv, sig + 32);
            mod_neg(sv, sv, FN);
            u_to_be(sv, sig + 32);
            Aff Q;
            derive_pubkey(sk, Q);
            s.check(ecdsa_verify_aff(Q, h, sig) == 0);
        }
        suites.push_back(s);
    }

    // 8. BIP-340 Schnorr official vectors
    {
        KatSuite s{"BIP-340 Schnorr", 0, 0, "official test-vectors.csv #0-#6 (sign, verify, invalid pubkey, odd R) + 1-bit tamper"};
        for (const Bip340Vector& v : BIP340_VECTORS) {
            uint8_t pk[32];
            uint8_t msg[32];
            uint8_t sig[64];
            hex_decode(v.pk, pk, 32U);
            hex_decode(v.msg, msg, 32U);
            hex_decode(v.sig, sig, 64U);
            if (v.sk != nullptr) {
                uint8_t sk[32];
                uint8_t aux[32];
                hex_decode(v.sk, sk, 32U);
                hex_decode(v.aux, aux, 32U);
                Aff a;
                derive_pubkey(sk, a);
                uint8_t x32[32];
                serialize_pubkey(a, nullptr, nullptr, x32);
                uint8_t out[64];
                const bool ok = schnorr_sign_impl(sk, msg, aux, out) == QS_OK;
                s.check(ok && std::memcmp(x32, pk, 32) == 0 && std::memcmp(out, sig, 64) == 0);
            }
            s.check((schnorr_verify_impl(pk, msg, sig) == 1) == v.expect);
        }
        {
            uint8_t pk[32];
            uint8_t msg[32];
            uint8_t sig[64];
            hex_decode(BIP340_VECTORS[1].pk, pk, 32U);
            hex_decode(BIP340_VECTORS[1].msg, msg, 32U);
            hex_decode(BIP340_VECTORS[1].sig, sig, 64U);
            sig[63] ^= 0x01U;
            s.check(schnorr_verify_impl(pk, msg, sig) == 0);
        }
        suites.push_back(s);
    }

    // 9. BIP-341 TapTweak
    {
        KatSuite s{"BIP-341 Taproot TapTweak", 0, 0, "wallet-test-vectors keyPath: d6889cb0... -> 53a1f6e4... (bc1p2wsldez5...)"};
        uint8_t ip[32];
        hex_decode("d6889cb081036e0faefa3a35157ad71086b123b2b144b649798b494c300a961d", ip, 32U);
        uint8_t th[32];
        tagged_hash("TapTweak", ip, 32U, th);
        U256 t;
        u_from_be(t, th);
        U256 ipx;
        u_from_be(ipx, ip);
        Aff P;
        bool ok = lift_x(P, ipx) && scalar_valid(t);
        if (ok) {
            Jac T, Q;
            scalar_mul_g(T, t);
            jac_add(Q, aff_to_jac(P), T);
            Aff qa;
            jac_to_aff(qa, Q);
            uint8_t qx[32];
            u_to_be(qa.x, qx);
            ok = bytes_eq_hex(qx, 32U, "53a1f6e454df1aa2776a2814a721372d6258050de330b3c6d10ee8f4e0dda343");
        }
        s.check(ok);
        suites.push_back(s);
    }

    // 10. BIP-360 / P2QRH hybrid Schnorr + ML-DSA-44
    {
        KatSuite s{"BIP-360 P2QRH Hybrid Witness", 0, 0, "BIP-340 Schnorr + FIPS 204 ML-DSA-44 + SHA3-256 anchor; tamper classical/PQC/sighash/commitment"};
        int32_t pk_b = 0, sk_b = 0, sig_b = 0;
        bool ok = pqc_sizes(44, pk_b, sk_b, sig_b);
        std::vector<uint8_t> pk(static_cast<size_t>(pk_b > 0 ? pk_b : 1));
        std::vector<uint8_t> sk(static_cast<size_t>(sk_b > 0 ? sk_b : 1));
        std::vector<uint8_t> psig(static_cast<size_t>(sig_b > 0 ? sig_b : 1));
        uint8_t seed[32];
        for (int i = 0; i < 32; ++i) seed[i] = static_cast<uint8_t>(0xA0 + i);
        ok = ok && qs_mldsa_keygen(44, seed, pk.data(), pk_b, sk.data(), sk_b) == QS_OK;
        uint8_t ecsk[32];
        hex_decode(BIP340_VECTORS[1].sk, ecsk, 32U);
        uint8_t sighash[32];
        sha256d(reinterpret_cast<const uint8_t*>("QShield P2QRH KAT sighash"), 25U, sighash);
        uint8_t aux[32];
        std::memset(aux, 0x5A, 32);
        uint8_t xonly[32], commit[32], anchor[32], ssig[64];
        int32_t psig_len = 0;
        ok = ok && qs_p2qrh_hybrid_sign(44, ecsk, sk.data(), sk_b, pk.data(), pk_b, sighash, aux,
                                        xonly, commit, anchor, ssig, psig.data(), sig_b, &psig_len) == QS_OK;
        int32_t c_ok = 0, cl_ok = 0, pq_ok = 0;
        s.check(ok && hybrid_verify_impl(44, xonly, pk.data(), pk_b, commit, sighash, ssig, psig.data(), psig_len,
                                         c_ok, cl_ok, pq_ok) == 1);
        uint8_t bad_ssig[64];
        std::memcpy(bad_ssig, ssig, 64);
        bad_ssig[5] ^= 0x01U;
        s.check(ok && hybrid_verify_impl(44, xonly, pk.data(), pk_b, commit, sighash, bad_ssig, psig.data(), psig_len,
                                         c_ok, cl_ok, pq_ok) == 0 && cl_ok == 0 && pq_ok == 1);
        std::vector<uint8_t> bad_psig = psig;
        bad_psig[100] ^= 0x01U;
        s.check(ok && hybrid_verify_impl(44, xonly, pk.data(), pk_b, commit, sighash, ssig, bad_psig.data(), psig_len,
                                         c_ok, cl_ok, pq_ok) == 0 && cl_ok == 1 && pq_ok == 0);
        uint8_t bad_sighash[32];
        std::memcpy(bad_sighash, sighash, 32);
        bad_sighash[31] ^= 0x01U;
        s.check(ok && hybrid_verify_impl(44, xonly, pk.data(), pk_b, commit, bad_sighash, ssig, psig.data(), psig_len,
                                         c_ok, cl_ok, pq_ok) == 0 && cl_ok == 0 && pq_ok == 0);
        uint8_t bad_commit[32];
        std::memcpy(bad_commit, commit, 32);
        bad_commit[0] ^= 0x01U;
        s.check(ok && hybrid_verify_impl(44, xonly, pk.data(), pk_b, bad_commit, sighash, ssig, psig.data(), psig_len,
                                         c_ok, cl_ok, pq_ok) == 0 && c_ok == 0);
        suites.push_back(s);
    }

    int32_t total = 0;
    for (const KatSuite& s : suites) total += s.total;
    return total;
}

double elapsed_us(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
}

}  // namespace

// ============================================================================
// Public C ABI — Engine 7
// ============================================================================
QS_API int32_t qs_sha256(const uint8_t* in, size_t in_len, uint8_t out32[32]) {
    if ((!in && in_len > 0U) || !out32) return QS_ERR_INVALID_ARG;
    sha256(in, in_len, out32);
    return QS_OK;
}

QS_API int32_t qs_sha256d(const uint8_t* in, size_t in_len, uint8_t out32[32]) {
    if ((!in && in_len > 0U) || !out32) return QS_ERR_INVALID_ARG;
    sha256d(in, in_len, out32);
    return QS_OK;
}

QS_API int32_t qs_ripemd160(const uint8_t* in, size_t in_len, uint8_t out20[20]) {
    if ((!in && in_len > 0U) || !out20) return QS_ERR_INVALID_ARG;
    ripemd160(in, in_len, out20);
    return QS_OK;
}

QS_API int32_t qs_hash160(const uint8_t* in, size_t in_len, uint8_t out20[20]) {
    if ((!in && in_len > 0U) || !out20) return QS_ERR_INVALID_ARG;
    hash160(in, in_len, out20);
    return QS_OK;
}

QS_API int32_t qs_bip340_tagged_hash(const char* tag, const uint8_t* msg, size_t msg_len, uint8_t out32[32]) {
    if (!tag || (!msg && msg_len > 0U) || !out32) return QS_ERR_INVALID_ARG;
    tagged_hash(tag, msg, msg_len, out32);
    return QS_OK;
}

QS_API int32_t qs_secp256k1_pubkey(
    const uint8_t seckey32[32],
    uint8_t out_compressed33[33],
    uint8_t out_uncompressed65[65],
    uint8_t out_xonly32[32]
) {
    if (!seckey32) return QS_ERR_INVALID_ARG;
    Aff a;
    if (!derive_pubkey(seckey32, a)) return QS_ERR_INVALID_ARG;
    serialize_pubkey(a, out_compressed33, out_uncompressed65, out_xonly32);
    return QS_OK;
}

QS_API int32_t qs_secp256k1_taproot_tweak(
    const uint8_t internal_xonly32[32],
    const uint8_t* merkle_root32_opt,
    uint8_t out_output_xonly32[32],
    int32_t* out_parity
) {
    if (!internal_xonly32 || !out_output_xonly32) return QS_ERR_INVALID_ARG;
    U256 px;
    u_from_be(px, internal_xonly32);
    Aff P;
    if (!lift_x(P, px)) return QS_ERR_INVALID_ARG;
    uint8_t msg[64];
    std::memcpy(msg, internal_xonly32, 32);
    size_t mlen = 32U;
    if (merkle_root32_opt) {
        std::memcpy(msg + 32, merkle_root32_opt, 32);
        mlen = 64U;
    }
    uint8_t th[32];
    tagged_hash("TapTweak", msg, mlen, th);
    U256 t;
    u_from_be(t, th);
    if (u_cmp(t, FN.m) >= 0) return QS_ERR_CRYPTO;
    Jac T, Q;
    scalar_mul_g(T, t);
    jac_add(Q, aff_to_jac(P), T);
    if (jac_is_inf(Q)) return QS_ERR_CRYPTO;
    Aff qa;
    jac_to_aff(qa, Q);
    u_to_be(qa.x, out_output_xonly32);
    if (out_parity) *out_parity = static_cast<int32_t>(qa.y.v[0] & 1ULL);
    return QS_OK;
}

QS_API int32_t qs_ecdsa_secp256k1_sign(const uint8_t seckey32[32], const uint8_t msghash32[32], uint8_t out_sig64[64]) {
    if (!seckey32 || !msghash32 || !out_sig64) return QS_ERR_INVALID_ARG;
    return ecdsa_sign_impl(seckey32, msghash32, out_sig64);
}

QS_API int32_t qs_ecdsa_secp256k1_verify(
    const uint8_t* pubkey, int32_t pubkey_len,
    const uint8_t msghash32[32],
    const uint8_t sig64[64]
) {
    if (!pubkey || !msghash32 || !sig64) return QS_ERR_INVALID_ARG;
    Aff Q;
    if (!parse_pubkey(Q, pubkey, pubkey_len)) return 0;
    return ecdsa_verify_aff(Q, msghash32, sig64);
}

QS_API int32_t qs_ecdsa_sig_to_der(const uint8_t sig64[64], uint8_t* out_der, int32_t der_cap, int32_t* out_der_len) {
    if (!sig64 || !out_der) return QS_ERR_INVALID_ARG;
    if (der_cap < 72) return QS_ERR_BUFFER_TOO_SMALL;
    uint8_t rbuf[33];
    uint8_t sbuf[33];
    const int32_t rl = der_encode_int(sig64, rbuf);
    const int32_t sl = der_encode_int(sig64 + 32, sbuf);
    out_der[0] = 0x30U;
    out_der[1] = static_cast<uint8_t>(rl + sl);
    std::memcpy(out_der + 2, rbuf, static_cast<size_t>(rl));
    std::memcpy(out_der + 2 + rl, sbuf, static_cast<size_t>(sl));
    if (out_der_len) *out_der_len = 2 + rl + sl;
    return QS_OK;
}

QS_API int32_t qs_bip340_schnorr_sign(
    const uint8_t seckey32[32],
    const uint8_t msg32[32],
    const uint8_t* aux32_opt,
    uint8_t out_sig64[64]
) {
    if (!seckey32 || !msg32 || !out_sig64) return QS_ERR_INVALID_ARG;
    uint8_t aux[32];
    if (aux32_opt) {
        std::memcpy(aux, aux32_opt, 32);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(aux, 32U);
        if (rc != QS_OK) return rc;
    }
    return schnorr_sign_impl(seckey32, msg32, aux, out_sig64);
}

QS_API int32_t qs_bip340_schnorr_verify(const uint8_t xonly32[32], const uint8_t msg32[32], const uint8_t sig64[64]) {
    if (!xonly32 || !msg32 || !sig64) return QS_ERR_INVALID_ARG;
    return schnorr_verify_impl(xonly32, msg32, sig64);
}

QS_API int32_t qs_p2qrh_pqc_sizes(int32_t pqc_alg, int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes) {
    int32_t pk = 0, sk = 0, sig = 0;
    if (!pqc_sizes(pqc_alg, pk, sk, sig)) return QS_ERR_INVALID_ARG;
    if (pk_bytes) *pk_bytes = pk;
    if (sk_bytes) *sk_bytes = sk;
    if (sig_bytes) *sig_bytes = sig;
    return QS_OK;
}

QS_API int32_t qs_p2qrh_commitment(int32_t pqc_alg, const uint8_t* pqc_pk, int32_t pqc_pk_len, uint8_t out32[32]) {
    int32_t pk = 0, sk = 0, sig = 0;
    if (!pqc_sizes(pqc_alg, pk, sk, sig) || !pqc_pk || !out32) return QS_ERR_INVALID_ARG;
    if (pqc_pk_len != pk) return QS_ERR_INVALID_ARG;
    p2qrh_commit_impl(pqc_alg, pqc_pk, pqc_pk_len, out32);
    return QS_OK;
}

QS_API int32_t qs_p2qrh_hybrid_sign(
    int32_t pqc_alg,
    const uint8_t seckey32[32],
    const uint8_t* pqc_sk, int32_t pqc_sk_len,
    const uint8_t* pqc_pk, int32_t pqc_pk_len,
    const uint8_t sighash32[32],
    const uint8_t* aux32_opt,
    uint8_t out_xonly32[32],
    uint8_t out_commit32[32],
    uint8_t out_anchor32[32],
    uint8_t out_schnorr_sig64[64],
    uint8_t* out_pqc_sig, int32_t pqc_sig_cap,
    int32_t* out_pqc_sig_len
) {
    int32_t pk_b = 0, sk_b = 0, sig_b = 0;
    if (!pqc_sizes(pqc_alg, pk_b, sk_b, sig_b)) return QS_ERR_INVALID_ARG;
    if (!seckey32 || !pqc_sk || !pqc_pk || !sighash32 || !out_xonly32 || !out_commit32 || !out_anchor32
        || !out_schnorr_sig64 || !out_pqc_sig) {
        return QS_ERR_INVALID_ARG;
    }
    if (pqc_sk_len != sk_b || pqc_pk_len != pk_b) return QS_ERR_INVALID_ARG;
    if (pqc_sig_cap < sig_b) return QS_ERR_BUFFER_TOO_SMALL;

    Aff P;
    if (!derive_pubkey(seckey32, P)) return QS_ERR_INVALID_ARG;
    serialize_pubkey(P, nullptr, nullptr, out_xonly32);
    p2qrh_commit_impl(pqc_alg, pqc_pk, pqc_pk_len, out_commit32);
    p2qrh_anchor_impl(sighash32, out_xonly32, out_commit32, out_anchor32);

    uint8_t aux[32];
    if (aux32_opt) {
        std::memcpy(aux, aux32_opt, 32);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(aux, 32U);
        if (rc != QS_OK) return rc;
    }
    int32_t rc = schnorr_sign_impl(seckey32, out_anchor32, aux, out_schnorr_sig64);
    if (rc != QS_OK) return rc;
    if (schnorr_verify_impl(out_xonly32, out_anchor32, out_schnorr_sig64) != 1) return QS_ERR_CRYPTO;

    int32_t sig_len = 0;
    rc = pqc_sign_impl(pqc_alg, pqc_sk, pqc_sk_len, out_anchor32, 32U, out_pqc_sig, pqc_sig_cap, &sig_len);
    if (rc != QS_OK) return rc;
    if (out_pqc_sig_len) *out_pqc_sig_len = sig_len;
    return QS_OK;
}

QS_API int32_t qs_p2qrh_hybrid_verify(
    int32_t pqc_alg,
    const uint8_t xonly32[32],
    const uint8_t* pqc_pk, int32_t pqc_pk_len,
    const uint8_t commit32[32],
    const uint8_t sighash32[32],
    const uint8_t schnorr_sig64[64],
    const uint8_t* pqc_sig, int32_t pqc_sig_len,
    int32_t* out_commit_ok,
    int32_t* out_classical_ok,
    int32_t* out_pqc_ok
) {
    int32_t pk_b = 0, sk_b = 0, sig_b = 0;
    if (!pqc_sizes(pqc_alg, pk_b, sk_b, sig_b)) return QS_ERR_INVALID_ARG;
    if (!xonly32 || !pqc_pk || !commit32 || !sighash32 || !schnorr_sig64 || !pqc_sig) return QS_ERR_INVALID_ARG;
    int32_t c_ok = 0, cl_ok = 0, pq_ok = 0;
    const int32_t valid = hybrid_verify_impl(pqc_alg, xonly32, pqc_pk, pqc_pk_len, commit32, sighash32,
                                             schnorr_sig64, pqc_sig, pqc_sig_len, c_ok, cl_ok, pq_ok);
    if (out_commit_ok) *out_commit_ok = c_ok;
    if (out_classical_ok) *out_classical_ok = cl_ok;
    if (out_pqc_ok) *out_pqc_ok = pq_ok;
    return valid;
}

QS_API int32_t qs_bitcoin_secp256k1_kat_selftest(
    int32_t* out_total,
    int32_t* out_passed,
    char* out_json, int32_t out_cap
) {
    std::vector<KatSuite> suites;
    const int32_t total = run_kat_suites(suites);
    int32_t passed = 0;
    for (const KatSuite& s : suites) passed += s.passed;
    if (out_total) *out_total = total;
    if (out_passed) *out_passed = passed;
    if (out_json && out_cap > 0) {
        std::string js = "{\"engine\":\"bitcoin_secp256k1_pqc\",\"total\":" + std::to_string(total)
                       + ",\"passed\":" + std::to_string(passed) + ",\"suites\":[";
        for (size_t i = 0; i < suites.size(); ++i) {
            const KatSuite& s = suites[i];
            if (i > 0U) js += ",";
            js += "{\"suite\":\"" + json_escape(s.name) + "\",\"total\":" + std::to_string(s.total)
                + ",\"passed\":" + std::to_string(s.passed)
                + ",\"ok\":" + (s.passed == s.total ? std::string("true") : std::string("false"))
                + ",\"detail\":\"" + json_escape(s.detail) + "\"}";
        }
        js += "]}";
        if (js.size() + 1U > static_cast<size_t>(out_cap)) return QS_ERR_BUFFER_TOO_SMALL;
        std::memcpy(out_json, js.c_str(), js.size() + 1U);
    }
    return passed == total ? QS_OK : QS_ERR_CRYPTO;
}

QS_API int32_t qs_bitcoin_batch_bench(
    int32_t iterations,
    int32_t num_threads,
    double* out_keygen_us,
    double* out_ecdsa_sign_us,
    double* out_ecdsa_verify_us,
    double* out_schnorr_sign_us,
    double* out_schnorr_verify_us,
    double* out_sha256d_mb_s,
    double* out_parallel_verify_ops_s,
    int32_t* out_valid_passed,
    int32_t* out_tamper_rejected
) {
    if (iterations <= 0 || iterations > 100000) return QS_ERR_INVALID_ARG;
    const int n = static_cast<int>(iterations);
    (void)g_table();  // warm fixed-base table outside the timed region

    std::vector<std::array<uint8_t, 32>> sks(static_cast<size_t>(n));
    std::vector<std::array<uint8_t, 32>> msgs(static_cast<size_t>(n));
    std::vector<std::array<uint8_t, 33>> pubs(static_cast<size_t>(n));
    std::vector<std::array<uint8_t, 32>> xonly(static_cast<size_t>(n));
    std::vector<std::array<uint8_t, 64>> esig(static_cast<size_t>(n));
    std::vector<std::array<uint8_t, 64>> ssig(static_cast<size_t>(n));
    for (int i = 0; i < n; ++i) {
        uint8_t seed[8];
        be64_store(seed, 0x5153424954434F49ULL ^ static_cast<uint64_t>(i));
        sha256(seed, 8U, sks[static_cast<size_t>(i)].data());
        sha256(sks[static_cast<size_t>(i)].data(), 32U, msgs[static_cast<size_t>(i)].data());
    }
    uint8_t aux[32];
    std::memset(aux, 0x11, 32);

    // Single-thread latency measurements
    auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < n; ++i) {
        Aff a;
        derive_pubkey(sks[static_cast<size_t>(i)].data(), a);
        serialize_pubkey(a, pubs[static_cast<size_t>(i)].data(), nullptr, xonly[static_cast<size_t>(i)].data());
    }
    const double keygen_us = elapsed_us(t0) / n;

    t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < n; ++i) {
        ecdsa_sign_impl(sks[static_cast<size_t>(i)].data(), msgs[static_cast<size_t>(i)].data(), esig[static_cast<size_t>(i)].data());
    }
    const double ecdsa_sign_us = elapsed_us(t0) / n;

    int32_t valid = 0;
    t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < n; ++i) {
        valid += qs_ecdsa_secp256k1_verify(pubs[static_cast<size_t>(i)].data(), 33,
                                           msgs[static_cast<size_t>(i)].data(), esig[static_cast<size_t>(i)].data()) == 1 ? 1 : 0;
    }
    const double ecdsa_verify_us = elapsed_us(t0) / n;

    t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < n; ++i) {
        schnorr_sign_impl(sks[static_cast<size_t>(i)].data(), msgs[static_cast<size_t>(i)].data(), aux, ssig[static_cast<size_t>(i)].data());
    }
    const double schnorr_sign_us = elapsed_us(t0) / n;

    t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < n; ++i) {
        valid += schnorr_verify_impl(xonly[static_cast<size_t>(i)].data(), msgs[static_cast<size_t>(i)].data(),
                                     ssig[static_cast<size_t>(i)].data()) == 1 ? 1 : 0;
    }
    const double schnorr_verify_us = elapsed_us(t0) / n;

    // OpenMP parallel batch verification with 1-bit tamper rejection
    int threads = num_threads > 0 ? static_cast<int>(num_threads) : 1;
#ifdef _OPENMP
    if (num_threads <= 0) threads = omp_get_max_threads();
#endif
    int32_t tamper_rejected = 0;
    t0 = std::chrono::steady_clock::now();
#ifdef _OPENMP
#pragma omp parallel for num_threads(threads) reduction(+ : tamper_rejected) schedule(static)
#endif
    for (int i = 0; i < n; ++i) {
        uint8_t bad[64];
        std::memcpy(bad, ssig[static_cast<size_t>(i)].data(), 64);
        bad[i % 64] ^= static_cast<uint8_t>(1U << (i % 8));
        const int ok_good = schnorr_verify_impl(xonly[static_cast<size_t>(i)].data(), msgs[static_cast<size_t>(i)].data(),
                                                ssig[static_cast<size_t>(i)].data());
        const int ok_bad = schnorr_verify_impl(xonly[static_cast<size_t>(i)].data(), msgs[static_cast<size_t>(i)].data(), bad);
        if (ok_good == 1 && ok_bad == 0) tamper_rejected += 1;
    }
    const double par_us = elapsed_us(t0);
    const double par_ops = (2.0 * n) / (par_us > 0.0 ? par_us * 1e-6 : 1e-9);
    (void)threads;

    // SHA256d throughput over a 1 MiB buffer
    std::vector<uint8_t> blob(1U << 20U);
    for (size_t i = 0; i < blob.size(); ++i) blob[i] = static_cast<uint8_t>(i * 131U + 7U);
    uint8_t dig[32];
    t0 = std::chrono::steady_clock::now();
    const int reps = 8;
    for (int r = 0; r < reps; ++r) {
        blob[0] = static_cast<uint8_t>(r);
        sha256d(blob.data(), blob.size(), dig);
    }
    const double sha_us = elapsed_us(t0);
    const double mb_s = (static_cast<double>(reps) * static_cast<double>(blob.size()) / (1024.0 * 1024.0))
                      / (sha_us > 0.0 ? sha_us * 1e-6 : 1e-9);

    if (out_keygen_us) *out_keygen_us = keygen_us;
    if (out_ecdsa_sign_us) *out_ecdsa_sign_us = ecdsa_sign_us;
    if (out_ecdsa_verify_us) *out_ecdsa_verify_us = ecdsa_verify_us;
    if (out_schnorr_sign_us) *out_schnorr_sign_us = schnorr_sign_us;
    if (out_schnorr_verify_us) *out_schnorr_verify_us = schnorr_verify_us;
    if (out_sha256d_mb_s) *out_sha256d_mb_s = mb_s;
    if (out_parallel_verify_ops_s) *out_parallel_verify_ops_s = par_ops;
    if (out_valid_passed) *out_valid_passed = valid;
    if (out_tamper_rejected) *out_tamper_rejected = tamper_rejected;
    return (valid == 2 * iterations && tamper_rejected == iterations) ? QS_OK : QS_ERR_CRYPTO;
}
