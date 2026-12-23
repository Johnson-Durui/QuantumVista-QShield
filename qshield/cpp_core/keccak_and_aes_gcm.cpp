// QShield native core, part 1: foundational primitives.
// - FIPS 202: Keccak-f[1600], SHA3-224/256/384/512, SHAKE128, SHAKE256
// - FIPS 197 + SP 800-38D: AES-256-GCM. The AES rounds use table lookups and
//   are NOT constant time; the tag comparison is.
// - RFC 7748: X25519 with a Montgomery ladder (conditional swaps without branches)
// - RFC 2104 / RFC 5869: HMAC-SHA3-256 and HKDF-SHA3-256
// - Randomness from the operating system; failure is reported, never hidden.

#include "qshield_export.h"

#include <array>
#include <cstdio>
#include <cstring>

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#pragma comment(lib, "bcrypt.lib")
#elif defined(__wasi__)
#include <unistd.h>
#elif defined(__APPLE__)
#include <sys/random.h>
#include <unistd.h>
#elif defined(__linux__)
#include <cerrno>
#include <fcntl.h>
#include <sys/syscall.h>
#include <unistd.h>
#else
#include <cerrno>
#include <fcntl.h>
#include <unistd.h>
#endif

#ifdef _OPENMP
#include <omp.h>
#endif

namespace qshield_internal {

namespace {

inline uint64_t rotl64(uint64_t x, unsigned int s) {
    return (x << s) | (x >> (64U - s));
}

inline uint64_t load_le64(const uint8_t* p) {
    return static_cast<uint64_t>(p[0])
         | (static_cast<uint64_t>(p[1]) << 8)
         | (static_cast<uint64_t>(p[2]) << 16)
         | (static_cast<uint64_t>(p[3]) << 24)
         | (static_cast<uint64_t>(p[4]) << 32)
         | (static_cast<uint64_t>(p[5]) << 40)
         | (static_cast<uint64_t>(p[6]) << 48)
         | (static_cast<uint64_t>(p[7]) << 56);
}

inline void store_le64(uint8_t* p, uint64_t v) {
    p[0] = static_cast<uint8_t>(v & 0xFFU);
    p[1] = static_cast<uint8_t>((v >> 8) & 0xFFU);
    p[2] = static_cast<uint8_t>((v >> 16) & 0xFFU);
    p[3] = static_cast<uint8_t>((v >> 24) & 0xFFU);
    p[4] = static_cast<uint8_t>((v >> 32) & 0xFFU);
    p[5] = static_cast<uint8_t>((v >> 40) & 0xFFU);
    p[6] = static_cast<uint8_t>((v >> 48) & 0xFFU);
    p[7] = static_cast<uint8_t>((v >> 56) & 0xFFU);
}

inline uint32_t load_be32(const uint8_t* p) {
    return (static_cast<uint32_t>(p[0]) << 24)
         | (static_cast<uint32_t>(p[1]) << 16)
         | (static_cast<uint32_t>(p[2]) << 8)
         | static_cast<uint32_t>(p[3]);
}

inline void store_be32(uint8_t* p, uint32_t v) {
    p[0] = static_cast<uint8_t>((v >> 24) & 0xFFU);
    p[1] = static_cast<uint8_t>((v >> 16) & 0xFFU);
    p[2] = static_cast<uint8_t>((v >> 8) & 0xFFU);
    p[3] = static_cast<uint8_t>(v & 0xFFU);
}

inline uint64_t load_be64(const uint8_t* p) {
    return (static_cast<uint64_t>(p[0]) << 56)
         | (static_cast<uint64_t>(p[1]) << 48)
         | (static_cast<uint64_t>(p[2]) << 40)
         | (static_cast<uint64_t>(p[3]) << 32)
         | (static_cast<uint64_t>(p[4]) << 24)
         | (static_cast<uint64_t>(p[5]) << 16)
         | (static_cast<uint64_t>(p[6]) << 8)
         | static_cast<uint64_t>(p[7]);
}

inline void store_be64(uint8_t* p, uint64_t v) {
    p[0] = static_cast<uint8_t>((v >> 56) & 0xFFU);
    p[1] = static_cast<uint8_t>((v >> 48) & 0xFFU);
    p[2] = static_cast<uint8_t>((v >> 40) & 0xFFU);
    p[3] = static_cast<uint8_t>((v >> 32) & 0xFFU);
    p[4] = static_cast<uint8_t>((v >> 24) & 0xFFU);
    p[5] = static_cast<uint8_t>((v >> 16) & 0xFFU);
    p[6] = static_cast<uint8_t>((v >> 8) & 0xFFU);
    p[7] = static_cast<uint8_t>(v & 0xFFU);
}

// ============================================================================
// NIST FIPS 202 Keccak-f[1600] Constants
// ============================================================================
constexpr uint64_t KECCAK_RC[24] = {
    0x0000000000000001ULL, 0x0000000000008082ULL, 0x800000000000808aULL,
    0x8000000080008000ULL, 0x000000000000808bULL, 0x0000000080000001ULL,
    0x8000000080008081ULL, 0x8000000000008009ULL, 0x000000000000008aULL,
    0x0000000000000088ULL, 0x0000000080008009ULL, 0x000000008000000aULL,
    0x000000008000808bULL, 0x800000000000008bULL, 0x8000000000008089ULL,
    0x8000000000008003ULL, 0x8000000000008002ULL, 0x8000000000000080ULL,
    0x000000000000800aULL, 0x800000008000000aULL, 0x8000000080008081ULL,
    0x8000000000008080ULL, 0x0000000080000001ULL, 0x8000000080008008ULL
};

constexpr unsigned int KECCAK_ROTC[24] = {
    1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 2, 14,
    27, 41, 56, 8, 25, 43, 62, 18, 39, 61, 20, 44
};

constexpr size_t KECCAK_PILN[24] = {
    10, 7, 11, 17, 18, 3, 5, 16, 8, 21, 24, 4,
    15, 23, 19, 13, 12, 2, 20, 14, 22, 9, 6, 1
};

// ============================================================================
// NIST FIPS 197 AES-256 Tables & Core Forward Cipher
// ============================================================================
constexpr uint8_t AES_SBOX[256] = {
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16
};

constexpr uint32_t AES_RCON[8] = {
    0x00000000U, 0x01000000U, 0x02000000U, 0x04000000U,
    0x08000000U, 0x10000000U, 0x20000000U, 0x40000000U
};

inline uint32_t aes_sub_word(uint32_t w) {
    return (static_cast<uint32_t>(AES_SBOX[(w >> 24) & 0xFFU]) << 24)
         | (static_cast<uint32_t>(AES_SBOX[(w >> 16) & 0xFFU]) << 16)
         | (static_cast<uint32_t>(AES_SBOX[(w >> 8) & 0xFFU]) << 8)
         | static_cast<uint32_t>(AES_SBOX[w & 0xFFU]);
}

inline uint32_t aes_rot_word(uint32_t w) {
    return (w << 8) | (w >> 24);
}

inline uint8_t aes_xtime(uint8_t x) {
    return static_cast<uint8_t>((x << 1) ^ ((x & 0x80U) ? 0x1BU : 0x00U));
}

struct Aes256Key {
    uint32_t rk[60];
};

void aes256_key_expand(const uint8_t key32[32], Aes256Key& ctx) {
    for (int i = 0; i < 8; ++i) {
        ctx.rk[i] = load_be32(key32 + static_cast<size_t>(i) * 4U);
    }
    for (int i = 8; i < 60; ++i) {
        uint32_t temp = ctx.rk[i - 1];
        if ((i % 8) == 0) {
            temp = aes_sub_word(aes_rot_word(temp)) ^ AES_RCON[i / 8];
        } else if ((i % 8) == 4) {
            temp = aes_sub_word(temp);
        }
        ctx.rk[i] = ctx.rk[i - 8] ^ temp;
    }
}

void aes256_add_round_key(uint8_t s[16], const uint32_t* rk4) {
    for (int c = 0; c < 4; ++c) {
        const uint32_t w = rk4[c];
        s[4 * c + 0] ^= static_cast<uint8_t>((w >> 24) & 0xFFU);
        s[4 * c + 1] ^= static_cast<uint8_t>((w >> 16) & 0xFFU);
        s[4 * c + 2] ^= static_cast<uint8_t>((w >> 8) & 0xFFU);
        s[4 * c + 3] ^= static_cast<uint8_t>(w & 0xFFU);
    }
}

void aes256_encrypt_block(const Aes256Key& ctx, const uint8_t in[16], uint8_t out[16]) {
    uint8_t s[16];
    std::memcpy(s, in, 16);

    aes256_add_round_key(s, ctx.rk);

    for (int round = 1; round <= 14; ++round) {
        for (int i = 0; i < 16; ++i) {
            s[i] = AES_SBOX[s[i]];
        }
        // ShiftRows
        uint8_t t = s[1];
        s[1] = s[5]; s[5] = s[9]; s[9] = s[13]; s[13] = t;

        t = s[2]; s[2] = s[10]; s[10] = t;
        t = s[6]; s[6] = s[14]; s[14] = t;

        t = s[15];
        s[15] = s[11]; s[11] = s[7]; s[7] = s[3]; s[3] = t;

        if (round < 14) {
            for (int c = 0; c < 4; ++c) {
                const uint8_t a0 = s[4 * c + 0];
                const uint8_t a1 = s[4 * c + 1];
                const uint8_t a2 = s[4 * c + 2];
                const uint8_t a3 = s[4 * c + 3];
                const uint8_t xr = static_cast<uint8_t>(a0 ^ a1 ^ a2 ^ a3);
                s[4 * c + 0] = static_cast<uint8_t>(a0 ^ xr ^ aes_xtime(static_cast<uint8_t>(a0 ^ a1)));
                s[4 * c + 1] = static_cast<uint8_t>(a1 ^ xr ^ aes_xtime(static_cast<uint8_t>(a1 ^ a2)));
                s[4 * c + 2] = static_cast<uint8_t>(a2 ^ xr ^ aes_xtime(static_cast<uint8_t>(a2 ^ a3)));
                s[4 * c + 3] = static_cast<uint8_t>(a3 ^ xr ^ aes_xtime(static_cast<uint8_t>(a3 ^ a0)));
            }
        }
        aes256_add_round_key(s, ctx.rk + round * 4);
    }
    std::memcpy(out, s, 16);
}

// Constant-time GF(2^128) multiplication per NIST SP 800-38D Algorithm 1
void ghash_mul(const uint8_t x[16], const uint8_t h[16], uint8_t out[16]) {
    const uint64_t x_hi = load_be64(x);
    const uint64_t x_lo = load_be64(x + 8);
    uint64_t v_hi = load_be64(h);
    uint64_t v_lo = load_be64(h + 8);
    uint64_t z_hi = 0ULL;
    uint64_t z_lo = 0ULL;

    for (int i = 0; i < 128; ++i) {
        const uint64_t bit = (i < 64)
            ? ((x_hi >> (63 - i)) & 1ULL)
            : ((x_lo >> (127 - i)) & 1ULL);
        const uint64_t mask = 0ULL - bit;
        z_hi ^= (v_hi & mask);
        z_lo ^= (v_lo & mask);

        const uint64_t lsb = v_lo & 1ULL;
        const uint64_t rmask = 0ULL - lsb;
        v_lo = (v_lo >> 1) | (v_hi << 63);
        v_hi = (v_hi >> 1) ^ (0xE100000000000000ULL & rmask);
    }

    store_be64(out, z_hi);
    store_be64(out + 8, z_lo);
}

void ghash_update(uint8_t acc[16], const uint8_t h[16], const uint8_t* data, size_t len) {
    size_t offset = 0;
    while (offset < len) {
        const size_t chunk = (len - offset >= 16U) ? 16U : (len - offset);
        for (size_t i = 0; i < chunk; ++i) {
            acc[i] ^= data[offset + i];
        }
        ghash_mul(acc, h, acc);
        offset += chunk;
    }
}

void gcm_inc32(uint8_t ctr[16]) {
    uint32_t c = load_be32(ctr + 12);
    ++c;
    store_be32(ctr + 12, c);
}

void gcm_compute_j0(const uint8_t h[16], const uint8_t* iv, size_t iv_len, uint8_t j0[16]) {
    std::memset(j0, 0, 16);
    if (iv_len == 12U) {
        std::memcpy(j0, iv, 12);
        j0[15] = 0x01U;
    } else {
        ghash_update(j0, h, iv, iv_len);
        uint8_t len_block[16];
        std::memset(len_block, 0, 8);
        store_be64(len_block + 8, static_cast<uint64_t>(iv_len) * 8ULL);
        ghash_update(j0, h, len_block, 16);
    }
}

void gcm_gctr(const Aes256Key& ctx, const uint8_t icb[16], const uint8_t* in, size_t len, uint8_t* out) {
    uint8_t cb[16];
    uint8_t ks[16];
    std::memcpy(cb, icb, 16);
    size_t offset = 0;
    while (offset < len) {
        aes256_encrypt_block(ctx, cb, ks);
        const size_t chunk = (len - offset >= 16U) ? 16U : (len - offset);
        for (size_t i = 0; i < chunk; ++i) {
            out[offset + i] = static_cast<uint8_t>(in[offset + i] ^ ks[i]);
        }
        gcm_inc32(cb);
        offset += chunk;
    }
}

void gcm_compute_tag(
    const Aes256Key& ctx,
    const uint8_t h[16],
    const uint8_t j0[16],
    const uint8_t* aad, size_t aad_len,
    const uint8_t* ct, size_t ct_len,
    uint8_t tag16[16]
) {
    uint8_t s[16];
    std::memset(s, 0, 16);
    if (aad && aad_len > 0U) {
        ghash_update(s, h, aad, aad_len);
    }
    if (ct && ct_len > 0U) {
        ghash_update(s, h, ct, ct_len);
    }
    uint8_t len_block[16];
    store_be64(len_block, static_cast<uint64_t>(aad_len) * 8ULL);
    store_be64(len_block + 8, static_cast<uint64_t>(ct_len) * 8ULL);
    ghash_update(s, h, len_block, 16);

    uint8_t ej0[16];
    aes256_encrypt_block(ctx, j0, ej0);
    for (int i = 0; i < 16; ++i) {
        tag16[i] = static_cast<uint8_t>(ej0[i] ^ s[i]);
    }
}

// ============================================================================
// RFC 7748 X25519 Constant-Time Field Arithmetic (GF(2^255 - 19), 16x16-bit)
// ============================================================================
using Fe25519 = std::array<int64_t, 16>;

void fe_carry(Fe25519& o) {
    for (size_t i = 0; i < 16; ++i) {
        const int64_t c = o[i] >> 16;
        o[i] -= c * 65536LL;
        if (i < 15) {
            o[i + 1] += c;
        } else {
            o[0] += 38LL * c;
        }
    }
}

void fe_cswap(Fe25519& p, Fe25519& q, uint64_t swap_bit) {
    const uint64_t mask = 0ULL - (swap_bit & 1ULL);
    for (size_t i = 0; i < 16; ++i) {
        const uint64_t pv = static_cast<uint64_t>(p[i]);
        const uint64_t qv = static_cast<uint64_t>(q[i]);
        const uint64_t diff = mask & (pv ^ qv);
        p[i] = static_cast<int64_t>(pv ^ diff);
        q[i] = static_cast<int64_t>(qv ^ diff);
    }
}

void fe_unpack(Fe25519& o, const uint8_t in[32]) {
    for (size_t i = 0; i < 16; ++i) {
        o[i] = static_cast<int64_t>(in[2 * i]) + (static_cast<int64_t>(in[2 * i + 1]) << 8);
    }
    o[15] &= 0x7FFFLL; // RFC 7748: mask most significant bit
}

void fe_pack(uint8_t out[32], const Fe25519& n) {
    Fe25519 t = n;
    Fe25519 m{};
    fe_carry(t);
    fe_carry(t);
    fe_carry(t);
    for (int pass = 0; pass < 2; ++pass) {
        m[0] = t[0] - 0xFFEDLL;
        for (size_t i = 1; i < 15; ++i) {
            m[i] = t[i] - 0xFFFFLL - ((m[i - 1] >> 16) & 1LL);
            m[i - 1] &= 0xFFFFLL;
        }
        m[15] = t[15] - 0x7FFFLL - ((m[14] >> 16) & 1LL);
        const uint64_t borrow = static_cast<uint64_t>((m[15] >> 16) & 1LL);
        m[14] &= 0xFFFFLL;
        fe_cswap(t, m, 1ULL - borrow);
    }
    for (size_t i = 0; i < 16; ++i) {
        out[2 * i] = static_cast<uint8_t>(t[i] & 0xFFLL);
        out[2 * i + 1] = static_cast<uint8_t>((t[i] >> 8) & 0xFFLL);
    }
}

void fe_add(Fe25519& o, const Fe25519& a, const Fe25519& b) {
    for (size_t i = 0; i < 16; ++i) o[i] = a[i] + b[i];
}

void fe_sub(Fe25519& o, const Fe25519& a, const Fe25519& b) {
    for (size_t i = 0; i < 16; ++i) o[i] = a[i] - b[i];
}

void fe_mul(Fe25519& o, const Fe25519& a, const Fe25519& b) {
    int64_t t[31] = {};
    for (size_t i = 0; i < 16; ++i) {
        for (size_t j = 0; j < 16; ++j) {
            t[i + j] += a[i] * b[j];
        }
    }
    for (size_t i = 0; i < 15; ++i) {
        t[i] += 38LL * t[i + 16];
    }
    for (size_t i = 0; i < 16; ++i) {
        o[i] = t[i];
    }
    fe_carry(o);
    fe_carry(o);
}

void fe_sq(Fe25519& o, const Fe25519& a) {
    fe_mul(o, a, a);
}

void fe_inv(Fe25519& o, const Fe25519& i) {
    Fe25519 c = i;
    for (int a = 253; a >= 0; --a) {
        fe_sq(c, c);
        if (a != 2 && a != 4) {
            fe_mul(c, c, i);
        }
    }
    o = c;
}

void x25519_scalarmult(uint8_t out[32], const uint8_t scalar[32], const uint8_t point[32]) {
    uint8_t k[32];
    std::memcpy(k, scalar, 32);
    k[0] &= 248U;
    k[31] &= 127U;
    k[31] |= 64U;

    Fe25519 x1{};
    fe_unpack(x1, point);

    Fe25519 x2{}; x2[0] = 1;
    Fe25519 z2{};
    Fe25519 x3 = x1;
    Fe25519 z3{}; z3[0] = 1;

    Fe25519 a24{};
    a24[0] = 0xDB41LL; // 121665 = 0x1DB41 -> limb[0] = 0xDB41, limb[1] = 1
    a24[1] = 1LL;

    Fe25519 a{}, aa{}, b{}, bb{}, e{}, c{}, d{}, da{}, cb{}, t1{}, t2{};
    uint64_t swap = 0ULL;

    for (int pos = 254; pos >= 0; --pos) {
        const uint64_t kt = static_cast<uint64_t>((k[pos >> 3] >> (pos & 7)) & 1U);
        swap ^= kt;
        fe_cswap(x2, x3, swap);
        fe_cswap(z2, z3, swap);
        swap = kt;

        fe_add(a, x2, z2);
        fe_sq(aa, a);
        fe_sub(b, x2, z2);
        fe_sq(bb, b);
        fe_sub(e, aa, bb);
        fe_add(c, x3, z3);
        fe_sub(d, x3, z3);
        fe_mul(da, d, a);
        fe_mul(cb, c, b);

        fe_add(t1, da, cb);
        fe_sq(x3, t1);
        fe_sub(t2, da, cb);
        fe_sq(t2, t2);
        fe_mul(z3, x1, t2);

        fe_mul(x2, aa, bb);
        fe_mul(t1, a24, e);
        fe_add(t1, aa, t1);
        fe_mul(z2, e, t1);
    }

    fe_cswap(x2, x3, swap);
    fe_cswap(z2, z3, swap);

    Fe25519 z2_inv{};
    fe_inv(z2_inv, z2);
    fe_mul(x2, x2, z2_inv);
    fe_pack(out, x2);
    ct_secure_zero(k, sizeof(k));
}

} // namespace

// ============================================================================
// Exported Internal Helpers Implementation
// ============================================================================

void ct_secure_zero(void* ptr, size_t len) {
    if (!ptr || len == 0U) return;
    volatile uint8_t* p = static_cast<volatile uint8_t*>(ptr);
    for (size_t i = 0; i < len; ++i) {
        p[i] = 0U;
    }
}

bool ct_memcmp_eq(const uint8_t* a, const uint8_t* b, size_t len) {
    if (!a || !b) return false;
    volatile uint8_t diff = 0U;
    for (size_t i = 0; i < len; ++i) {
        diff = static_cast<uint8_t>(diff | static_cast<uint8_t>(a[i] ^ b[i]));
    }
    return diff == 0U;
}

int32_t fill_random_bytes(uint8_t* out, size_t len) {
    if (!out && len > 0U) return QS_ERR_INVALID_ARG;
    if (len == 0U) return QS_OK;
#if defined(_WIN32)
    size_t offset = 0;
    while (offset < len) {
        const ULONG chunk = static_cast<ULONG>((len - offset > 0x10000000ULL) ? 0x10000000ULL : (len - offset));
        const NTSTATUS st = BCryptGenRandom(nullptr, out + offset, chunk, BCRYPT_USE_SYSTEM_PREFERRED_RNG);
        if (st < 0) return QS_ERR_RNG;
        offset += static_cast<size_t>(chunk);
    }
    return QS_OK;
#elif defined(__wasi__) || defined(__APPLE__)
    // getentropy() returns at most 256 bytes per call. In the browser the
    // WebAssembly host answers it with crypto.getRandomValues().
    while (len > 0U) {
        const size_t n = len > 256U ? 256U : len;
        if (getentropy(out, n) != 0) return QS_ERR_RNG;
        out += n;
        len -= n;
    }
    return QS_OK;
#else
#if defined(__linux__) && defined(SYS_getrandom)
    {
        size_t got = 0;
        bool unsupported = false;
        while (got < len) {
            const long r = syscall(SYS_getrandom, out + got, len - got, 0);
            if (r > 0) {
                got += static_cast<size_t>(r);
            } else if (r < 0 && errno == EINTR) {
                continue;
            } else {
                unsupported = (r < 0 && errno == ENOSYS);
                break;
            }
        }
        if (got == len) return QS_OK;
        if (!unsupported) return QS_ERR_RNG;
    }
#endif
    const int fd = open("/dev/urandom", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return QS_ERR_RNG;
    size_t got = 0;
    while (got < len) {
        const ssize_t r = read(fd, out + got, len - got);
        if (r > 0) {
            got += static_cast<size_t>(r);
        } else if (r < 0 && errno == EINTR) {
            continue;
        } else {
            break;
        }
    }
    close(fd);
    return got == len ? QS_OK : QS_ERR_RNG;
#endif
}

void keccak_f1600(uint64_t state[25]) {
    uint64_t bc[5];
    for (int round = 0; round < 24; ++round) {
        // Theta
        for (int i = 0; i < 5; ++i) {
            bc[i] = state[i] ^ state[i + 5] ^ state[i + 10] ^ state[i + 15] ^ state[i + 20];
        }
        for (int i = 0; i < 5; ++i) {
            const uint64_t t = bc[(i + 4) % 5] ^ rotl64(bc[(i + 1) % 5], 1U);
            for (int j = 0; j < 25; j += 5) {
                state[j + i] ^= t;
            }
        }
        // Rho and Pi
        uint64_t t = state[1];
        for (int i = 0; i < 24; ++i) {
            const size_t j = KECCAK_PILN[i];
            bc[0] = state[j];
            state[j] = rotl64(t, KECCAK_ROTC[i]);
            t = bc[0];
        }
        // Chi
        for (int j = 0; j < 25; j += 5) {
            for (int i = 0; i < 5; ++i) {
                bc[i] = state[j + i];
            }
            for (int i = 0; i < 5; ++i) {
                state[j + i] ^= (~bc[(i + 1) % 5]) & bc[(i + 2) % 5];
            }
        }
        // Iota
        state[0] ^= KECCAK_RC[round];
    }
}

void KeccakSponge::init(size_t rate_bytes, uint8_t domain_sep) {
    std::memset(state, 0, sizeof(state));
    rate = rate_bytes;
    pos = 0U;
    domain = domain_sep;
    finalized = false;
}

void KeccakSponge::absorb(const uint8_t* data, size_t len) {
    if (!data || len == 0U) return;
    size_t offset = 0U;
    while (offset < len) {
        if (pos == 0U && (len - offset) >= rate) {
            const size_t lanes = rate / 8U;
            for (size_t i = 0; i < lanes; ++i) {
                state[i] ^= load_le64(data + offset + i * 8U);
            }
            keccak_f1600(state);
            offset += rate;
        } else {
            const size_t lane_idx = pos / 8U;
            const unsigned int byte_shift = static_cast<unsigned int>((pos % 8U) * 8U);
            state[lane_idx] ^= (static_cast<uint64_t>(data[offset]) << byte_shift);
            ++pos;
            ++offset;
            if (pos == rate) {
                keccak_f1600(state);
                pos = 0U;
            }
        }
    }
}

// The last bits of a message that does not end on a byte boundary. They share a byte with
// the domain suffix and the first bit of the padding. If that first padding bit fills the
// byte or lies beyond it, the byte is absorbed as it is: at the end of a block the closing
// bit of the padding needs a block of its own (one ACVP case, SHA3-256 with 5 odd bits,
// tests exactly this).
void KeccakSponge::absorb_bits(uint8_t last, unsigned bits) {
    const unsigned joined = (last & ((1U << bits) - 1U)) | (static_cast<unsigned>(domain) << bits);
    if (joined >= 0x80U) {
        const uint8_t full = static_cast<uint8_t>(joined & 0xFFU);
        absorb(&full, 1U);
        domain = static_cast<uint8_t>(joined >> 8U);
    } else {
        domain = static_cast<uint8_t>(joined);
    }
}

void KeccakSponge::finalize() {
    if (finalized) return;
    const size_t lane_idx = pos / 8U;
    const unsigned int byte_shift = static_cast<unsigned int>((pos % 8U) * 8U);
    state[lane_idx] ^= (static_cast<uint64_t>(domain) << byte_shift);

    const size_t end_lane = (rate - 1U) / 8U;
    const unsigned int end_shift = static_cast<unsigned int>(((rate - 1U) % 8U) * 8U);
    state[end_lane] ^= (static_cast<uint64_t>(0x80U) << end_shift);

    keccak_f1600(state);
    pos = 0U;
    finalized = true;
}

void KeccakSponge::squeeze(uint8_t* out, size_t len) {
    if (!finalized) finalize();
    if (!out || len == 0U) return;
    size_t offset = 0U;
    while (offset < len) {
        if (pos == rate) {
            keccak_f1600(state);
            pos = 0U;
        }
        if (pos == 0U && (len - offset) >= rate) {
            const size_t lanes = rate / 8U;
            for (size_t i = 0; i < lanes; ++i) {
                store_le64(out + offset + i * 8U, state[i]);
            }
            offset += rate;
            pos = rate;
        } else {
            const size_t lane_idx = pos / 8U;
            const unsigned int byte_shift = static_cast<unsigned int>((pos % 8U) * 8U);
            out[offset] = static_cast<uint8_t>((state[lane_idx] >> byte_shift) & 0xFFU);
            ++pos;
            ++offset;
        }
    }
}

void sha3_256(const uint8_t* in, size_t in_len, uint8_t out32[32]) {
    KeccakSponge sp;
    sp.init(136U, 0x06U);
    sp.absorb(in, in_len);
    sp.squeeze(out32, 32U);
}

void sha3_224(const uint8_t* in, size_t in_len, uint8_t out28[28]) {
    KeccakSponge sp;
    sp.init(144U, 0x06U);
    sp.absorb(in, in_len);
    sp.squeeze(out28, 28U);
}

void sha3_384(const uint8_t* in, size_t in_len, uint8_t out48[48]) {
    KeccakSponge sp;
    sp.init(104U, 0x06U);
    sp.absorb(in, in_len);
    sp.squeeze(out48, 48U);
}

void sha3_512(const uint8_t* in, size_t in_len, uint8_t out64[64]) {
    KeccakSponge sp;
    sp.init(72U, 0x06U);
    sp.absorb(in, in_len);
    sp.squeeze(out64, 64U);
}

void shake128(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len) {
    KeccakSponge sp;
    sp.init(168U, 0x1FU);
    sp.absorb(in, in_len);
    sp.squeeze(out, out_len);
}

void shake256(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len) {
    KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(in, in_len);
    sp.squeeze(out, out_len);
}

void hmac_sha3_256(const uint8_t* key, size_t key_len, const uint8_t* msg, size_t msg_len, uint8_t out32[32]) {
    constexpr size_t BLOCK_SIZE = 136U;
    uint8_t kblock[BLOCK_SIZE];
    std::memset(kblock, 0, sizeof(kblock));
    if (key && key_len > 0U) {
        if (key_len > BLOCK_SIZE) {
            sha3_256(key, key_len, kblock);
        } else {
            std::memcpy(kblock, key, key_len);
        }
    }

    uint8_t ipad[BLOCK_SIZE];
    uint8_t opad[BLOCK_SIZE];
    for (size_t i = 0; i < BLOCK_SIZE; ++i) {
        ipad[i] = static_cast<uint8_t>(kblock[i] ^ 0x36U);
        opad[i] = static_cast<uint8_t>(kblock[i] ^ 0x5CU);
    }

    uint8_t inner_hash[32];
    KeccakSponge sp_in;
    sp_in.init(136U, 0x06U);
    sp_in.absorb(ipad, BLOCK_SIZE);
    sp_in.absorb(msg, msg_len);
    sp_in.squeeze(inner_hash, 32U);

    KeccakSponge sp_out;
    sp_out.init(136U, 0x06U);
    sp_out.absorb(opad, BLOCK_SIZE);
    sp_out.absorb(inner_hash, 32U);
    sp_out.squeeze(out32, 32U);

    ct_secure_zero(kblock, sizeof(kblock));
    ct_secure_zero(ipad, sizeof(ipad));
    ct_secure_zero(opad, sizeof(opad));
    ct_secure_zero(inner_hash, sizeof(inner_hash));
}

int32_t hkdf_sha3_256(
    const uint8_t* salt, size_t salt_len,
    const uint8_t* ikm, size_t ikm_len,
    const uint8_t* info, size_t info_len,
    uint8_t* okm, size_t okm_len
) {
    if ((!ikm && ikm_len > 0U) || (!okm && okm_len > 0U) || okm_len > 255U * 32U) {
        return QS_ERR_INVALID_ARG;
    }
    if (okm_len == 0U) return QS_OK;

    uint8_t zero_salt[32];
    std::memset(zero_salt, 0, sizeof(zero_salt));
    const uint8_t* eff_salt = (salt && salt_len > 0U) ? salt : zero_salt;
    const size_t eff_salt_len = (salt && salt_len > 0U) ? salt_len : sizeof(zero_salt);

    // HKDF-Extract
    uint8_t prk[32];
    hmac_sha3_256(eff_salt, eff_salt_len, ikm, ikm_len, prk);

    // HKDF-Expand
    uint8_t t_prev[32];
    size_t t_prev_len = 0U;
    size_t produced = 0U;
    uint8_t counter = 1U;

    while (produced < okm_len) {
        // Compute HMAC(PRK, T(i-1) || info || counter) using streaming KeccakSponge
        constexpr size_t BLOCK_SIZE = 136U;
        uint8_t ipad[BLOCK_SIZE];
        uint8_t opad[BLOCK_SIZE];
        for (size_t i = 0; i < BLOCK_SIZE; ++i) {
            const uint8_t kb = (i < 32U) ? prk[i] : 0U;
            ipad[i] = static_cast<uint8_t>(kb ^ 0x36U);
            opad[i] = static_cast<uint8_t>(kb ^ 0x5CU);
        }

        uint8_t inner_hash[32];
        KeccakSponge sp_in;
        sp_in.init(136U, 0x06U);
        sp_in.absorb(ipad, BLOCK_SIZE);
        if (t_prev_len > 0U) sp_in.absorb(t_prev, t_prev_len);
        if (info && info_len > 0U) sp_in.absorb(info, info_len);
        sp_in.absorb(&counter, 1U);
        sp_in.squeeze(inner_hash, 32U);

        KeccakSponge sp_out;
        sp_out.init(136U, 0x06U);
        sp_out.absorb(opad, BLOCK_SIZE);
        sp_out.absorb(inner_hash, 32U);
        sp_out.squeeze(t_prev, 32U);
        t_prev_len = 32U;

        const size_t copy_len = (okm_len - produced >= 32U) ? 32U : (okm_len - produced);
        std::memcpy(okm + produced, t_prev, copy_len);
        produced += copy_len;
        ++counter;
    }

    ct_secure_zero(prk, sizeof(prk));
    ct_secure_zero(t_prev, sizeof(t_prev));
    return QS_OK;
}

int32_t aes256_gcm_encrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* pt, size_t pt_len,
    uint8_t* ct, uint8_t tag16[16]
) {
    if (!key32 || !iv || iv_len == 0U || !tag16) return QS_ERR_INVALID_ARG;
    if (pt_len > 0U && (!pt || !ct)) return QS_ERR_INVALID_ARG;
    if (aad_len > 0U && !aad) return QS_ERR_INVALID_ARG;

    Aes256Key ctx{};
    aes256_key_expand(key32, ctx);

    uint8_t zero16[16] = {};
    uint8_t h[16] = {};
    aes256_encrypt_block(ctx, zero16, h);

    uint8_t j0[16];
    gcm_compute_j0(h, iv, iv_len, j0);

    uint8_t icb[16];
    std::memcpy(icb, j0, 16);
    gcm_inc32(icb);

    if (pt_len > 0U) {
        gcm_gctr(ctx, icb, pt, pt_len, ct);
    }

    gcm_compute_tag(ctx, h, j0, aad, aad_len, ct, pt_len, tag16);
    ct_secure_zero(&ctx, sizeof(ctx));
    ct_secure_zero(h, sizeof(h));
    return QS_OK;
}

int32_t aes256_gcm_decrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* ct, size_t ct_len,
    const uint8_t tag16[16], uint8_t* pt
) {
    if (!key32 || !iv || iv_len == 0U || !tag16) return QS_ERR_INVALID_ARG;
    if (ct_len > 0U && (!ct || !pt)) return QS_ERR_INVALID_ARG;
    if (aad_len > 0U && !aad) return QS_ERR_INVALID_ARG;

    Aes256Key ctx{};
    aes256_key_expand(key32, ctx);

    uint8_t zero16[16] = {};
    uint8_t h[16] = {};
    aes256_encrypt_block(ctx, zero16, h);

    uint8_t j0[16];
    gcm_compute_j0(h, iv, iv_len, j0);

    uint8_t expected_tag[16];
    gcm_compute_tag(ctx, h, j0, aad, aad_len, ct, ct_len, expected_tag);

    const bool ok = ct_memcmp_eq(expected_tag, tag16, 16U);
    ct_secure_zero(expected_tag, sizeof(expected_tag));
    if (!ok) {
        if (pt && ct_len > 0U) {
            ct_secure_zero(pt, ct_len);
        }
        ct_secure_zero(&ctx, sizeof(ctx));
        ct_secure_zero(h, sizeof(h));
        return QS_ERR_AUTH_FAILED;
    }

    if (ct_len > 0U) {
        uint8_t icb[16];
        std::memcpy(icb, j0, 16);
        gcm_inc32(icb);
        gcm_gctr(ctx, icb, ct, ct_len, pt);
    }

    ct_secure_zero(&ctx, sizeof(ctx));
    ct_secure_zero(h, sizeof(h));
    return QS_OK;
}

int32_t x25519_keygen(const uint8_t* seed32_opt, uint8_t sk32[32], uint8_t pk32[32]) {
    if (!sk32 || !pk32) return QS_ERR_INVALID_ARG;
    if (seed32_opt) {
        std::memcpy(sk32, seed32_opt, 32);
    } else {
        const int32_t rc = fill_random_bytes(sk32, 32);
        if (rc != QS_OK) return rc;
    }
    sk32[0] &= 248U;
    sk32[31] &= 127U;
    sk32[31] |= 64U;

    uint8_t basepoint[32] = {};
    basepoint[0] = 9U;
    x25519_scalarmult(pk32, sk32, basepoint);
    return QS_OK;
}

int32_t x25519_shared_secret(const uint8_t sk32[32], const uint8_t peer_pk32[32], uint8_t ss32[32]) {
    if (!sk32 || !peer_pk32 || !ss32) return QS_ERR_INVALID_ARG;
    x25519_scalarmult(ss32, sk32, peer_pk32);
    // Reject all-zero low-order shared secret per RFC 7748 Section 6.1
    uint8_t acc = 0U;
    for (int i = 0; i < 32; ++i) {
        acc = static_cast<uint8_t>(acc | ss32[i]);
    }
    if (acc == 0U) {
        return QS_ERR_CRYPTO;
    }
    return QS_OK;
}

} // namespace qshield_internal

// ============================================================================
// Public C ABI Exports
// ============================================================================

QS_API int32_t qs_core_info(char* out_json, int32_t out_cap) {
    if (!out_json || out_cap <= 0) return QS_ERR_INVALID_ARG;
#if defined(__AVX2__)
    constexpr const char* avx2 = "true";
#else
    constexpr const char* avx2 = "false";
#endif
#ifdef _OPENMP
    constexpr const char* openmp = "true";
#else
    constexpr const char* openmp = "false";
#endif
#if defined(__wasi__)
    constexpr const char* platform = "wasm32-wasi";
#elif defined(_WIN32)
    constexpr const char* platform = "windows";
#elif defined(__APPLE__)
    constexpr const char* platform = "macos";
#elif defined(__linux__)
    constexpr const char* platform = "linux";
#else
    constexpr const char* platform = "other";
#endif
#if defined(__clang__)
    constexpr const char* compiler = "clang " __clang_version__;
#elif defined(__GNUC__)
    constexpr const char* compiler = "gcc " __VERSION__;
#elif defined(_MSC_VER)
#define QS_STR2(x) #x
#define QS_STR1(x) QS_STR2(x)
    constexpr const char* compiler = "msvc " QS_STR1(_MSC_FULL_VER);
#else
    constexpr const char* compiler = "unknown";
#endif
    const int written = std::snprintf(
        out_json, static_cast<size_t>(out_cap),
        "{\"library\":\"qshield_pqc_core\",\"version\":\"3.0.0\",\"abi\":3,"
        "\"platform\":\"%s\",\"compiler\":\"%s\",\"avx2\":%s,\"openmp\":%s,"
        "\"algorithms\":[\"SHA3/SHAKE (FIPS 202)\",\"SHA-2 (FIPS 180-4)\",\"AES-256-GCM (SP 800-38D)\","
        "\"X25519 (RFC 7748)\",\"HKDF-SHA3-256\",\"ML-KEM-512/768/1024 (FIPS 203)\","
        "\"ML-DSA-44/65/87 (FIPS 204)\",\"SLH-DSA, 12 parameter sets (FIPS 205)\","
        "\"secp256k1 ECDSA (RFC 6979) and Schnorr (BIP-340)\",\"P2MR script tree check (BIP-360 draft)\"]}",
        platform, compiler, avx2, openmp);
    if (written < 0 || written >= out_cap) return QS_ERR_BUFFER_TOO_SMALL;
    return static_cast<int32_t>(written);
}

QS_API int32_t qs_random_bytes(uint8_t* out, size_t len) {
    return qshield_internal::fill_random_bytes(out, len);
}

QS_API int32_t qs_sha3_256(const uint8_t* in, size_t in_len, uint8_t out32[32]) {
    if ((!in && in_len > 0U) || !out32) return QS_ERR_INVALID_ARG;
    qshield_internal::sha3_256(in, in_len, out32);
    return QS_OK;
}

QS_API int32_t qs_sha3_512(const uint8_t* in, size_t in_len, uint8_t out64[64]) {
    if ((!in && in_len > 0U) || !out64) return QS_ERR_INVALID_ARG;
    qshield_internal::sha3_512(in, in_len, out64);
    return QS_OK;
}

QS_API int32_t qs_shake128(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len) {
    if ((!in && in_len > 0U) || (!out && out_len > 0U)) return QS_ERR_INVALID_ARG;
    qshield_internal::shake128(in, in_len, out, out_len);
    return QS_OK;
}

QS_API int32_t qs_shake256(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len) {
    if ((!in && in_len > 0U) || (!out && out_len > 0U)) return QS_ERR_INVALID_ARG;
    qshield_internal::shake256(in, in_len, out, out_len);
    return QS_OK;
}

QS_API int32_t qs_hmac_sha3_256(const uint8_t* key, size_t key_len, const uint8_t* msg, size_t msg_len, uint8_t out32[32]) {
    if ((!key && key_len > 0U) || (!msg && msg_len > 0U) || !out32) return QS_ERR_INVALID_ARG;
    qshield_internal::hmac_sha3_256(key, key_len, msg, msg_len, out32);
    return QS_OK;
}

QS_API int32_t qs_hkdf_sha3_256(
    const uint8_t* salt, size_t salt_len,
    const uint8_t* ikm, size_t ikm_len,
    const uint8_t* info, size_t info_len,
    uint8_t* okm, size_t okm_len
) {
    return qshield_internal::hkdf_sha3_256(salt, salt_len, ikm, ikm_len, info, info_len, okm, okm_len);
}

QS_API int32_t qs_aes256_gcm_encrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* pt, size_t pt_len,
    uint8_t* ct,
    uint8_t tag16[16]
) {
    return qshield_internal::aes256_gcm_encrypt(key32, iv, iv_len, aad, aad_len, pt, pt_len, ct, tag16);
}

QS_API int32_t qs_aes256_gcm_decrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* ct, size_t ct_len,
    const uint8_t tag16[16],
    uint8_t* pt
) {
    return qshield_internal::aes256_gcm_decrypt(key32, iv, iv_len, aad, aad_len, ct, ct_len, tag16, pt);
}

QS_API int32_t qs_x25519_keygen(const uint8_t* seed32_opt, uint8_t sk32[32], uint8_t pk32[32]) {
    return qshield_internal::x25519_keygen(seed32_opt, sk32, pk32);
}

QS_API int32_t qs_x25519_shared_secret(const uint8_t sk32[32], const uint8_t peer_pk32[32], uint8_t ss32[32]) {
    return qshield_internal::x25519_shared_secret(sk32, peer_pk32, ss32);
}
