// QShield PQC Enterprise v1.0 — Engine 2: NIST FIPS 203 ML-KEM-512 / 768 / 1024
// Exact q=3329, n=256, zeta=17 AVX2+OpenMP Montgomery NTT/INTT, K-PKE, and
// Fujisaki-Okamoto transform with constant-time implicit rejection.

#include "qshield_export.h"

#include <array>
#include <chrono>
#include <cstring>
#include <vector>

#if defined(__AVX2__)
#include <immintrin.h>
#endif

#ifdef _OPENMP
#include <omp.h>
#endif

namespace {

constexpr int16_t Q_KEM = 3329;
constexpr int16_t QINV_KEM = -3327;       // 3329 * (-3327) == 1 mod 2^16
constexpr int16_t R2_MOD_Q = 1353;        // 2^32 mod 3329

constexpr int32_t pow_mod_kem(int64_t base, int32_t exp) {
    int64_t res = 1;
    base %= Q_KEM;
    while (exp > 0) {
        if (exp & 1) res = (res * base) % Q_KEM;
        base = (base * base) % Q_KEM;
        exp >>= 1;
    }
    return static_cast<int32_t>(res);
}

constexpr int32_t bitrev7(int32_t x) {
    int32_t r = 0;
    for (int i = 0; i < 7; ++i) {
        r = (r << 1) | (x & 1);
        x >>= 1;
    }
    return r;
}

constexpr int16_t to_mont_centered(int32_t x) {
    int32_t v = static_cast<int32_t>((static_cast<int64_t>(x) * 65536LL) % Q_KEM);
    if (v > Q_KEM / 2) v -= Q_KEM;
    return static_cast<int16_t>(v);
}

constexpr int16_t INV128_MONT = to_mont_centered(3303); // (3303 * 2^16) mod 3329 centered

struct KemParams {
    int32_t variant;
    int32_t k;
    int32_t eta1;
    int32_t eta2;
    int32_t du;
    int32_t dv;
    int32_t pk_bytes;
    int32_t sk_bytes;
    int32_t ct_bytes;
};

bool get_kem_params(int32_t variant, KemParams& p) {
    if (variant == 512) {
        p = {512, 2, 3, 2, 10, 4, 800, 1632, 768};
        return true;
    }
    if (variant == 768) {
        p = {768, 3, 2, 2, 10, 4, 1184, 2400, 1088};
        return true;
    }
    if (variant == 1024) {
        p = {1024, 4, 2, 2, 11, 5, 1568, 3168, 1568};
        return true;
    }
    return false;
}

struct KemNttTables {
    std::array<int16_t, 128> zetas_mont{};
    std::array<int16_t, 128> gammas_mont{};
    constexpr KemNttTables() {
        for (int i = 0; i < 128; ++i) {
            const int32_t br = bitrev7(i);
            zetas_mont[static_cast<size_t>(i)] = to_mont_centered(pow_mod_kem(17, br));
            gammas_mont[static_cast<size_t>(i)] = to_mont_centered(pow_mod_kem(17, 2 * br + 1));
        }
    }
};

constexpr KemNttTables KEM_T{};

using Poly = std::array<int16_t, 256>;

inline int16_t fqmul_scalar(int16_t a, int16_t b) {
    const int32_t ab = static_cast<int32_t>(a) * static_cast<int32_t>(b);
    const int16_t t = static_cast<int16_t>(static_cast<int16_t>(ab) * QINV_KEM);
    return static_cast<int16_t>((ab - static_cast<int32_t>(t) * Q_KEM) >> 16);
}

inline int16_t barrett_reduce(int16_t a) {
    constexpr int32_t V = 20159; // round(2^26 / 3329)
    const int16_t t = static_cast<int16_t>((V * static_cast<int32_t>(a) + (1 << 25)) >> 26);
    return static_cast<int16_t>(a - t * Q_KEM);
}

inline int16_t canonical_mod_q(int16_t a) {
    int16_t r = barrett_reduce(a);
    r = static_cast<int16_t>(r + ((r >> 15) & Q_KEM));
    r = static_cast<int16_t>(r - Q_KEM);
    r = static_cast<int16_t>(r + ((r >> 15) & Q_KEM));
    return r;
}

#if defined(__AVX2__)
inline __m256i fqmul_avx2(__m256i a, __m256i b) {
    const __m256i qv = _mm256_set1_epi16(Q_KEM);
    const __m256i qinv = _mm256_set1_epi16(QINV_KEM);
    const __m256i lo = _mm256_mullo_epi16(a, b);
    const __m256i hi = _mm256_mulhi_epi16(a, b);
    const __m256i t = _mm256_mullo_epi16(lo, qinv);
    const __m256i tq_hi = _mm256_mulhi_epi16(t, qv);
    return _mm256_sub_epi16(hi, tq_hi);
}

inline __m256i barrett_avx2(__m256i a) {
    const __m256i v = _mm256_set1_epi16(20159);
    const __m256i qv = _mm256_set1_epi16(Q_KEM);
    const __m256i half = _mm256_set1_epi16(512);
    __m256i t = _mm256_mulhi_epi16(a, v);
    t = _mm256_add_epi16(t, half);
    t = _mm256_srai_epi16(t, 10);
    t = _mm256_mullo_epi16(t, qv);
    return _mm256_sub_epi16(a, t);
}
#endif

void poly_ntt(Poly& r) {
    int idx = 1;
    for (int len = 128; len >= 2; len >>= 1) {
        for (int start = 0; start < 256; start += 2 * len) {
            const int16_t zeta = KEM_T.zetas_mont[static_cast<size_t>(idx++)];
#if defined(__AVX2__)
            if (len >= 16) {
                const __m256i vz = _mm256_set1_epi16(zeta);
                for (int j = start; j < start + len; j += 16) {
                    const __m256i a0 = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(r.data() + j));
                    const __m256i a1 = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(r.data() + j + len));
                    const __m256i t = fqmul_avx2(vz, a1);
                    const __m256i sum = _mm256_add_epi16(a0, t);
                    const __m256i diff = _mm256_sub_epi16(a0, t);
                    _mm256_storeu_si256(reinterpret_cast<__m256i*>(r.data() + j), sum);
                    _mm256_storeu_si256(reinterpret_cast<__m256i*>(r.data() + j + len), diff);
                }
            } else
#endif
            {
                for (int j = start; j < start + len; ++j) {
                    const int16_t t = fqmul_scalar(zeta, r[static_cast<size_t>(j + len)]);
                    const int16_t a0 = r[static_cast<size_t>(j)];
                    r[static_cast<size_t>(j + len)] = static_cast<int16_t>(a0 - t);
                    r[static_cast<size_t>(j)] = static_cast<int16_t>(a0 + t);
                }
            }
        }
        if (len == 16) {
#if defined(__AVX2__)
            for (int i = 0; i < 256; i += 16) {
                const __m256i v = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(r.data() + i));
                _mm256_storeu_si256(reinterpret_cast<__m256i*>(r.data() + i), barrett_avx2(v));
            }
#else
            for (int i = 0; i < 256; ++i) r[static_cast<size_t>(i)] = barrett_reduce(r[static_cast<size_t>(i)]);
#endif
        }
    }
    for (int i = 0; i < 256; ++i) {
        r[static_cast<size_t>(i)] = canonical_mod_q(r[static_cast<size_t>(i)]);
    }
}

void poly_inv_ntt(Poly& r) {
    int idx = 127;
    for (int len = 2; len <= 128; len <<= 1) {
        for (int start = 0; start < 256; start += 2 * len) {
            const int16_t zeta = KEM_T.zetas_mont[static_cast<size_t>(idx--)];
#if defined(__AVX2__)
            if (len >= 16) {
                const __m256i vz = _mm256_set1_epi16(zeta);
                for (int j = start; j < start + len; j += 16) {
                    const __m256i a0 = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(r.data() + j));
                    const __m256i a1 = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(r.data() + j + len));
                    const __m256i sum = barrett_avx2(_mm256_add_epi16(a0, a1));
                    const __m256i diff = _mm256_sub_epi16(a1, a0);
                    const __m256i prod = fqmul_avx2(vz, diff);
                    _mm256_storeu_si256(reinterpret_cast<__m256i*>(r.data() + j), sum);
                    _mm256_storeu_si256(reinterpret_cast<__m256i*>(r.data() + j + len), prod);
                }
            } else
#endif
            {
                for (int j = start; j < start + len; ++j) {
                    const int16_t a0 = r[static_cast<size_t>(j)];
                    const int16_t a1 = r[static_cast<size_t>(j + len)];
                    r[static_cast<size_t>(j)] = barrett_reduce(static_cast<int16_t>(a0 + a1));
                    r[static_cast<size_t>(j + len)] = fqmul_scalar(zeta, static_cast<int16_t>(a1 - a0));
                }
            }
        }
    }
#if defined(__AVX2__)
    const __m256i vinv = _mm256_set1_epi16(INV128_MONT);
    for (int i = 0; i < 256; i += 16) {
        const __m256i v = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(r.data() + i));
        _mm256_storeu_si256(reinterpret_cast<__m256i*>(r.data() + i), fqmul_avx2(v, vinv));
    }
#else
    for (int i = 0; i < 256; ++i) {
        r[static_cast<size_t>(i)] = fqmul_scalar(r[static_cast<size_t>(i)], INV128_MONT);
    }
#endif
    for (int i = 0; i < 256; ++i) {
        r[static_cast<size_t>(i)] = canonical_mod_q(r[static_cast<size_t>(i)]);
    }
}

void poly_basemul_acc(const Poly& a, const Poly& b, Poly& acc) {
    for (size_t i = 0; i < 128; ++i) {
        const size_t i2 = i * 2U;
        const int16_t a0 = a[i2], a1 = a[i2 + 1];
        const int16_t b0 = b[i2], b1 = b[i2 + 1];
        const int16_t gamma = KEM_T.gammas_mont[i];
        int16_t r0 = fqmul_scalar(a1, b1);
        r0 = fqmul_scalar(r0, gamma);
        r0 = static_cast<int16_t>(r0 + fqmul_scalar(a0, b0));
        r0 = fqmul_scalar(r0, R2_MOD_Q);

        int16_t r1 = static_cast<int16_t>(fqmul_scalar(a0, b1) + fqmul_scalar(a1, b0));
        r1 = fqmul_scalar(r1, R2_MOD_Q);

        acc[i2] = canonical_mod_q(static_cast<int16_t>(acc[i2] + r0));
        acc[i2 + 1] = canonical_mod_q(static_cast<int16_t>(acc[i2 + 1] + r1));
    }
}

void poly_add(Poly& dst, const Poly& src) {
    for (size_t i = 0; i < 256; ++i) {
        dst[i] = canonical_mod_q(static_cast<int16_t>(dst[i] + src[i]));
    }
}

void poly_sub(Poly& dst, const Poly& a, const Poly& b) {
    for (size_t i = 0; i < 256; ++i) {
        dst[i] = canonical_mod_q(static_cast<int16_t>(a[i] - b[i]));
    }
}

// ============================================================================
// FIPS 203 Sampling, Compression & Bit-Packing
// ============================================================================

void sample_ntt(const uint8_t rho[32], uint8_t j_byte, uint8_t i_byte, Poly& out) {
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
            const uint16_t d1 = static_cast<uint16_t>(buf[pos])
                              | static_cast<uint16_t>((buf[pos + 1] & 0x0FU) << 8);
            const uint16_t d2 = static_cast<uint16_t>(buf[pos + 1] >> 4)
                              | static_cast<uint16_t>(static_cast<uint16_t>(buf[pos + 2]) << 4);
            if (d1 < static_cast<uint16_t>(Q_KEM)) {
                out[count++] = static_cast<int16_t>(d1);
            }
            if (d2 < static_cast<uint16_t>(Q_KEM) && count < 256) {
                out[count++] = static_cast<int16_t>(d2);
            }
        }
    }
}

void sample_poly_cbd(const uint8_t sigma[32], uint8_t nonce, int32_t eta, Poly& out) {
    uint8_t input[33];
    std::memcpy(input, sigma, 32);
    input[32] = nonce;
    uint8_t buf[192]; // max 64 * 3 = 192 bytes
    const size_t buf_len = static_cast<size_t>(64 * eta);
    qshield_internal::shake256(input, 33, buf, buf_len);

    if (eta == 2) {
        for (size_t i = 0; i < 256; ++i) {
            const size_t bit_idx = i * 4U;
            const uint8_t b = buf[bit_idx >> 3];
            const unsigned int sh = static_cast<unsigned int>(bit_idx & 7U);
            const int16_t x = static_cast<int16_t>(((b >> sh) & 1U) + ((b >> (sh + 1U)) & 1U));
            const int16_t y = static_cast<int16_t>(((b >> (sh + 2U)) & 1U) + ((b >> (sh + 3U)) & 1U));
            out[i] = canonical_mod_q(static_cast<int16_t>(x - y));
        }
    } else {
        // eta == 3
        for (size_t i = 0; i < 256; ++i) {
            int16_t x = 0;
            int16_t y = 0;
            for (size_t j = 0; j < 3; ++j) {
                const size_t bx = i * 6U + j;
                const size_t by = i * 6U + 3U + j;
                x = static_cast<int16_t>(x + ((buf[bx >> 3] >> (bx & 7U)) & 1U));
                y = static_cast<int16_t>(y + ((buf[by >> 3] >> (by & 7U)) & 1U));
            }
            out[i] = canonical_mod_q(static_cast<int16_t>(x - y));
        }
    }
}

inline uint16_t compress_d(int16_t x, int32_t d) {
    const uint64_t xu = static_cast<uint64_t>(canonical_mod_q(x));
    const uint64_t num = (xu << static_cast<unsigned int>(d + 1)) + static_cast<uint64_t>(Q_KEM);
    const uint64_t val = num / (2ULL * static_cast<uint64_t>(Q_KEM));
    return static_cast<uint16_t>(val & ((1ULL << static_cast<unsigned int>(d)) - 1ULL));
}

inline int16_t decompress_d(uint16_t y, int32_t d) {
    const uint32_t num = static_cast<uint32_t>(y) * static_cast<uint32_t>(Q_KEM)
                       + (1U << static_cast<unsigned int>(d - 1));
    return static_cast<int16_t>(num >> static_cast<unsigned int>(d));
}

void byte_encode(const uint16_t coeffs[256], int32_t d, uint8_t* out) {
    const size_t total_bytes = static_cast<size_t>(32 * d);
    std::memset(out, 0, total_bytes);
    size_t bit_pos = 0;
    for (size_t i = 0; i < 256; ++i) {
        uint16_t v = coeffs[i];
        for (int32_t b = 0; b < d; ++b) {
            if ((v >> b) & 1U) {
                out[bit_pos >> 3] = static_cast<uint8_t>(out[bit_pos >> 3] | (1U << (bit_pos & 7U)));
            }
            ++bit_pos;
        }
    }
}

void byte_decode(const uint8_t* in, int32_t d, uint16_t coeffs[256]) {
    size_t bit_pos = 0;
    for (size_t i = 0; i < 256; ++i) {
        uint16_t v = 0;
        for (int32_t b = 0; b < d; ++b) {
            const uint16_t bit = static_cast<uint16_t>((in[bit_pos >> 3] >> (bit_pos & 7U)) & 1U);
            v = static_cast<uint16_t>(v | static_cast<uint16_t>(bit << b));
            ++bit_pos;
        }
        coeffs[i] = v;
    }
}

void encode_poly12(const Poly& p, uint8_t out[384]) {
    uint16_t tmp[256];
    for (size_t i = 0; i < 256; ++i) {
        tmp[i] = static_cast<uint16_t>(canonical_mod_q(p[i]));
    }
    byte_encode(tmp, 12, out);
}

bool decode_poly12_checked(const uint8_t in[384], Poly& p, bool check_modulus) {
    uint16_t tmp[256];
    byte_decode(in, 12, tmp);
    for (size_t i = 0; i < 256; ++i) {
        if (check_modulus && tmp[i] >= static_cast<uint16_t>(Q_KEM)) {
            return false;
        }
        p[i] = static_cast<int16_t>(tmp[i] % static_cast<uint16_t>(Q_KEM));
    }
    return true;
}

void kpke_keygen(
    const KemParams& p,
    const uint8_t d_seed[32],
    uint8_t* ek_pke,
    uint8_t* dk_pke
) {
    uint8_t g_in[33];
    std::memcpy(g_in, d_seed, 32);
    g_in[32] = static_cast<uint8_t>(p.k);
    uint8_t g_out[64];
    qshield_internal::sha3_512(g_in, 33, g_out);
    const uint8_t* rho = g_out;
    const uint8_t* sigma = g_out + 32;

    std::vector<Poly> a_hat(static_cast<size_t>(p.k * p.k));
    for (int32_t i = 0; i < p.k; ++i) {
        for (int32_t j = 0; j < p.k; ++j) {
            sample_ntt(rho, static_cast<uint8_t>(j), static_cast<uint8_t>(i),
                       a_hat[static_cast<size_t>(i * p.k + j)]);
        }
    }

    uint8_t nonce = 0;
    std::vector<Poly> s_hat(static_cast<size_t>(p.k));
    std::vector<Poly> e_hat(static_cast<size_t>(p.k));
    for (int32_t i = 0; i < p.k; ++i) {
        sample_poly_cbd(sigma, nonce++, p.eta1, s_hat[static_cast<size_t>(i)]);
        poly_ntt(s_hat[static_cast<size_t>(i)]);
    }
    for (int32_t i = 0; i < p.k; ++i) {
        sample_poly_cbd(sigma, nonce++, p.eta1, e_hat[static_cast<size_t>(i)]);
        poly_ntt(e_hat[static_cast<size_t>(i)]);
    }

    for (int32_t i = 0; i < p.k; ++i) {
        Poly t_i{};
        for (int32_t j = 0; j < p.k; ++j) {
            poly_basemul_acc(a_hat[static_cast<size_t>(i * p.k + j)], s_hat[static_cast<size_t>(j)], t_i);
        }
        poly_add(t_i, e_hat[static_cast<size_t>(i)]);
        encode_poly12(t_i, ek_pke + static_cast<size_t>(i) * 384U);
        encode_poly12(s_hat[static_cast<size_t>(i)], dk_pke + static_cast<size_t>(i) * 384U);
    }
    std::memcpy(ek_pke + static_cast<size_t>(p.k) * 384U, rho, 32);
    qshield_internal::ct_secure_zero(g_out, sizeof(g_out));
}

bool kpke_encrypt(
    const KemParams& p,
    const uint8_t* ek_pke,
    const uint8_t m[32],
    const uint8_t r_seed[32],
    uint8_t* ct_out,
    bool verify_ek_modulus
) {
    std::vector<Poly> t_hat(static_cast<size_t>(p.k));
    for (int32_t i = 0; i < p.k; ++i) {
        if (!decode_poly12_checked(ek_pke + static_cast<size_t>(i) * 384U,
                                   t_hat[static_cast<size_t>(i)], verify_ek_modulus)) {
            return false;
        }
    }
    const uint8_t* rho = ek_pke + static_cast<size_t>(p.k) * 384U;

    std::vector<Poly> a_hat(static_cast<size_t>(p.k * p.k));
    for (int32_t i = 0; i < p.k; ++i) {
        for (int32_t j = 0; j < p.k; ++j) {
            sample_ntt(rho, static_cast<uint8_t>(j), static_cast<uint8_t>(i),
                       a_hat[static_cast<size_t>(i * p.k + j)]);
        }
    }

    uint8_t nonce = 0;
    std::vector<Poly> y_hat(static_cast<size_t>(p.k));
    std::vector<Poly> e1(static_cast<size_t>(p.k));
    Poly e2{};
    for (int32_t i = 0; i < p.k; ++i) {
        sample_poly_cbd(r_seed, nonce++, p.eta1, y_hat[static_cast<size_t>(i)]);
        poly_ntt(y_hat[static_cast<size_t>(i)]);
    }
    for (int32_t i = 0; i < p.k; ++i) {
        sample_poly_cbd(r_seed, nonce++, p.eta2, e1[static_cast<size_t>(i)]);
    }
    sample_poly_cbd(r_seed, nonce++, p.eta2, e2);

    const size_t c1_stride = static_cast<size_t>(32 * p.du);
    for (int32_t i = 0; i < p.k; ++i) {
        Poly u_i{};
        for (int32_t j = 0; j < p.k; ++j) {
            // A^T * y => A_hat[j][i] * y_hat[j]
            poly_basemul_acc(a_hat[static_cast<size_t>(j * p.k + i)], y_hat[static_cast<size_t>(j)], u_i);
        }
        poly_inv_ntt(u_i);
        poly_add(u_i, e1[static_cast<size_t>(i)]);
        uint16_t comp[256];
        for (size_t c = 0; c < 256; ++c) {
            comp[c] = compress_d(u_i[c], p.du);
        }
        byte_encode(comp, p.du, ct_out + static_cast<size_t>(i) * c1_stride);
    }

    Poly v{};
    for (int32_t i = 0; i < p.k; ++i) {
        poly_basemul_acc(t_hat[static_cast<size_t>(i)], y_hat[static_cast<size_t>(i)], v);
    }
    poly_inv_ntt(v);
    poly_add(v, e2);

    uint16_t m_bits[256];
    byte_decode(m, 1, m_bits);
    for (size_t c = 0; c < 256; ++c) {
        v[c] = canonical_mod_q(static_cast<int16_t>(v[c] + decompress_d(m_bits[c], 1)));
    }
    uint16_t v_comp[256];
    for (size_t c = 0; c < 256; ++c) {
        v_comp[c] = compress_d(v[c], p.dv);
    }
    byte_encode(v_comp, p.dv, ct_out + static_cast<size_t>(p.k) * c1_stride);
    return true;
}

void kpke_decrypt(const KemParams& p, const uint8_t* dk_pke, const uint8_t* ct, uint8_t m_out[32]) {
    const size_t c1_stride = static_cast<size_t>(32 * p.du);
    std::vector<Poly> u_hat(static_cast<size_t>(p.k));
    std::vector<Poly> s_hat(static_cast<size_t>(p.k));

    for (int32_t i = 0; i < p.k; ++i) {
        uint16_t comp[256];
        byte_decode(ct + static_cast<size_t>(i) * c1_stride, p.du, comp);
        for (size_t c = 0; c < 256; ++c) {
            u_hat[static_cast<size_t>(i)][c] = decompress_d(comp[c], p.du);
        }
        poly_ntt(u_hat[static_cast<size_t>(i)]);
        decode_poly12_checked(dk_pke + static_cast<size_t>(i) * 384U, s_hat[static_cast<size_t>(i)], false);
    }

    uint16_t v_comp[256];
    byte_decode(ct + static_cast<size_t>(p.k) * c1_stride, p.dv, v_comp);
    Poly v{};
    for (size_t c = 0; c < 256; ++c) {
        v[c] = decompress_d(v_comp[c], p.dv);
    }

    Poly inner{};
    for (int32_t i = 0; i < p.k; ++i) {
        poly_basemul_acc(s_hat[static_cast<size_t>(i)], u_hat[static_cast<size_t>(i)], inner);
    }
    poly_inv_ntt(inner);

    Poly w{};
    poly_sub(w, v, inner);
    uint16_t m_bits[256];
    for (size_t c = 0; c < 256; ++c) {
        m_bits[c] = compress_d(w[c], 1);
    }
    byte_encode(m_bits, 1, m_out);
}

} // namespace

// ============================================================================
// Public C ABI Exports (Engine 2: ML-KEM FIPS 203)
// ============================================================================

QS_API int32_t qs_mlkem_sizes(
    int32_t variant,
    int32_t* pk_bytes, int32_t* sk_bytes,
    int32_t* ct_bytes, int32_t* ss_bytes
) {
    KemParams p{};
    if (!get_kem_params(variant, p)) return QS_ERR_INVALID_ARG;
    if (pk_bytes) *pk_bytes = p.pk_bytes;
    if (sk_bytes) *sk_bytes = p.sk_bytes;
    if (ct_bytes) *ct_bytes = p.ct_bytes;
    if (ss_bytes) *ss_bytes = 32;
    return QS_OK;
}

QS_API int32_t qs_mlkem_keygen(
    int32_t variant,
    const uint8_t* seed64_opt,
    uint8_t* pk, int32_t pk_cap,
    uint8_t* sk, int32_t sk_cap
) {
    KemParams p{};
    if (!get_kem_params(variant, p) || !pk || !sk) return QS_ERR_INVALID_ARG;
    if (pk_cap < p.pk_bytes || sk_cap < p.sk_bytes) return QS_ERR_BUFFER_TOO_SMALL;

    uint8_t seed[64];
    if (seed64_opt) {
        std::memcpy(seed, seed64_opt, 64);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(seed, 64);
        if (rc != QS_OK) return rc;
    }

    const size_t dk_pke_len = static_cast<size_t>(384 * p.k);
    const size_t ek_len = static_cast<size_t>(p.pk_bytes);

    kpke_keygen(p, seed, pk, sk);
    std::memcpy(sk + dk_pke_len, pk, ek_len);
    qshield_internal::sha3_256(pk, ek_len, sk + dk_pke_len + ek_len);
    std::memcpy(sk + dk_pke_len + ek_len + 32U, seed + 32, 32);

    qshield_internal::ct_secure_zero(seed, sizeof(seed));
    return QS_OK;
}

QS_API int32_t qs_mlkem_encaps(
    int32_t variant,
    const uint8_t* pk, int32_t pk_len,
    const uint8_t* rand32_opt,
    uint8_t* ct, int32_t ct_cap,
    uint8_t ss32[32]
) {
    KemParams p{};
    if (!get_kem_params(variant, p) || !pk || !ct || !ss32) return QS_ERR_INVALID_ARG;
    if (pk_len != p.pk_bytes) return QS_ERR_INVALID_ARG;
    if (ct_cap < p.ct_bytes) return QS_ERR_BUFFER_TOO_SMALL;

    uint8_t m[32];
    if (rand32_opt) {
        std::memcpy(m, rand32_opt, 32);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(m, 32);
        if (rc != QS_OK) return rc;
    }

    uint8_t g_in[64];
    std::memcpy(g_in, m, 32);
    qshield_internal::sha3_256(pk, static_cast<size_t>(pk_len), g_in + 32);

    uint8_t kr[64];
    qshield_internal::sha3_512(g_in, 64, kr);

    const bool ok = kpke_encrypt(p, pk, m, kr + 32, ct, true);
    if (!ok) {
        qshield_internal::ct_secure_zero(m, sizeof(m));
        qshield_internal::ct_secure_zero(kr, sizeof(kr));
        return QS_ERR_CRYPTO;
    }
    std::memcpy(ss32, kr, 32);

    qshield_internal::ct_secure_zero(m, sizeof(m));
    qshield_internal::ct_secure_zero(g_in, sizeof(g_in));
    qshield_internal::ct_secure_zero(kr, sizeof(kr));
    return QS_OK;
}

QS_API int32_t qs_mlkem_decaps(
    int32_t variant,
    const uint8_t* sk, int32_t sk_len,
    const uint8_t* ct, int32_t ct_len,
    uint8_t ss32[32]
) {
    KemParams p{};
    if (!get_kem_params(variant, p) || !sk || !ct || !ss32) return QS_ERR_INVALID_ARG;
    if (sk_len != p.sk_bytes || ct_len != p.ct_bytes) return QS_ERR_INVALID_ARG;

    const size_t dk_pke_len = static_cast<size_t>(384 * p.k);
    const size_t ek_len = static_cast<size_t>(p.pk_bytes);
    const uint8_t* dk_pke = sk;
    const uint8_t* ek_pke = sk + dk_pke_len;
    const uint8_t* h_ek = sk + dk_pke_len + ek_len;
    const uint8_t* z = sk + dk_pke_len + ek_len + 32U;

    uint8_t m_prime[32];
    kpke_decrypt(p, dk_pke, ct, m_prime);

    uint8_t g_in[64];
    std::memcpy(g_in, m_prime, 32);
    std::memcpy(g_in + 32, h_ek, 32);
    uint8_t kr_prime[64];
    qshield_internal::sha3_512(g_in, 64, kr_prime);

    // Implicit rejection key: K_bar = SHAKE256(z || c, 32)
    std::vector<uint8_t> j_in(32U + static_cast<size_t>(ct_len));
    std::memcpy(j_in.data(), z, 32);
    std::memcpy(j_in.data() + 32, ct, static_cast<size_t>(ct_len));
    uint8_t k_bar[32];
    qshield_internal::shake256(j_in.data(), j_in.size(), k_bar, 32);

    // Re-encrypt and constant-time compare
    std::vector<uint8_t> ct_prime(static_cast<size_t>(ct_len));
    kpke_encrypt(p, ek_pke, m_prime, kr_prime + 32, ct_prime.data(), false);

    const bool ct_match = qshield_internal::ct_memcmp_eq(ct, ct_prime.data(), static_cast<size_t>(ct_len));
    const uint8_t mask = ct_match ? 0xFFU : 0x00U;
    for (int i = 0; i < 32; ++i) {
        ss32[i] = static_cast<uint8_t>((kr_prime[i] & mask) | (k_bar[i] & static_cast<uint8_t>(~mask)));
    }

    qshield_internal::ct_secure_zero(m_prime, sizeof(m_prime));
    qshield_internal::ct_secure_zero(g_in, sizeof(g_in));
    qshield_internal::ct_secure_zero(kr_prime, sizeof(kr_prime));
    qshield_internal::ct_secure_zero(k_bar, sizeof(k_bar));
    return QS_OK;
}

QS_API int32_t qs_mlkem_batch_bench(
    int32_t variant,
    int32_t iterations,
    int32_t num_threads,
    double* out_keygen_ops_s,
    double* out_encaps_ops_s,
    double* out_decaps_ops_s,
    double* out_ntt_polys_s,
    double* out_avg_latency_us,
    int32_t* out_roundtrip_errors,
    int32_t* out_tamper_rejected
) {
    KemParams p{};
    if (!get_kem_params(variant, p) || iterations <= 0) return QS_ERR_INVALID_ARG;
    const int32_t iters = iterations > 10000 ? 10000 : iterations;

#ifdef _OPENMP
    const int prev_threads = omp_get_max_threads();
    const int eff_threads = (num_threads > 0) ? num_threads : prev_threads;
    omp_set_num_threads(eff_threads);
#else
    (void)num_threads;
#endif

    std::vector<uint8_t> pks(static_cast<size_t>(iters) * static_cast<size_t>(p.pk_bytes));
    std::vector<uint8_t> sks(static_cast<size_t>(iters) * static_cast<size_t>(p.sk_bytes));
    std::vector<uint8_t> cts(static_cast<size_t>(iters) * static_cast<size_t>(p.ct_bytes));
    std::vector<uint8_t> ss_enc(static_cast<size_t>(iters) * 32U);
    std::vector<uint8_t> ss_dec(static_cast<size_t>(iters) * 32U);

    // Deterministic per-iteration seeds for reproducible high-speed parallel benchmark
    std::vector<uint8_t> seeds(static_cast<size_t>(iters) * 96U);
    uint8_t master_seed[32] = {0x51, 0x53, 0x48, 0x49, 0x45, 0x4C, 0x44, 0x01};
    qshield_internal::shake256(master_seed, 32, seeds.data(), seeds.size());

    using Clock = std::chrono::steady_clock;

    const auto t0 = Clock::now();
    #pragma omp parallel for schedule(static) if(iters >= 4)
    for (int32_t i = 0; i < iters; ++i) {
        qs_mlkem_keygen(
            variant,
            seeds.data() + static_cast<size_t>(i) * 96U,
            pks.data() + static_cast<size_t>(i) * static_cast<size_t>(p.pk_bytes), p.pk_bytes,
            sks.data() + static_cast<size_t>(i) * static_cast<size_t>(p.sk_bytes), p.sk_bytes
        );
    }
    const auto t1 = Clock::now();

    #pragma omp parallel for schedule(static) if(iters >= 4)
    for (int32_t i = 0; i < iters; ++i) {
        qs_mlkem_encaps(
            variant,
            pks.data() + static_cast<size_t>(i) * static_cast<size_t>(p.pk_bytes), p.pk_bytes,
            seeds.data() + static_cast<size_t>(i) * 96U + 64U,
            cts.data() + static_cast<size_t>(i) * static_cast<size_t>(p.ct_bytes), p.ct_bytes,
            ss_enc.data() + static_cast<size_t>(i) * 32U
        );
    }
    const auto t2 = Clock::now();

    #pragma omp parallel for schedule(static) if(iters >= 4)
    for (int32_t i = 0; i < iters; ++i) {
        qs_mlkem_decaps(
            variant,
            sks.data() + static_cast<size_t>(i) * static_cast<size_t>(p.sk_bytes), p.sk_bytes,
            cts.data() + static_cast<size_t>(i) * static_cast<size_t>(p.ct_bytes), p.ct_bytes,
            ss_dec.data() + static_cast<size_t>(i) * 32U
        );
    }
    const auto t3 = Clock::now();

    int32_t errors = 0;
    for (int32_t i = 0; i < iters; ++i) {
        if (!qshield_internal::ct_memcmp_eq(
                ss_enc.data() + static_cast<size_t>(i) * 32U,
                ss_dec.data() + static_cast<size_t>(i) * 32U, 32U)) {
            ++errors;
        }
    }

    // Verify 1-bit ciphertext tamper implicit rejection
    std::vector<uint8_t> tampered_ct(cts.begin(), cts.begin() + p.ct_bytes);
    tampered_ct[0] ^= 0x01U;
    uint8_t ss_tampered[32];
    qs_mlkem_decaps(variant, sks.data(), p.sk_bytes, tampered_ct.data(), p.ct_bytes, ss_tampered);
    const int32_t tamper_rejected = qshield_internal::ct_memcmp_eq(ss_enc.data(), ss_tampered, 32U) ? 0 : 1;

    // Dedicated batch NTT throughput benchmark (1024 polynomials)
    constexpr int32_t ntt_batch = 1024;
    std::vector<Poly> polys(static_cast<size_t>(ntt_batch));
    for (int32_t i = 0; i < ntt_batch; ++i) {
        for (size_t c = 0; c < 256; ++c) {
            polys[static_cast<size_t>(i)][c] = static_cast<int16_t>((i * 37 + static_cast<int32_t>(c) * 13) % Q_KEM);
        }
    }
    const auto tn0 = Clock::now();
    #pragma omp parallel for schedule(static)
    for (int32_t i = 0; i < ntt_batch; ++i) {
        poly_ntt(polys[static_cast<size_t>(i)]);
        poly_inv_ntt(polys[static_cast<size_t>(i)]);
    }
    const auto tn1 = Clock::now();

#ifdef _OPENMP
    omp_set_num_threads(prev_threads);
#endif

    const double kg_s = std::chrono::duration<double>(t1 - t0).count();
    const double enc_s = std::chrono::duration<double>(t2 - t1).count();
    const double dec_s = std::chrono::duration<double>(t3 - t2).count();
    const double ntt_s = std::chrono::duration<double>(tn1 - tn0).count();

    const double safe_kg = kg_s > 1e-9 ? kg_s : 1e-9;
    const double safe_enc = enc_s > 1e-9 ? enc_s : 1e-9;
    const double safe_dec = dec_s > 1e-9 ? dec_s : 1e-9;
    const double safe_ntt = ntt_s > 1e-9 ? ntt_s : 1e-9;

    if (out_keygen_ops_s) *out_keygen_ops_s = static_cast<double>(iters) / safe_kg;
    if (out_encaps_ops_s) *out_encaps_ops_s = static_cast<double>(iters) / safe_enc;
    if (out_decaps_ops_s) *out_decaps_ops_s = static_cast<double>(iters) / safe_dec;
    if (out_ntt_polys_s) *out_ntt_polys_s = (2.0 * static_cast<double>(ntt_batch)) / safe_ntt;
    if (out_avg_latency_us) *out_avg_latency_us = ((kg_s + enc_s + dec_s) * 1e6) / static_cast<double>(iters);
    if (out_roundtrip_errors) *out_roundtrip_errors = errors;
    if (out_tamper_rejected) *out_tamper_rejected = tamper_rejected;

    return QS_OK;
}
