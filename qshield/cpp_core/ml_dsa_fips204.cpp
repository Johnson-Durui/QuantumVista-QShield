// QShield PQC Enterprise v1.0 — Engine 3: NIST FIPS 204 ML-DSA-44 / 65 / 87
// Exact q=8380417, n=256, zeta=1753 AVX2+OpenMP 32-bit Montgomery NTT/INTT,
// full FIPS 204 KeyGen / Sign (with rejection sampling) / Verify.

#include "qshield_export.h"

#include <array>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <vector>

#if defined(__AVX2__)
#include <immintrin.h>
#endif

#ifdef _OPENMP
#include <omp.h>
#endif

namespace {

constexpr int32_t Q_DSA = 8380417;
constexpr int32_t QINV_DSA = 58728449;       // Q_DSA * QINV_DSA == 1 mod 2^32
constexpr int32_t R2_DSA = 2365951;          // 2^64 mod Q_DSA
constexpr int32_t D_DROP = 13;

constexpr int32_t pow_mod_dsa(int64_t base, int32_t exp) {
    int64_t res = 1;
    base %= Q_DSA;
    while (exp > 0) {
        if (exp & 1) res = (res * base) % Q_DSA;
        base = (base * base) % Q_DSA;
        exp >>= 1;
    }
    return static_cast<int32_t>(res);
}

constexpr int32_t bitrev8(int32_t x) {
    int32_t r = 0;
    for (int i = 0; i < 8; ++i) {
        r = (r << 1) | (x & 1);
        x >>= 1;
    }
    return r;
}

constexpr int32_t to_mont_dsa(int32_t x) {
    int64_t v = (static_cast<int64_t>(x) << 32) % Q_DSA;
    if (v > Q_DSA / 2) v -= Q_DSA;
    return static_cast<int32_t>(v);
}

constexpr int32_t INV256_MONT = to_mont_dsa(8347681); // (256^-1 * 2^32) mod Q_DSA centered

struct DsaNttTables {
    std::array<int32_t, 256> zetas_mont{};
    std::array<int32_t, 256> inv_zetas_mont{};
    constexpr DsaNttTables() {
        for (int i = 0; i < 256; ++i) {
            const int32_t z = pow_mod_dsa(1753, bitrev8(i));
            const int32_t z_inv = pow_mod_dsa(z, Q_DSA - 2);
            zetas_mont[static_cast<size_t>(i)] = to_mont_dsa(z);
            inv_zetas_mont[static_cast<size_t>(i)] = to_mont_dsa(z_inv);
        }
    }
};

constexpr DsaNttTables DSA_T{};

struct DsaParams {
    int32_t variant;
    int32_t k;
    int32_t l;
    int32_t eta;
    int32_t tau;
    int32_t beta;
    int32_t gamma1;
    int32_t gamma2;
    int32_t omega;
    int32_t ctilde_bytes;
    int32_t pk_bytes;
    int32_t sk_bytes;
    int32_t sig_bytes;
};

bool get_dsa_params(int32_t variant, DsaParams& p) {
    if (variant == 44) {
        p = {44, 4, 4, 2, 39, 78, (1 << 17), (Q_DSA - 1) / 88, 80, 32, 1312, 2560, 2420};
        return true;
    }
    if (variant == 65) {
        p = {65, 6, 5, 4, 49, 196, (1 << 19), (Q_DSA - 1) / 32, 55, 48, 1952, 4032, 3309};
        return true;
    }
    if (variant == 87) {
        p = {87, 8, 7, 2, 60, 120, (1 << 19), (Q_DSA - 1) / 32, 75, 64, 2592, 4896, 4627};
        return true;
    }
    return false;
}

using DsaPoly = std::array<int32_t, 256>;

inline int32_t mont_reduce(int64_t a) {
    const int32_t t = static_cast<int32_t>(static_cast<uint32_t>(a) * static_cast<uint32_t>(QINV_DSA));
    return static_cast<int32_t>((a - static_cast<int64_t>(t) * Q_DSA) >> 32);
}

inline int32_t mont_mul(int32_t a, int32_t b) {
    return mont_reduce(static_cast<int64_t>(a) * static_cast<int64_t>(b));
}

inline int32_t mod_pos_q(int32_t a) {
    int32_t r = a % Q_DSA;
    if (r < 0) r += Q_DSA;
    return r;
}

inline int32_t mod_centered_q(int32_t a) {
    int32_t r = mod_pos_q(a);
    if (r > Q_DSA / 2) r -= Q_DSA;
    return r;
}

#if defined(__AVX2__)
inline __m256i dsa_mont_mul_avx2(__m256i a, __m256i b) {
    const __m256i qv = _mm256_set1_epi32(Q_DSA);
    const __m256i qinv = _mm256_set1_epi32(QINV_DSA);

    const __m256i ab_e = _mm256_mul_epi32(a, b);
    const __m256i t_e = _mm256_mul_epi32(ab_e, qinv);
    const __m256i tq_e = _mm256_mul_epi32(t_e, qv);
    const __m256i r_e = _mm256_srli_epi64(_mm256_sub_epi64(ab_e, tq_e), 32);

    const __m256i a_o = _mm256_srli_epi64(a, 32);
    const __m256i b_o = _mm256_srli_epi64(b, 32);
    const __m256i ab_o = _mm256_mul_epi32(a_o, b_o);
    const __m256i t_o = _mm256_mul_epi32(ab_o, qinv);
    const __m256i tq_o = _mm256_mul_epi32(t_o, qv);
    const __m256i r_o = _mm256_sub_epi64(ab_o, tq_o);

    return _mm256_blend_epi32(r_e, r_o, 0xAA);
}
#endif

void dsa_ntt(DsaPoly& a) {
    int m = 0;
    for (int len = 128; len >= 1; len >>= 1) {
        for (int start = 0; start < 256; start += 2 * len) {
            const int32_t zeta = DSA_T.zetas_mont[static_cast<size_t>(++m)];
#if defined(__AVX2__)
            if (len >= 8) {
                const __m256i vz = _mm256_set1_epi32(zeta);
                for (int j = start; j < start + len; j += 8) {
                    const __m256i a0 = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(a.data() + j));
                    const __m256i a1 = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(a.data() + j + len));
                    const __m256i t = dsa_mont_mul_avx2(vz, a1);
                    _mm256_storeu_si256(reinterpret_cast<__m256i*>(a.data() + j + len), _mm256_sub_epi32(a0, t));
                    _mm256_storeu_si256(reinterpret_cast<__m256i*>(a.data() + j), _mm256_add_epi32(a0, t));
                }
            } else
#endif
            {
                for (int j = start; j < start + len; ++j) {
                    const int32_t t = mont_mul(zeta, a[static_cast<size_t>(j + len)]);
                    const int32_t a0 = a[static_cast<size_t>(j)];
                    a[static_cast<size_t>(j + len)] = a0 - t;
                    a[static_cast<size_t>(j)] = a0 + t;
                }
            }
        }
    }
    for (size_t i = 0; i < 256; ++i) {
        a[i] = mod_pos_q(a[i]);
    }
}

void dsa_inv_ntt(DsaPoly& a) {
    for (int len = 1; len < 256; len <<= 1) {
        const int base = 128 / len;
        int blk = 0;
        for (int start = 0; start < 256; start += 2 * len) {
            const int32_t z_inv = DSA_T.inv_zetas_mont[static_cast<size_t>(base + blk++)];
#if defined(__AVX2__)
            if (len >= 8) {
                const __m256i vz = _mm256_set1_epi32(z_inv);
                for (int j = start; j < start + len; j += 8) {
                    const __m256i a0 = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(a.data() + j));
                    const __m256i a1 = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(a.data() + j + len));
                    const __m256i sum = _mm256_add_epi32(a0, a1);
                    const __m256i diff = _mm256_sub_epi32(a0, a1);
                    const __m256i prod = dsa_mont_mul_avx2(vz, diff);
                    _mm256_storeu_si256(reinterpret_cast<__m256i*>(a.data() + j), sum);
                    _mm256_storeu_si256(reinterpret_cast<__m256i*>(a.data() + j + len), prod);
                }
            } else
#endif
            {
                for (int j = start; j < start + len; ++j) {
                    const int32_t a0 = a[static_cast<size_t>(j)];
                    const int32_t a1 = a[static_cast<size_t>(j + len)];
                    a[static_cast<size_t>(j)] = a0 + a1;
                    a[static_cast<size_t>(j + len)] = mont_mul(z_inv, a0 - a1);
                }
            }
        }
    }
#if defined(__AVX2__)
    const __m256i vinv = _mm256_set1_epi32(INV256_MONT);
    for (int i = 0; i < 256; i += 8) {
        const __m256i v = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(a.data() + i));
        _mm256_storeu_si256(reinterpret_cast<__m256i*>(a.data() + i), dsa_mont_mul_avx2(v, vinv));
    }
#else
    for (size_t i = 0; i < 256; ++i) {
        a[i] = mont_mul(a[i], INV256_MONT);
    }
#endif
    for (size_t i = 0; i < 256; ++i) {
        a[i] = mod_pos_q(a[i]);
    }
}

void dsa_pointwise_mul_acc(const DsaPoly& a, const DsaPoly& b, DsaPoly& acc) {
#if defined(__AVX2__)
    const __m256i vr2 = _mm256_set1_epi32(R2_DSA);
    for (int i = 0; i < 256; i += 8) {
        const __m256i va = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(a.data() + i));
        const __m256i vb = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(b.data() + i));
        const __m256i vacc = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(acc.data() + i));
        const __m256i p1 = dsa_mont_mul_avx2(va, vb);
        const __m256i p2 = dsa_mont_mul_avx2(p1, vr2);
        _mm256_storeu_si256(reinterpret_cast<__m256i*>(acc.data() + i), _mm256_add_epi32(vacc, p2));
    }
#else
    for (size_t i = 0; i < 256; ++i) {
        const int32_t prod = mont_mul(mont_mul(a[i], b[i]), R2_DSA);
        acc[i] = mod_pos_q(acc[i] + prod);
    }
#endif
    for (size_t i = 0; i < 256; ++i) {
        acc[i] = mod_pos_q(acc[i]);
    }
}

// ============================================================================
// FIPS 204 Rounding, Decomposition & Hints
// ============================================================================

inline void power2round(int32_t r, int32_t& r1, int32_t& r0) {
    const int32_t rp = mod_pos_q(r);
    int32_t low = rp & ((1 << D_DROP) - 1);
    if (low > (1 << (D_DROP - 1))) low -= (1 << D_DROP);
    r0 = low;
    r1 = (rp - r0) >> D_DROP;
}

inline void decompose_q(int32_t r, int32_t gamma2, int32_t& r1, int32_t& r0) {
    const int32_t rp = mod_pos_q(r);
    const int32_t two_g2 = 2 * gamma2;
    int32_t low = rp % two_g2;
    if (low > gamma2) low -= two_g2;
    if (rp - low == Q_DSA - 1) {
        r1 = 0;
        r0 = low - 1;
    } else {
        r1 = (rp - low) / two_g2;
        r0 = low;
    }
}

inline int32_t high_bits(int32_t r, int32_t gamma2) {
    int32_t r1 = 0, r0 = 0;
    decompose_q(r, gamma2, r1, r0);
    return r1;
}

inline int32_t low_bits(int32_t r, int32_t gamma2) {
    int32_t r1 = 0, r0 = 0;
    decompose_q(r, gamma2, r1, r0);
    return r0;
}

inline uint8_t make_hint(int32_t z, int32_t r, int32_t gamma2) {
    const int32_t r1 = high_bits(r, gamma2);
    const int32_t v1 = high_bits(r + z, gamma2);
    return (r1 != v1) ? 1U : 0U;
}

inline int32_t use_hint(uint8_t h, int32_t r, int32_t gamma2) {
    const int32_t m = (Q_DSA - 1) / (2 * gamma2);
    int32_t r1 = 0, r0 = 0;
    decompose_q(r, gamma2, r1, r0);
    if (h == 1U) {
        if (r0 > 0) return (r1 + 1) % m;
        return (r1 - 1 + m) % m;
    }
    return r1;
}

// ============================================================================
// FIPS 204 Sampling (ExpandA, ExpandS, ExpandMask, SampleInBall)
// ============================================================================

void dsa_sample_ntt(const uint8_t rho[32], uint8_t j_byte, uint8_t i_byte, DsaPoly& out) {
    qshield_internal::KeccakSponge sp;
    sp.init(168U, 0x1FU);
    uint8_t seed[34];
    std::memcpy(seed, rho, 32);
    seed[32] = j_byte;
    seed[33] = i_byte;
    sp.absorb(seed, 34);
    sp.finalize();

    size_t count = 0;
    uint8_t buf[168];
    while (count < 256) {
        sp.squeeze(buf, sizeof(buf));
        for (size_t pos = 0; pos + 3 <= sizeof(buf) && count < 256; pos += 3) {
            const uint32_t v = static_cast<uint32_t>(buf[pos])
                             | (static_cast<uint32_t>(buf[pos + 1]) << 8)
                             | (static_cast<uint32_t>(buf[pos + 2] & 0x7FU) << 16);
            if (v < static_cast<uint32_t>(Q_DSA)) {
                out[count++] = static_cast<int32_t>(v);
            }
        }
    }
}

void dsa_sample_eta(const uint8_t rho_prime[64], uint16_t nonce, int32_t eta, DsaPoly& out) {
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    uint8_t seed[66];
    std::memcpy(seed, rho_prime, 64);
    seed[64] = static_cast<uint8_t>(nonce & 0xFFU);
    seed[65] = static_cast<uint8_t>((nonce >> 8) & 0xFFU);
    sp.absorb(seed, 66);
    sp.finalize();

    size_t count = 0;
    uint8_t buf[136];
    while (count < 256) {
        sp.squeeze(buf, sizeof(buf));
        for (size_t pos = 0; pos < sizeof(buf) && count < 256; ++pos) {
            const uint8_t z0 = static_cast<uint8_t>(buf[pos] & 0x0FU);
            const uint8_t z1 = static_cast<uint8_t>(buf[pos] >> 4);
            if (eta == 2) {
                if (z0 < 15U) out[count++] = 2 - static_cast<int32_t>(z0 % 5U);
                if (z1 < 15U && count < 256) out[count++] = 2 - static_cast<int32_t>(z1 % 5U);
            } else {
                if (z0 < 9U) out[count++] = 4 - static_cast<int32_t>(z0);
                if (z1 < 9U && count < 256) out[count++] = 4 - static_cast<int32_t>(z1);
            }
        }
    }
}

void bit_pack_u32(const uint32_t vals[256], int32_t bits, uint8_t* out) {
    const size_t total_bytes = static_cast<size_t>(32 * bits);
    std::memset(out, 0, total_bytes);
    size_t bit_pos = 0;
    for (size_t i = 0; i < 256; ++i) {
        const uint32_t v = vals[i];
        for (int32_t b = 0; b < bits; ++b) {
            if ((v >> b) & 1U) {
                out[bit_pos >> 3] = static_cast<uint8_t>(out[bit_pos >> 3] | (1U << (bit_pos & 7U)));
            }
            ++bit_pos;
        }
    }
}

void bit_unpack_u32(const uint8_t* in, int32_t bits, uint32_t vals[256]) {
    size_t bit_pos = 0;
    for (size_t i = 0; i < 256; ++i) {
        uint32_t v = 0;
        for (int32_t b = 0; b < bits; ++b) {
            const uint32_t bit = static_cast<uint32_t>((in[bit_pos >> 3] >> (bit_pos & 7U)) & 1U);
            v |= (bit << b);
            ++bit_pos;
        }
        vals[i] = v;
    }
}

void dsa_expand_mask(const uint8_t rho_pp[64], uint16_t kappa, int32_t l, int32_t gamma1, std::vector<DsaPoly>& y) {
    const int32_t bits = (gamma1 == (1 << 17)) ? 18 : 20;
    const size_t byte_len = static_cast<size_t>(32 * bits);
    std::vector<uint8_t> buf(byte_len);
    y.resize(static_cast<size_t>(l));
    for (int32_t r = 0; r < l; ++r) {
        uint8_t seed[66];
        std::memcpy(seed, rho_pp, 64);
        const uint16_t idx = static_cast<uint16_t>(kappa + static_cast<uint16_t>(r));
        seed[64] = static_cast<uint8_t>(idx & 0xFFU);
        seed[65] = static_cast<uint8_t>((idx >> 8) & 0xFFU);
        qshield_internal::shake256(seed, 66, buf.data(), byte_len);

        uint32_t raw[256];
        bit_unpack_u32(buf.data(), bits, raw);
        for (size_t i = 0; i < 256; ++i) {
            y[static_cast<size_t>(r)][i] = gamma1 - static_cast<int32_t>(raw[i]);
        }
    }
}

void dsa_sample_in_ball(const uint8_t* ctilde, int32_t ctilde_len, int32_t tau, DsaPoly& c) {
    c.fill(0);
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(ctilde, static_cast<size_t>(ctilde_len));
    sp.finalize();

    uint8_t buf[136];
    sp.squeeze(buf, sizeof(buf));
    uint64_t signs = 0ULL;
    for (int i = 0; i < 8; ++i) {
        signs |= (static_cast<uint64_t>(buf[i]) << (8 * i));
    }
    size_t pos = 8;

    for (int i = 256 - tau; i < 256; ++i) {
        uint8_t j = 0;
        for (;;) {
            if (pos == sizeof(buf)) {
                sp.squeeze(buf, sizeof(buf));
                pos = 0;
            }
            j = buf[pos++];
            if (j <= static_cast<uint8_t>(i)) break;
        }
        c[static_cast<size_t>(i)] = c[static_cast<size_t>(j)];
        c[static_cast<size_t>(j)] = (signs & 1ULL) ? -1 : 1;
        signs >>= 1;
    }
}

// ============================================================================
// FIPS 204 Serialization (pk, sk, w1, sig)
// ============================================================================

void encode_pk(const DsaParams& p, const uint8_t rho[32], const std::vector<DsaPoly>& t1, uint8_t* pk) {
    std::memcpy(pk, rho, 32);
    for (int32_t i = 0; i < p.k; ++i) {
        uint32_t vals[256];
        for (size_t c = 0; c < 256; ++c) {
            vals[c] = static_cast<uint32_t>(t1[static_cast<size_t>(i)][c]);
        }
        bit_pack_u32(vals, 10, pk + 32U + static_cast<size_t>(i) * 320U);
    }
}

void decode_pk(const DsaParams& p, const uint8_t* pk, uint8_t rho[32], std::vector<DsaPoly>& t1) {
    std::memcpy(rho, pk, 32);
    t1.resize(static_cast<size_t>(p.k));
    for (int32_t i = 0; i < p.k; ++i) {
        uint32_t vals[256];
        bit_unpack_u32(pk + 32U + static_cast<size_t>(i) * 320U, 10, vals);
        for (size_t c = 0; c < 256; ++c) {
            t1[static_cast<size_t>(i)][c] = static_cast<int32_t>(vals[c]);
        }
    }
}

void encode_sk(
    const DsaParams& p,
    const uint8_t rho[32],
    const uint8_t key_k[32],
    const uint8_t tr[64],
    const std::vector<DsaPoly>& s1,
    const std::vector<DsaPoly>& s2,
    const std::vector<DsaPoly>& t0,
    uint8_t* sk
) {
    size_t off = 0;
    std::memcpy(sk + off, rho, 32); off += 32;
    std::memcpy(sk + off, key_k, 32); off += 32;
    std::memcpy(sk + off, tr, 64); off += 64;

    const int32_t eta_bits = (p.eta == 2) ? 3 : 4;
    const size_t eta_stride = static_cast<size_t>(32 * eta_bits);
    for (int32_t i = 0; i < p.l; ++i) {
        uint32_t vals[256];
        for (size_t c = 0; c < 256; ++c) {
            vals[c] = static_cast<uint32_t>(p.eta - s1[static_cast<size_t>(i)][c]);
        }
        bit_pack_u32(vals, eta_bits, sk + off);
        off += eta_stride;
    }
    for (int32_t i = 0; i < p.k; ++i) {
        uint32_t vals[256];
        for (size_t c = 0; c < 256; ++c) {
            vals[c] = static_cast<uint32_t>(p.eta - s2[static_cast<size_t>(i)][c]);
        }
        bit_pack_u32(vals, eta_bits, sk + off);
        off += eta_stride;
    }
    for (int32_t i = 0; i < p.k; ++i) {
        uint32_t vals[256];
        for (size_t c = 0; c < 256; ++c) {
            vals[c] = static_cast<uint32_t>((1 << (D_DROP - 1)) - t0[static_cast<size_t>(i)][c]);
        }
        bit_pack_u32(vals, 13, sk + off);
        off += 416U;
    }
}

void decode_sk(
    const DsaParams& p,
    const uint8_t* sk,
    uint8_t rho[32],
    uint8_t key_k[32],
    uint8_t tr[64],
    std::vector<DsaPoly>& s1,
    std::vector<DsaPoly>& s2,
    std::vector<DsaPoly>& t0
) {
    size_t off = 0;
    std::memcpy(rho, sk + off, 32); off += 32;
    std::memcpy(key_k, sk + off, 32); off += 32;
    std::memcpy(tr, sk + off, 64); off += 64;

    const int32_t eta_bits = (p.eta == 2) ? 3 : 4;
    const size_t eta_stride = static_cast<size_t>(32 * eta_bits);
    s1.resize(static_cast<size_t>(p.l));
    s2.resize(static_cast<size_t>(p.k));
    t0.resize(static_cast<size_t>(p.k));

    for (int32_t i = 0; i < p.l; ++i) {
        uint32_t vals[256];
        bit_unpack_u32(sk + off, eta_bits, vals);
        for (size_t c = 0; c < 256; ++c) {
            s1[static_cast<size_t>(i)][c] = p.eta - static_cast<int32_t>(vals[c]);
        }
        off += eta_stride;
    }
    for (int32_t i = 0; i < p.k; ++i) {
        uint32_t vals[256];
        bit_unpack_u32(sk + off, eta_bits, vals);
        for (size_t c = 0; c < 256; ++c) {
            s2[static_cast<size_t>(i)][c] = p.eta - static_cast<int32_t>(vals[c]);
        }
        off += eta_stride;
    }
    for (int32_t i = 0; i < p.k; ++i) {
        uint32_t vals[256];
        bit_unpack_u32(sk + off, 13, vals);
        for (size_t c = 0; c < 256; ++c) {
            t0[static_cast<size_t>(i)][c] = (1 << (D_DROP - 1)) - static_cast<int32_t>(vals[c]);
        }
        off += 416U;
    }
}

void encode_w1(const DsaParams& p, const std::vector<DsaPoly>& w1, std::vector<uint8_t>& out) {
    const int32_t bits = (p.gamma2 == (Q_DSA - 1) / 88) ? 6 : 4;
    const size_t stride = static_cast<size_t>(32 * bits);
    out.resize(static_cast<size_t>(p.k) * stride);
    for (int32_t i = 0; i < p.k; ++i) {
        uint32_t vals[256];
        for (size_t c = 0; c < 256; ++c) {
            vals[c] = static_cast<uint32_t>(w1[static_cast<size_t>(i)][c]);
        }
        bit_pack_u32(vals, bits, out.data() + static_cast<size_t>(i) * stride);
    }
}

void encode_sig(
    const DsaParams& p,
    const uint8_t* ctilde,
    const std::vector<DsaPoly>& z,
    const std::vector<std::array<uint8_t, 256>>& h,
    uint8_t* sig
) {
    size_t off = 0;
    std::memcpy(sig + off, ctilde, static_cast<size_t>(p.ctilde_bytes));
    off += static_cast<size_t>(p.ctilde_bytes);

    const int32_t z_bits = (p.gamma1 == (1 << 17)) ? 18 : 20;
    const size_t z_stride = static_cast<size_t>(32 * z_bits);
    for (int32_t i = 0; i < p.l; ++i) {
        uint32_t vals[256];
        for (size_t c = 0; c < 256; ++c) {
            vals[c] = static_cast<uint32_t>(p.gamma1 - z[static_cast<size_t>(i)][c]);
        }
        bit_pack_u32(vals, z_bits, sig + off);
        off += z_stride;
    }

    // HintBitPack
    std::memset(sig + off, 0, static_cast<size_t>(p.omega + p.k));
    int32_t idx = 0;
    for (int32_t i = 0; i < p.k; ++i) {
        for (size_t c = 0; c < 256; ++c) {
            if (h[static_cast<size_t>(i)][c] != 0U) {
                sig[off + static_cast<size_t>(idx++)] = static_cast<uint8_t>(c);
            }
        }
        sig[off + static_cast<size_t>(p.omega + i)] = static_cast<uint8_t>(idx);
    }
}

bool decode_sig(
    const DsaParams& p,
    const uint8_t* sig,
    uint8_t* ctilde_out,
    std::vector<DsaPoly>& z,
    std::vector<std::array<uint8_t, 256>>& h
) {
    size_t off = 0;
    std::memcpy(ctilde_out, sig + off, static_cast<size_t>(p.ctilde_bytes));
    off += static_cast<size_t>(p.ctilde_bytes);

    const int32_t z_bits = (p.gamma1 == (1 << 17)) ? 18 : 20;
    const size_t z_stride = static_cast<size_t>(32 * z_bits);
    z.resize(static_cast<size_t>(p.l));
    for (int32_t i = 0; i < p.l; ++i) {
        uint32_t vals[256];
        bit_unpack_u32(sig + off, z_bits, vals);
        for (size_t c = 0; c < 256; ++c) {
            z[static_cast<size_t>(i)][c] = p.gamma1 - static_cast<int32_t>(vals[c]);
        }
        off += z_stride;
    }

    // HintBitUnpack (strict FIPS 204 Algorithm 21 check!)
    h.assign(static_cast<size_t>(p.k), std::array<uint8_t, 256>{});
    int32_t idx = 0;
    for (int32_t i = 0; i < p.k; ++i) {
        const int32_t limit = static_cast<int32_t>(sig[off + static_cast<size_t>(p.omega + i)]);
        if (limit < idx || limit > p.omega) return false;
        const int32_t first = idx;
        while (idx < limit) {
            if (idx > first && sig[off + static_cast<size_t>(idx)] <= sig[off + static_cast<size_t>(idx - 1)]) {
                return false;
            }
            h[static_cast<size_t>(i)][sig[off + static_cast<size_t>(idx)]] = 1U;
            ++idx;
        }
    }
    for (int32_t i = idx; i < p.omega; ++i) {
        if (sig[off + static_cast<size_t>(i)] != 0U) return false;
    }
    return true;
}

void compute_mu(const uint8_t tr[64], const uint8_t* msg, size_t msg_len, uint8_t mu[64]) {
    // Pure ML-DSA FIPS 204 domain separation: M' = 0x00 || 0x00 || msg (empty ctx)
    const uint8_t dom[2] = {0x00U, 0x00U};
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(tr, 64);
    sp.absorb(dom, 2);
    if (msg && msg_len > 0U) sp.absorb(msg, msg_len);
    sp.squeeze(mu, 64);
}

int32_t poly_vec_inf_norm(const std::vector<DsaPoly>& v) {
    int32_t mx = 0;
    for (const auto& p : v) {
        for (size_t i = 0; i < 256; ++i) {
            const int32_t c = mod_centered_q(p[i]);
            const int32_t a = c < 0 ? -c : c;
            if (a > mx) mx = a;
        }
    }
    return mx;
}

} // namespace

// ============================================================================
// Public C ABI Exports (Engine 3: ML-DSA FIPS 204)
// ============================================================================

QS_API int32_t qs_mldsa_sizes(
    int32_t variant,
    int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes
) {
    DsaParams p{};
    if (!get_dsa_params(variant, p)) return QS_ERR_INVALID_ARG;
    if (pk_bytes) *pk_bytes = p.pk_bytes;
    if (sk_bytes) *sk_bytes = p.sk_bytes;
    if (sig_bytes) *sig_bytes = p.sig_bytes;
    return QS_OK;
}

QS_API int32_t qs_mldsa_keygen(
    int32_t variant,
    const uint8_t* seed32_opt,
    uint8_t* pk, int32_t pk_cap,
    uint8_t* sk, int32_t sk_cap
) {
    DsaParams p{};
    if (!get_dsa_params(variant, p) || !pk || !sk) return QS_ERR_INVALID_ARG;
    if (pk_cap < p.pk_bytes || sk_cap < p.sk_bytes) return QS_ERR_BUFFER_TOO_SMALL;

    uint8_t xi[34];
    if (seed32_opt) {
        std::memcpy(xi, seed32_opt, 32);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(xi, 32);
        if (rc != QS_OK) return rc;
    }
    xi[32] = static_cast<uint8_t>(p.k);
    xi[33] = static_cast<uint8_t>(p.l);

    uint8_t expanded[128];
    qshield_internal::shake256(xi, 34, expanded, 128);
    const uint8_t* rho = expanded;
    const uint8_t* rho_prime = expanded + 32;
    const uint8_t* key_k = expanded + 96;

    std::vector<DsaPoly> a_hat(static_cast<size_t>(p.k * p.l));
    for (int32_t i = 0; i < p.k; ++i) {
        for (int32_t j = 0; j < p.l; ++j) {
            dsa_sample_ntt(rho, static_cast<uint8_t>(j), static_cast<uint8_t>(i),
                           a_hat[static_cast<size_t>(i * p.l + j)]);
        }
    }

    std::vector<DsaPoly> s1(static_cast<size_t>(p.l));
    std::vector<DsaPoly> s1_hat(static_cast<size_t>(p.l));
    std::vector<DsaPoly> s2(static_cast<size_t>(p.k));
    uint16_t nonce = 0;
    for (int32_t i = 0; i < p.l; ++i) {
        dsa_sample_eta(rho_prime, nonce++, p.eta, s1[static_cast<size_t>(i)]);
        s1_hat[static_cast<size_t>(i)] = s1[static_cast<size_t>(i)];
        dsa_ntt(s1_hat[static_cast<size_t>(i)]);
    }
    for (int32_t i = 0; i < p.k; ++i) {
        dsa_sample_eta(rho_prime, nonce++, p.eta, s2[static_cast<size_t>(i)]);
    }

    std::vector<DsaPoly> t1(static_cast<size_t>(p.k));
    std::vector<DsaPoly> t0(static_cast<size_t>(p.k));
    for (int32_t i = 0; i < p.k; ++i) {
        DsaPoly ti{};
        for (int32_t j = 0; j < p.l; ++j) {
            dsa_pointwise_mul_acc(a_hat[static_cast<size_t>(i * p.l + j)], s1_hat[static_cast<size_t>(j)], ti);
        }
        dsa_inv_ntt(ti);
        for (size_t c = 0; c < 256; ++c) {
            const int32_t val = mod_pos_q(ti[c] + s2[static_cast<size_t>(i)][c]);
            power2round(val, t1[static_cast<size_t>(i)][c], t0[static_cast<size_t>(i)][c]);
        }
    }

    encode_pk(p, rho, t1, pk);
    uint8_t tr[64];
    qshield_internal::shake256(pk, static_cast<size_t>(p.pk_bytes), tr, 64);
    encode_sk(p, rho, key_k, tr, s1, s2, t0, sk);

    qshield_internal::ct_secure_zero(xi, sizeof(xi));
    qshield_internal::ct_secure_zero(expanded, sizeof(expanded));
    return QS_OK;
}

QS_API int32_t qs_mldsa_sign(
    int32_t variant,
    const uint8_t* sk, int32_t sk_len,
    const uint8_t* msg, size_t msg_len,
    const uint8_t* rnd32_opt,
    uint8_t* sig, int32_t sig_cap,
    int32_t* out_sig_len
) {
    DsaParams p{};
    if (!get_dsa_params(variant, p) || !sk || !sig) return QS_ERR_INVALID_ARG;
    if (msg_len > 0U && !msg) return QS_ERR_INVALID_ARG;
    if (sk_len != p.sk_bytes) return QS_ERR_INVALID_ARG;
    if (sig_cap < p.sig_bytes) return QS_ERR_BUFFER_TOO_SMALL;

    uint8_t rho[32], key_k[32], tr[64];
    std::vector<DsaPoly> s1, s2, t0;
    decode_sk(p, sk, rho, key_k, tr, s1, s2, t0);

    std::vector<DsaPoly> a_hat(static_cast<size_t>(p.k * p.l));
    for (int32_t i = 0; i < p.k; ++i) {
        for (int32_t j = 0; j < p.l; ++j) {
            dsa_sample_ntt(rho, static_cast<uint8_t>(j), static_cast<uint8_t>(i),
                           a_hat[static_cast<size_t>(i * p.l + j)]);
        }
    }

    for (int32_t i = 0; i < p.l; ++i) dsa_ntt(s1[static_cast<size_t>(i)]);
    for (int32_t i = 0; i < p.k; ++i) {
        dsa_ntt(s2[static_cast<size_t>(i)]);
        dsa_ntt(t0[static_cast<size_t>(i)]);
    }

    uint8_t mu[64];
    compute_mu(tr, msg, msg_len, mu);

    uint8_t rnd[32];
    if (rnd32_opt) {
        std::memcpy(rnd, rnd32_opt, 32);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(rnd, 32);
        if (rc != QS_OK) return rc;
    }

    uint8_t rpp_in[128];
    std::memcpy(rpp_in, key_k, 32);
    std::memcpy(rpp_in + 32, rnd, 32);
    std::memcpy(rpp_in + 64, mu, 64);
    uint8_t rho_pp[64];
    qshield_internal::shake256(rpp_in, 128, rho_pp, 64);

    uint16_t kappa = 0;
    std::vector<DsaPoly> y, y_hat, w(static_cast<size_t>(p.k)), w1(static_cast<size_t>(p.k));
    std::vector<DsaPoly> z(static_cast<size_t>(p.l)), cs2(static_cast<size_t>(p.k)), ct0(static_cast<size_t>(p.k));
    std::vector<std::array<uint8_t, 256>> h(static_cast<size_t>(p.k));
    std::vector<uint8_t> w1_bytes;
    uint8_t ctilde[64];

    for (int attempt = 0; attempt < 1024; ++attempt) {
        dsa_expand_mask(rho_pp, kappa, p.l, p.gamma1, y);
        kappa = static_cast<uint16_t>(kappa + static_cast<uint16_t>(p.l));

        y_hat = y;
        for (int32_t j = 0; j < p.l; ++j) dsa_ntt(y_hat[static_cast<size_t>(j)]);

        for (int32_t i = 0; i < p.k; ++i) {
            w[static_cast<size_t>(i)].fill(0);
            for (int32_t j = 0; j < p.l; ++j) {
                dsa_pointwise_mul_acc(a_hat[static_cast<size_t>(i * p.l + j)], y_hat[static_cast<size_t>(j)], w[static_cast<size_t>(i)]);
            }
            dsa_inv_ntt(w[static_cast<size_t>(i)]);
            for (size_t c = 0; c < 256; ++c) {
                w1[static_cast<size_t>(i)][c] = high_bits(w[static_cast<size_t>(i)][c], p.gamma2);
            }
        }

        encode_w1(p, w1, w1_bytes);
        qshield_internal::KeccakSponge sp;
        sp.init(136U, 0x1FU);
        sp.absorb(mu, 64);
        sp.absorb(w1_bytes.data(), w1_bytes.size());
        sp.squeeze(ctilde, static_cast<size_t>(p.ctilde_bytes));

        DsaPoly c_poly{};
        dsa_sample_in_ball(ctilde, p.ctilde_bytes, p.tau, c_poly);
        dsa_ntt(c_poly);

        bool reject = false;
        for (int32_t j = 0; j < p.l; ++j) {
            DsaPoly cs1{};
            dsa_pointwise_mul_acc(c_poly, s1[static_cast<size_t>(j)], cs1);
            dsa_inv_ntt(cs1);
            for (size_t c = 0; c < 256; ++c) {
                const int32_t zval = mod_centered_q(y[static_cast<size_t>(j)][c] + cs1[c]);
                z[static_cast<size_t>(j)][c] = zval;
                if (std::abs(zval) >= p.gamma1 - p.beta) reject = true;
            }
        }
        if (reject) continue;

        for (int32_t i = 0; i < p.k; ++i) {
            cs2[static_cast<size_t>(i)].fill(0);
            dsa_pointwise_mul_acc(c_poly, s2[static_cast<size_t>(i)], cs2[static_cast<size_t>(i)]);
            dsa_inv_ntt(cs2[static_cast<size_t>(i)]);
            for (size_t c = 0; c < 256; ++c) {
                const int32_t r0 = low_bits(w[static_cast<size_t>(i)][c] - cs2[static_cast<size_t>(i)][c], p.gamma2);
                if (std::abs(r0) >= p.gamma2 - p.beta) reject = true;
            }
        }
        if (reject) continue;

        int32_t hint_weight = 0;
        for (int32_t i = 0; i < p.k; ++i) {
            ct0[static_cast<size_t>(i)].fill(0);
            dsa_pointwise_mul_acc(c_poly, t0[static_cast<size_t>(i)], ct0[static_cast<size_t>(i)]);
            dsa_inv_ntt(ct0[static_cast<size_t>(i)]);
            for (size_t c = 0; c < 256; ++c) {
                const int32_t ct0_c = mod_centered_q(ct0[static_cast<size_t>(i)][c]);
                if (std::abs(ct0_c) >= p.gamma2) reject = true;
                const int32_t r_val = mod_pos_q(w[static_cast<size_t>(i)][c] - cs2[static_cast<size_t>(i)][c] + ct0_c);
                const uint8_t hb = make_hint(-ct0_c, r_val, p.gamma2);
                h[static_cast<size_t>(i)][c] = hb;
                hint_weight += static_cast<int32_t>(hb);
            }
        }
        if (reject || hint_weight > p.omega) continue;

        encode_sig(p, ctilde, z, h, sig);
        if (out_sig_len) *out_sig_len = p.sig_bytes;

        qshield_internal::ct_secure_zero(key_k, sizeof(key_k));
        qshield_internal::ct_secure_zero(rnd, sizeof(rnd));
        qshield_internal::ct_secure_zero(rpp_in, sizeof(rpp_in));
        qshield_internal::ct_secure_zero(rho_pp, sizeof(rho_pp));
        return QS_OK;
    }

    qshield_internal::ct_secure_zero(key_k, sizeof(key_k));
    qshield_internal::ct_secure_zero(rnd, sizeof(rnd));
    qshield_internal::ct_secure_zero(rho_pp, sizeof(rho_pp));
    return QS_ERR_CRYPTO;
}

QS_API int32_t qs_mldsa_verify(
    int32_t variant,
    const uint8_t* pk, int32_t pk_len,
    const uint8_t* msg, size_t msg_len,
    const uint8_t* sig, int32_t sig_len
) {
    DsaParams p{};
    if (!get_dsa_params(variant, p) || !pk || !sig) return QS_ERR_INVALID_ARG;
    if (msg_len > 0U && !msg) return QS_ERR_INVALID_ARG;
    if (pk_len != p.pk_bytes) return QS_ERR_INVALID_ARG;
    if (sig_len != p.sig_bytes) return 0; // wrong sig length -> invalid signature

    uint8_t rho[32];
    std::vector<DsaPoly> t1;
    decode_pk(p, pk, rho, t1);

    uint8_t ctilde[64];
    std::vector<DsaPoly> z;
    std::vector<std::array<uint8_t, 256>> h;
    if (!decode_sig(p, sig, ctilde, z, h)) {
        return 0;
    }

    if (poly_vec_inf_norm(z) >= p.gamma1 - p.beta) {
        return 0;
    }

    uint8_t tr[64];
    qshield_internal::shake256(pk, static_cast<size_t>(p.pk_bytes), tr, 64);
    uint8_t mu[64];
    compute_mu(tr, msg, msg_len, mu);

    DsaPoly c_poly{};
    dsa_sample_in_ball(ctilde, p.ctilde_bytes, p.tau, c_poly);
    dsa_ntt(c_poly);

    std::vector<DsaPoly> a_hat(static_cast<size_t>(p.k * p.l));
    for (int32_t i = 0; i < p.k; ++i) {
        for (int32_t j = 0; j < p.l; ++j) {
            dsa_sample_ntt(rho, static_cast<uint8_t>(j), static_cast<uint8_t>(i),
                           a_hat[static_cast<size_t>(i * p.l + j)]);
        }
    }

    for (int32_t j = 0; j < p.l; ++j) dsa_ntt(z[static_cast<size_t>(j)]);

    std::vector<DsaPoly> w1_prime(static_cast<size_t>(p.k));
    for (int32_t i = 0; i < p.k; ++i) {
        DsaPoly az{};
        for (int32_t j = 0; j < p.l; ++j) {
            dsa_pointwise_mul_acc(a_hat[static_cast<size_t>(i * p.l + j)], z[static_cast<size_t>(j)], az);
        }
        DsaPoly t1_shifted{};
        for (size_t c = 0; c < 256; ++c) {
            t1_shifted[c] = mod_pos_q(t1[static_cast<size_t>(i)][c] << D_DROP);
        }
        dsa_ntt(t1_shifted);

        DsaPoly ct1{};
        dsa_pointwise_mul_acc(c_poly, t1_shifted, ct1);

        DsaPoly w_approx{};
        for (size_t c = 0; c < 256; ++c) {
            w_approx[c] = mod_pos_q(az[c] - ct1[c]);
        }
        dsa_inv_ntt(w_approx);

        for (size_t c = 0; c < 256; ++c) {
            w1_prime[static_cast<size_t>(i)][c] = use_hint(h[static_cast<size_t>(i)][c], w_approx[c], p.gamma2);
        }
    }

    std::vector<uint8_t> w1_bytes;
    encode_w1(p, w1_prime, w1_bytes);
    uint8_t ctilde_prime[64];
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(mu, 64);
    sp.absorb(w1_bytes.data(), w1_bytes.size());
    sp.squeeze(ctilde_prime, static_cast<size_t>(p.ctilde_bytes));

    return qshield_internal::ct_memcmp_eq(ctilde, ctilde_prime, static_cast<size_t>(p.ctilde_bytes)) ? 1 : 0;
}

QS_API int32_t qs_mldsa_batch_bench(
    int32_t variant,
    int32_t iterations,
    int32_t num_threads,
    double* out_keygen_ops_s,
    double* out_sign_ops_s,
    double* out_verify_ops_s,
    double* out_avg_sign_us,
    double* out_avg_verify_us,
    int32_t* out_valid_passed,
    int32_t* out_tamper_rejected
) {
    DsaParams p{};
    if (!get_dsa_params(variant, p) || iterations <= 0) return QS_ERR_INVALID_ARG;
    const int32_t iters = iterations > 2000 ? 2000 : iterations;

#ifdef _OPENMP
    const int prev_threads = omp_get_max_threads();
    const int eff_threads = (num_threads > 0) ? num_threads : prev_threads;
    omp_set_num_threads(eff_threads);
#else
    (void)num_threads;
#endif

    std::vector<uint8_t> pks(static_cast<size_t>(iters) * static_cast<size_t>(p.pk_bytes));
    std::vector<uint8_t> sks(static_cast<size_t>(iters) * static_cast<size_t>(p.sk_bytes));
    std::vector<uint8_t> sigs(static_cast<size_t>(iters) * static_cast<size_t>(p.sig_bytes));
    std::vector<int32_t> verify_res(static_cast<size_t>(iters), 0);

    std::vector<uint8_t> seeds(static_cast<size_t>(iters) * 64U);
    uint8_t master[16] = {0x4D, 0x4C, 0x44, 0x53, 0x41, 0x20, 0x51, 0x53};
    qshield_internal::shake256(master, sizeof(master), seeds.data(), seeds.size());

    const uint8_t sample_msg[] = "QShield PQC Enterprise FIPS-204 ML-DSA Benchmark Payload v1.0";
    const size_t msg_len = sizeof(sample_msg) - 1U;

    using Clock = std::chrono::steady_clock;

    const auto t0 = Clock::now();
    #pragma omp parallel for schedule(static) if(iters >= 2)
    for (int32_t i = 0; i < iters; ++i) {
        qs_mldsa_keygen(
            variant,
            seeds.data() + static_cast<size_t>(i) * 64U,
            pks.data() + static_cast<size_t>(i) * static_cast<size_t>(p.pk_bytes), p.pk_bytes,
            sks.data() + static_cast<size_t>(i) * static_cast<size_t>(p.sk_bytes), p.sk_bytes
        );
    }
    const auto t1 = Clock::now();

    #pragma omp parallel for schedule(static) if(iters >= 2)
    for (int32_t i = 0; i < iters; ++i) {
        int32_t slen = 0;
        qs_mldsa_sign(
            variant,
            sks.data() + static_cast<size_t>(i) * static_cast<size_t>(p.sk_bytes), p.sk_bytes,
            sample_msg, msg_len,
            seeds.data() + static_cast<size_t>(i) * 64U + 32U,
            sigs.data() + static_cast<size_t>(i) * static_cast<size_t>(p.sig_bytes), p.sig_bytes,
            &slen
        );
    }
    const auto t2 = Clock::now();

    #pragma omp parallel for schedule(static) if(iters >= 2)
    for (int32_t i = 0; i < iters; ++i) {
        verify_res[static_cast<size_t>(i)] = qs_mldsa_verify(
            variant,
            pks.data() + static_cast<size_t>(i) * static_cast<size_t>(p.pk_bytes), p.pk_bytes,
            sample_msg, msg_len,
            sigs.data() + static_cast<size_t>(i) * static_cast<size_t>(p.sig_bytes), p.sig_bytes
        );
    }
    const auto t3 = Clock::now();

    int32_t valid_count = 0;
    for (int32_t i = 0; i < iters; ++i) {
        if (verify_res[static_cast<size_t>(i)] == 1) ++valid_count;
    }

    // Tamper test: flip 1 bit in message and 1 bit in signature
    uint8_t bad_msg[sizeof(sample_msg)];
    std::memcpy(bad_msg, sample_msg, sizeof(sample_msg));
    bad_msg[0] ^= 0x01U;
    const int32_t r_bad_msg = qs_mldsa_verify(variant, pks.data(), p.pk_bytes, bad_msg, msg_len, sigs.data(), p.sig_bytes);

    std::vector<uint8_t> bad_sig(sigs.begin(), sigs.begin() + p.sig_bytes);
    bad_sig[0] ^= 0x01U;
    const int32_t r_bad_sig = qs_mldsa_verify(variant, pks.data(), p.pk_bytes, sample_msg, msg_len, bad_sig.data(), p.sig_bytes);

    const int32_t tamper_rejected = (r_bad_msg == 0 && r_bad_sig == 0) ? 1 : 0;

#ifdef _OPENMP
    omp_set_num_threads(prev_threads);
#endif

    const double kg_s = std::chrono::duration<double>(t1 - t0).count();
    const double sgn_s = std::chrono::duration<double>(t2 - t1).count();
    const double ver_s = std::chrono::duration<double>(t3 - t2).count();
    const double safe_kg = kg_s > 1e-9 ? kg_s : 1e-9;
    const double safe_sgn = sgn_s > 1e-9 ? sgn_s : 1e-9;
    const double safe_ver = ver_s > 1e-9 ? ver_s : 1e-9;

    if (out_keygen_ops_s) *out_keygen_ops_s = static_cast<double>(iters) / safe_kg;
    if (out_sign_ops_s) *out_sign_ops_s = static_cast<double>(iters) / safe_sgn;
    if (out_verify_ops_s) *out_verify_ops_s = static_cast<double>(iters) / safe_ver;
    if (out_avg_sign_us) *out_avg_sign_us = (sgn_s * 1e6) / static_cast<double>(iters);
    if (out_avg_verify_us) *out_avg_verify_us = (ver_s * 1e6) / static_cast<double>(iters);
    if (out_valid_passed) *out_valid_passed = (valid_count == iters) ? 1 : 0;
    if (out_tamper_rejected) *out_tamper_rejected = tamper_rejected;

    return QS_OK;
}
