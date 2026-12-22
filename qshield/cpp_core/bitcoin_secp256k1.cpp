// QShield native core, part 7: Bitcoin primitives.
// - SHA-256 / SHA256d (FIPS 180-4, shared implementation), RIPEMD-160, HASH160
// - secp256k1 (4 x 64-bit limbs, Jacobian coordinates), key formats
// - ECDSA with deterministic nonces (RFC 6979, HMAC-SHA256), low-S, strict DER (BIP-66)
// - Schnorr signatures (BIP-340) for messages of any length
// - Taproot tweak (BIP-341) and script-tree hashes; P2MR control-block check
//   (BIP-360, draft 0.13.0: witness version 2, no key path)
// - A dual-witness experiment of this project (Schnorr AND ML-DSA/SLH-DSA)
//
// NOT constant time: scalar multiplication and modular inversion take
// secret-dependent time. Fine for tests and teaching; never use these
// functions for keys that guard real money.

#include "qshield_export.h"

#include <array>
#include <cstring>
#include <vector>

#if defined(_MSC_VER) && defined(_M_X64)
#include <intrin.h>
#pragma intrinsic(_umul128)
#endif

namespace {

inline void be32_store(uint8_t* p, uint32_t v) {
    p[0] = static_cast<uint8_t>((v >> 24) & 0xFFU);
    p[1] = static_cast<uint8_t>((v >> 16) & 0xFFU);
    p[2] = static_cast<uint8_t>((v >> 8) & 0xFFU);
    p[3] = static_cast<uint8_t>(v & 0xFFU);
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
    for (int i = 0; i < 8; ++i) p[i] = static_cast<uint8_t>((v >> (8 * i)) & 0xFFU);
}

inline uint32_t rotl32(uint32_t x, unsigned int n) { return (x << n) | (x >> (32U - n)); }

void sha256(const uint8_t* in, size_t len, uint8_t out[32]) { qshield_internal::sha256(in, len, out); }

void sha256d(const uint8_t* in, size_t len, uint8_t out[32]) {
    uint8_t first[32];
    sha256(in, len, first);
    sha256(first, 32U, out);
}

// BIP-340 tagged hash: SHA256(SHA256(tag) || SHA256(tag) || m1 || m2)
void tagged_hash3(const char* tag, const uint8_t* m1, size_t l1, const uint8_t* m2, size_t l2, uint8_t out[32]) {
    uint8_t th[32];
    sha256(reinterpret_cast<const uint8_t*>(tag), std::strlen(tag), th);
    qshield_internal::Sha256 c;
    c.init();
    c.update(th, 32U);
    c.update(th, 32U);
    if (l1) c.update(m1, l1);
    if (l2) c.update(m2, l2);
    c.finish(out, 32);
}

void tagged_hash(const char* tag, const uint8_t* msg, size_t len, uint8_t out[32]) {
    tagged_hash3(tag, msg, len, nullptr, 0, out);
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
    qshield_internal::hmac_sha256(K, 32U, buf, 97U, K);
    qshield_internal::hmac_sha256(K, 32U, V, 32U, V);
    std::memcpy(buf, V, 32);
    buf[32] = 0x01U;
    qshield_internal::hmac_sha256(K, 32U, buf, 97U, K);
    qshield_internal::hmac_sha256(K, 32U, V, 32U, V);

    int32_t rc = QS_ERR_CRYPTO;
    for (int iter = 0; iter < 64; ++iter) {
        qshield_internal::hmac_sha256(K, 32U, V, 32U, V);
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
        qshield_internal::hmac_sha256(K, 32U, b2, 33U, K);
        qshield_internal::hmac_sha256(K, 32U, V, 32U, V);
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
int32_t schnorr_sign_impl(const uint8_t sk[32], const uint8_t* msg, size_t msg_len, const uint8_t aux[32], uint8_t sig[64]) {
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
    uint8_t buf[64];
    for (int i = 0; i < 32; ++i) buf[i] = static_cast<uint8_t>(dbytes[i] ^ aux_h[i]);
    std::memcpy(buf + 32, px, 32);
    uint8_t rand[32];
    tagged_hash3("BIP0340/nonce", buf, 64U, msg, msg_len, rand);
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
    uint8_t eh[32];
    tagged_hash3("BIP0340/challenge", buf, 64U, msg, msg_len, eh);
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
    qshield_internal::ct_secure_zero(rand, sizeof(rand));
    return QS_OK;
}

int32_t schnorr_verify_impl(const uint8_t pk[32], const uint8_t* msg, size_t msg_len, const uint8_t sig[64]) {
    U256 px;
    u_from_be(px, pk);
    Aff P;
    if (!lift_x(P, px)) return 0;
    U256 r, s;
    u_from_be(r, sig);
    u_from_be(s, sig + 32);
    if (u_cmp(r, FP.m) >= 0 || u_cmp(s, FN.m) >= 0) return 0;
    uint8_t buf[64];
    std::memcpy(buf, sig, 32);
    std::memcpy(buf + 32, pk, 32);
    uint8_t eh[32];
    tagged_hash3("BIP0340/challenge", buf, 64U, msg, msg_len, eh);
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
// Strict DER signatures (BIP-66 IsValidSignatureEncoding, without sighash byte)
// ============================================================================
bool der_parse_strict(const uint8_t* sig, size_t len, uint8_t out_rs[64]) {
    // 0x30 [total-len] 0x02 [R-len] [R] 0x02 [S-len] [S]
    if (len < 8 || len > 72) return false;
    if (sig[0] != 0x30) return false;
    if (sig[1] != len - 2) return false;
    const size_t len_r = sig[3];
    if (5 + len_r >= len) return false;
    const size_t len_s = sig[5 + len_r];
    if (len_r + len_s + 6 != len) return false;
    if (sig[2] != 0x02) return false;
    if (len_r == 0) return false;
    if (sig[4] & 0x80) return false;                               // negative R
    if (len_r > 1 && sig[4] == 0x00 && !(sig[5] & 0x80)) return false;  // padded R
    if (sig[len_r + 4] != 0x02) return false;
    if (len_s == 0) return false;
    if (sig[len_r + 6] & 0x80) return false;                       // negative S
    if (len_s > 1 && sig[len_r + 6] == 0x00 && !(sig[len_r + 7] & 0x80)) return false;  // padded S
    // Values must fit in 32 bytes (a leading 0x00 is allowed for the sign bit).
    const uint8_t* r = sig + 4;
    size_t rl = len_r;
    if (rl == 33) { if (r[0] != 0) return false; ++r; --rl; }
    const uint8_t* s = sig + 6 + len_r;
    size_t sl = len_s;
    if (sl == 33) { if (s[0] != 0) return false; ++s; --sl; }
    if (rl > 32 || sl > 32) return false;
    std::memset(out_rs, 0, 64);
    std::memcpy(out_rs + (32 - rl), r, rl);
    std::memcpy(out_rs + 32 + (32 - sl), s, sl);
    return true;
}

// ============================================================================
// Script trees: BIP-341 tagged hashes, BIP-360 P2MR control blocks
// ============================================================================
size_t compact_size(uint64_t n, uint8_t out[9]) {
    if (n < 0xfd) { out[0] = static_cast<uint8_t>(n); return 1; }
    if (n <= 0xffff) { out[0] = 0xfd; out[1] = static_cast<uint8_t>(n); out[2] = static_cast<uint8_t>(n >> 8); return 3; }
    if (n <= 0xffffffffULL) {
        out[0] = 0xfe;
        for (int i = 0; i < 4; ++i) out[1 + i] = static_cast<uint8_t>(n >> (8 * i));
        return 5;
    }
    out[0] = 0xff;
    for (int i = 0; i < 8; ++i) out[1 + i] = static_cast<uint8_t>(n >> (8 * i));
    return 9;
}

void tapleaf(uint8_t leaf_version, const uint8_t* script, size_t len, uint8_t out[32]) {
    uint8_t prefix[10];
    prefix[0] = leaf_version;
    const size_t cs = compact_size(len, prefix + 1);
    uint8_t th[32];
    sha256(reinterpret_cast<const uint8_t*>("TapLeaf"), 7, th);
    qshield_internal::Sha256 c;
    c.init();
    c.update(th, 32);
    c.update(th, 32);
    c.update(prefix, 1 + cs);
    if (len) c.update(script, len);
    c.finish(out, 32);
}

void tapbranch(const uint8_t a[32], const uint8_t b[32], uint8_t out[32]) {
    // Lexicographic order, as in BIP-341.
    const bool a_first = std::memcmp(a, b, 32) < 0;
    uint8_t buf[64];
    std::memcpy(buf, a_first ? a : b, 32);
    std::memcpy(buf + 32, a_first ? b : a, 32);
    tagged_hash("TapBranch", buf, 64, out);
}

// ============================================================================
// Dual witness (this project's experiment, not a BIP)
// commitment = SHA3-256(tag || alg || x-only Schnorr key || post-quantum key)
// anchor     = SHA3-256(tag || sighash || x-only key || commitment)
// Both signatures sign the anchor, so neither key can be swapped out.
// ============================================================================
constexpr char DUAL_COMMIT_TAG[] = "QShield/dual-witness/v2/commit";
constexpr char DUAL_ANCHOR_TAG[] = "QShield/dual-witness/v2/anchor";

bool pqc_is_mldsa(int32_t alg) { return alg == 44 || alg == 65 || alg == 87; }

bool pqc_sizes(int32_t alg, int32_t& pk, int32_t& sk, int32_t& sig) {
    if (pqc_is_mldsa(alg)) return qs_mldsa_sizes(alg, &pk, &sk, &sig) == QS_OK;
    return qs_slhdsa_sizes(alg, &pk, &sk, &sig) == QS_OK;
}

void dual_commit_impl(int32_t alg, const uint8_t xonly[32], const uint8_t* pqc_pk, int32_t pk_len, uint8_t out[32]) {
    const size_t tag_len = sizeof(DUAL_COMMIT_TAG) - 1U;
    std::vector<uint8_t> buf(tag_len + 4U + 32U + static_cast<size_t>(pk_len));
    std::memcpy(buf.data(), DUAL_COMMIT_TAG, tag_len);
    be32_store(buf.data() + tag_len, static_cast<uint32_t>(alg));
    std::memcpy(buf.data() + tag_len + 4U, xonly, 32);
    if (pk_len > 0) std::memcpy(buf.data() + tag_len + 36U, pqc_pk, static_cast<size_t>(pk_len));
    qshield_internal::sha3_256(buf.data(), buf.size(), out);
}

void dual_anchor_impl(const uint8_t sighash[32], const uint8_t xonly[32], const uint8_t commit[32], uint8_t out[32]) {
    const size_t tag_len = sizeof(DUAL_ANCHOR_TAG) - 1U;
    uint8_t buf[160];
    std::memcpy(buf, DUAL_ANCHOR_TAG, tag_len);
    std::memcpy(buf + tag_len, sighash, 32);
    std::memcpy(buf + tag_len + 32U, xonly, 32);
    std::memcpy(buf + tag_len + 64U, commit, 32);
    qshield_internal::sha3_256(buf, tag_len + 96U, out);
}

int32_t pqc_sign_impl(int32_t alg, const uint8_t* sk, int32_t sk_len, const uint8_t* msg, size_t msg_len,
                      uint8_t* sig, int32_t cap, int32_t* out_len) {
    if (pqc_is_mldsa(alg)) return qs_mldsa_sign(alg, sk, sk_len, msg, msg_len, nullptr, sig, cap, out_len);
    return qs_slhdsa_sign(alg, sk, sk_len, msg, msg_len, nullptr, 0, sig, cap, out_len);
}

int32_t pqc_verify_impl(int32_t alg, const uint8_t* pk, int32_t pk_len, const uint8_t* msg, size_t msg_len,
                        const uint8_t* sig, int32_t sig_len) {
    if (pqc_is_mldsa(alg)) return qs_mldsa_verify(alg, pk, pk_len, msg, msg_len, sig, sig_len);
    return qs_slhdsa_verify(alg, pk, pk_len, msg, msg_len, sig, sig_len);
}

}  // namespace

// ============================================================================
// Exports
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

QS_API int32_t qs_secp256k1_pubkey(const uint8_t seckey32[32], uint8_t out_compressed33[33], uint8_t out_uncompressed65[65], uint8_t out_xonly32[32]) {
    if (!seckey32) return QS_ERR_INVALID_ARG;
    Aff a;
    if (!derive_pubkey(seckey32, a)) return QS_ERR_INVALID_KEY;
    serialize_pubkey(a, out_compressed33, out_uncompressed65, out_xonly32);
    return QS_OK;
}

QS_API int32_t qs_secp256k1_taproot_tweak(const uint8_t internal_xonly32[32], const uint8_t* merkle_root32_opt,
                                          uint8_t out_output_xonly32[32], int32_t* out_parity) {
    if (!internal_xonly32 || !out_output_xonly32) return QS_ERR_INVALID_ARG;
    U256 px;
    u_from_be(px, internal_xonly32);
    Aff P;
    if (!lift_x(P, px)) return QS_ERR_INVALID_KEY;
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

QS_API int32_t qs_ecdsa_secp256k1_verify(const uint8_t* pubkey, int32_t pubkey_len, const uint8_t msghash32[32], const uint8_t sig64[64]) {
    if (!pubkey || !msghash32 || !sig64) return QS_ERR_INVALID_ARG;
    Aff Q;
    if (!parse_pubkey(Q, pubkey, pubkey_len)) return 0;
    return ecdsa_verify_aff(Q, msghash32, sig64);
}

QS_API int32_t qs_ecdsa_secp256k1_verify_der(const uint8_t* pubkey, int32_t pubkey_len, const uint8_t msghash32[32],
                                             const uint8_t* der, int32_t der_len) {
    if (!pubkey || !msghash32 || (!der && der_len > 0) || der_len < 0) return QS_ERR_INVALID_ARG;
    uint8_t rs[64];
    if (!der_parse_strict(der, static_cast<size_t>(der_len), rs)) return 0;
    Aff Q;
    if (!parse_pubkey(Q, pubkey, pubkey_len)) return 0;
    return ecdsa_verify_aff(Q, msghash32, rs);
}

QS_API int32_t qs_ecdsa_sig_to_der(const uint8_t sig64[64], uint8_t* out_der, int32_t der_cap, int32_t* out_der_len) {
    if (!sig64 || !out_der) return QS_ERR_INVALID_ARG;
    if (der_cap < 72) return QS_ERR_BUFFER_TOO_SMALL;
    uint8_t rbuf[35];  // 0x02, length, optional 0x00, up to 32 bytes
    uint8_t sbuf[35];
    const int32_t rl = der_encode_int(sig64, rbuf);
    const int32_t sl = der_encode_int(sig64 + 32, sbuf);
    out_der[0] = 0x30U;
    out_der[1] = static_cast<uint8_t>(rl + sl);
    std::memcpy(out_der + 2, rbuf, static_cast<size_t>(rl));
    std::memcpy(out_der + 2 + rl, sbuf, static_cast<size_t>(sl));
    if (out_der_len) *out_der_len = 2 + rl + sl;
    return QS_OK;
}

QS_API int32_t qs_bip340_schnorr_sign(const uint8_t seckey32[32], const uint8_t msg32[32], const uint8_t* aux32_opt, uint8_t out_sig64[64]) {
    if (!seckey32 || !msg32 || !out_sig64) return QS_ERR_INVALID_ARG;
    uint8_t aux[32];
    if (aux32_opt) {
        std::memcpy(aux, aux32_opt, 32);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(aux, 32U);
        if (rc != QS_OK) return rc;
    }
    return schnorr_sign_impl(seckey32, msg32, 32U, aux, out_sig64);
}

QS_API int32_t qs_bip340_schnorr_verify(const uint8_t xonly32[32], const uint8_t msg32[32], const uint8_t sig64[64]) {
    if (!xonly32 || !msg32 || !sig64) return QS_ERR_INVALID_ARG;
    return schnorr_verify_impl(xonly32, msg32, 32U, sig64);
}

QS_API int32_t qs_bip340_sign_msg(const uint8_t seckey32[32], const uint8_t* msg, size_t msg_len, const uint8_t aux32[32], uint8_t out_sig64[64]) {
    if (!seckey32 || (!msg && msg_len) || !aux32 || !out_sig64) return QS_ERR_INVALID_ARG;
    return schnorr_sign_impl(seckey32, msg, msg_len, aux32, out_sig64);
}

QS_API int32_t qs_bip340_verify_msg(const uint8_t xonly32[32], const uint8_t* msg, size_t msg_len, const uint8_t sig64[64]) {
    if (!xonly32 || (!msg && msg_len) || !sig64) return QS_ERR_INVALID_ARG;
    return schnorr_verify_impl(xonly32, msg, msg_len, sig64);
}

QS_API int32_t qs_tapleaf_hash(int32_t leaf_version, const uint8_t* script, size_t script_len, uint8_t out32[32]) {
    if (leaf_version < 0 || leaf_version > 0xff || (!script && script_len) || !out32) return QS_ERR_INVALID_ARG;
    tapleaf(static_cast<uint8_t>(leaf_version), script, script_len, out32);
    return QS_OK;
}

QS_API int32_t qs_tapbranch_hash(const uint8_t a32[32], const uint8_t b32[32], uint8_t out32[32]) {
    if (!a32 || !b32 || !out32) return QS_ERR_INVALID_ARG;
    tapbranch(a32, b32, out32);
    return QS_OK;
}

QS_API int32_t qs_p2mr_root_from_control(const uint8_t* script, size_t script_len, const uint8_t* control, size_t control_len, uint8_t out_root32[32]) {
    if ((!script && script_len) || !control || !out_root32) return QS_ERR_INVALID_ARG;
    // BIP-360: control block length 1 + 32m, 0 <= m <= 128; the lowest bit of c[0] must be 1.
    if (control_len < 1 || (control_len - 1) % 32 != 0 || (control_len - 1) / 32 > 128) return QS_ERR_INVALID_ARG;
    if ((control[0] & 1U) == 0U) return QS_ERR_INVALID_ARG;
    uint8_t k[32];
    tapleaf(static_cast<uint8_t>(control[0] & 0xfeU), script, script_len, k);
    const size_t m = (control_len - 1) / 32;
    for (size_t j = 0; j < m; ++j) {
        uint8_t next[32];
        tapbranch(k, control + 1 + 32 * j, next);
        std::memcpy(k, next, 32);
    }
    std::memcpy(out_root32, k, 32);
    return QS_OK;
}

QS_API int32_t qs_p2mr_verify_control_block(const uint8_t program32[32], const uint8_t* script, size_t script_len,
                                            const uint8_t* control, size_t control_len) {
    if (!program32) return QS_ERR_INVALID_ARG;
    uint8_t root[32];
    const int32_t rc = qs_p2mr_root_from_control(script, script_len, control, control_len, root);
    if (rc != QS_OK) return rc;
    return std::memcmp(root, program32, 32) == 0 ? 1 : 0;
}

QS_API int32_t qs_dualsig_pqc_sizes(int32_t pqc_alg, int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes) {
    int32_t pk = 0, sk = 0, sig = 0;
    if (!pqc_sizes(pqc_alg, pk, sk, sig)) return QS_ERR_INVALID_ARG;
    if (pk_bytes) *pk_bytes = pk;
    if (sk_bytes) *sk_bytes = sk;
    if (sig_bytes) *sig_bytes = sig;
    return QS_OK;
}

QS_API int32_t qs_dualsig_commitment(int32_t pqc_alg, const uint8_t xonly32[32], const uint8_t* pqc_pk, int32_t pqc_pk_len, uint8_t out32[32]) {
    int32_t pk = 0, sk = 0, sig = 0;
    if (!pqc_sizes(pqc_alg, pk, sk, sig) || !xonly32 || !pqc_pk || !out32) return QS_ERR_INVALID_ARG;
    if (pqc_pk_len != pk) return QS_ERR_INVALID_ARG;
    dual_commit_impl(pqc_alg, xonly32, pqc_pk, pqc_pk_len, out32);
    return QS_OK;
}

QS_API int32_t qs_dualsig_sign(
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
    if (!derive_pubkey(seckey32, P)) return QS_ERR_INVALID_KEY;
    serialize_pubkey(P, nullptr, nullptr, out_xonly32);
    dual_commit_impl(pqc_alg, out_xonly32, pqc_pk, pqc_pk_len, out_commit32);
    dual_anchor_impl(sighash32, out_xonly32, out_commit32, out_anchor32);
    uint8_t aux[32];
    if (aux32_opt) {
        std::memcpy(aux, aux32_opt, 32);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(aux, 32U);
        if (rc != QS_OK) return rc;
    }
    int32_t rc = schnorr_sign_impl(seckey32, out_anchor32, 32U, aux, out_schnorr_sig64);
    if (rc != QS_OK) return rc;
    if (schnorr_verify_impl(out_xonly32, out_anchor32, 32U, out_schnorr_sig64) != 1) return QS_ERR_CRYPTO;
    int32_t sig_len = 0;
    rc = pqc_sign_impl(pqc_alg, pqc_sk, pqc_sk_len, out_anchor32, 32U, out_pqc_sig, pqc_sig_cap, &sig_len);
    if (rc != QS_OK) return rc;
    if (out_pqc_sig_len) *out_pqc_sig_len = sig_len;
    return QS_OK;
}

QS_API int32_t qs_dualsig_verify(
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
    if (pqc_pk_len != pk_b) return QS_ERR_INVALID_ARG;
    uint8_t commit_re[32];
    dual_commit_impl(pqc_alg, xonly32, pqc_pk, pqc_pk_len, commit_re);
    const int32_t c_ok = qshield_internal::ct_memcmp_eq(commit_re, commit32, 32U) ? 1 : 0;
    uint8_t anchor[32];
    dual_anchor_impl(sighash32, xonly32, commit32, anchor);
    const int32_t cl_ok = schnorr_verify_impl(xonly32, anchor, 32U, schnorr_sig64) == 1 ? 1 : 0;
    const int32_t pq_ok = pqc_verify_impl(pqc_alg, pqc_pk, pqc_pk_len, anchor, 32U, pqc_sig, pqc_sig_len) == 1 ? 1 : 0;
    if (out_commit_ok) *out_commit_ok = c_ok;
    if (out_classical_ok) *out_classical_ok = cl_ok;
    if (out_pqc_ok) *out_pqc_ok = pq_ok;
    return (c_ok == 1 && cl_ok == 1 && pq_ok == 1) ? 1 : 0;
}
