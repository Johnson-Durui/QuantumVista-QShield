// QuantumVista Cloud v4.1 — C++20 Native Post-Quantum Cryptography NTT Engine
// Exact NIST FIPS 203 (ML-KEM, q=3329, n=256, zeta=17) &
// Exact NIST FIPS 204 (ML-DSA, q=8380417, n=256, zeta=1753)

#include <cstdint>
#include <cstring>
#include <array>

#ifdef _OPENMP
#include <omp.h>
#endif

#if defined(_WIN32)
#define QV_API extern "C" __declspec(dllexport)
#else
#define QV_API extern "C" __attribute__((visibility("default")))
#endif

namespace {

constexpr int32_t Q_KEM = 3329;
constexpr int32_t INV_128_KEM = 3303;
constexpr int32_t Q_DSA = 8380417;
constexpr int32_t INV_256_DSA = 8347681; // 256 * 8347681 == 1 mod 8380417

constexpr int32_t pow_mod(int64_t base, int32_t exp, int32_t mod) {
    int64_t res = 1;
    base %= mod;
    while (exp > 0) {
        if (exp & 1) res = (res * base) % mod;
        base = (base * base) % mod;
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

constexpr int32_t bitrev8(int32_t x) {
    int32_t r = 0;
    for (int i = 0; i < 8; ++i) {
        r = (r << 1) | (x & 1);
        x >>= 1;
    }
    return r;
}

struct KemTables {
    std::array<int32_t, 128> zetas{};
    std::array<int32_t, 128> gammas{};
    constexpr KemTables() {
        for (int i = 0; i < 128; ++i) {
            int32_t br = bitrev7(i);
            zetas[i] = pow_mod(17, br, Q_KEM);
            gammas[i] = pow_mod(17, 2 * br + 1, Q_KEM);
        }
    }
};

struct DsaTables {
    std::array<int32_t, 256> zetas{};
    std::array<int32_t, 256> inv_zetas{};
    constexpr DsaTables() {
        for (int i = 0; i < 256; ++i) {
            int32_t z = pow_mod(1753, bitrev8(i), Q_DSA);
            zetas[i] = z;
            inv_zetas[i] = pow_mod(z, Q_DSA - 2, Q_DSA);
        }
    }
};

constexpr KemTables KEM_T{};
constexpr DsaTables DSA_T{};

inline int32_t mod_kem(int32_t x) {
    int32_t r = x % Q_KEM;
    return r < 0 ? r + Q_KEM : r;
}

inline int32_t mod_dsa(int64_t x) {
    int64_t r = x % Q_DSA;
    return static_cast<int32_t>(r < 0 ? r + Q_DSA : r);
}

void kem_ntt_inplace(int32_t* a) {
    for (int i = 0; i < 256; ++i) a[i] = mod_kem(a[i]);
    int idx = 1;
    for (int len = 128; len >= 2; len >>= 1) {
        for (int start = 0; start < 256; start += 2 * len) {
            const int32_t zeta = KEM_T.zetas[idx++];
            for (int j = start; j < start + len; ++j) {
                const int32_t t = static_cast<int32_t>((static_cast<int64_t>(zeta) * a[j + len]) % Q_KEM);
                const int32_t aj = a[j];
                int32_t diff = aj - t;
                if (diff < 0) diff += Q_KEM;
                int32_t sum = aj + t;
                if (sum >= Q_KEM) sum -= Q_KEM;
                a[j + len] = diff;
                a[j] = sum;
            }
        }
    }
}

void kem_inv_ntt_inplace(int32_t* a) {
    for (int i = 0; i < 256; ++i) a[i] = mod_kem(a[i]);
    int idx = 127;
    for (int len = 2; len <= 128; len <<= 1) {
        for (int start = 0; start < 256; start += 2 * len) {
            const int32_t zeta = KEM_T.zetas[idx--];
            for (int j = start; j < start + len; ++j) {
                const int32_t t = a[j];
                const int32_t ajl = a[j + len];
                int32_t sum = t + ajl;
                if (sum >= Q_KEM) sum -= Q_KEM;
                int32_t diff = ajl - t;
                if (diff < 0) diff += Q_KEM;
                a[j] = sum;
                a[j + len] = static_cast<int32_t>((static_cast<int64_t>(zeta) * diff) % Q_KEM);
            }
        }
    }
    for (int i = 0; i < 256; ++i) {
        a[i] = static_cast<int32_t>((static_cast<int64_t>(a[i]) * INV_128_KEM) % Q_KEM);
    }
}

void kem_mul_ntts(const int32_t* f, const int32_t* g, int32_t* h) {
    for (int i = 0; i < 128; ++i) {
        const int i2 = i << 1;
        const int64_t a0 = f[i2], a1 = f[i2 + 1];
        const int64_t b0 = g[i2], b1 = g[i2 + 1];
        const int64_t gamma = KEM_T.gammas[i];
        const int64_t c0 = (a0 * b0 + ((a1 * b1) % Q_KEM) * gamma) % Q_KEM;
        const int64_t c1 = (a0 * b1 + a1 * b0) % Q_KEM;
        h[i2] = static_cast<int32_t>(c0);
        h[i2 + 1] = static_cast<int32_t>(c1);
    }
}

void dsa_ntt_inplace(int32_t* w) {
    for (int i = 0; i < 256; ++i) w[i] = mod_dsa(w[i]);
    int m = 0;
    for (int len = 128; len >= 1; len >>= 1) {
        for (int start = 0; start < 256; start += 2 * len) {
            const int64_t z = DSA_T.zetas[++m];
            for (int j = start; j < start + len; ++j) {
                const int32_t t = static_cast<int32_t>((z * w[j + len]) % Q_DSA);
                const int32_t wj = w[j];
                int32_t diff = wj - t;
                if (diff < 0) diff += Q_DSA;
                int32_t sum = wj + t;
                if (sum >= Q_DSA) sum -= Q_DSA;
                w[j + len] = diff;
                w[j] = sum;
            }
        }
    }
}

void dsa_inv_ntt_inplace(int32_t* w) {
    for (int i = 0; i < 256; ++i) w[i] = mod_dsa(w[i]);
    for (int len = 1; len < 256; len <<= 1) {
        const int base = 128 / len;
        int blk = 0;
        for (int start = 0; start < 256; start += 2 * len) {
            const int64_t z_inv = DSA_T.inv_zetas[base + blk++];
            for (int j = start; j < start + len; ++j) {
                const int32_t t = w[j];
                const int32_t wjl = w[j + len];
                int32_t sum = t + wjl;
                if (sum >= Q_DSA) sum -= Q_DSA;
                int32_t diff = t - wjl;
                if (diff < 0) diff += Q_DSA;
                w[j] = sum;
                w[j + len] = static_cast<int32_t>((z_inv * diff) % Q_DSA);
            }
        }
    }
    for (int i = 0; i < 256; ++i) {
        w[i] = static_cast<int32_t>((static_cast<int64_t>(w[i]) * INV_256_DSA) % Q_DSA);
    }
}

} // namespace

QV_API int32_t qv_mlkem_ntt(int32_t* poly256) {
    if (!poly256) return -1;
    kem_ntt_inplace(poly256);
    return 0;
}

QV_API int32_t qv_mlkem_inv_ntt(int32_t* poly256) {
    if (!poly256) return -1;
    kem_inv_ntt_inplace(poly256);
    return 0;
}

QV_API int32_t qv_mlkem_mul_ntts(const int32_t* a_hat, const int32_t* b_hat, int32_t* out256) {
    if (!a_hat || !b_hat || !out256) return -1;
    kem_mul_ntts(a_hat, b_hat, out256);
    return 0;
}

QV_API int32_t qv_mlkem_batch_poly_mul(
    int32_t num_polys,
    const int32_t* a_batch,
    const int32_t* b_batch,
    int32_t* out_batch
) {
    if (num_polys <= 0 || !a_batch || !b_batch || !out_batch) return -1;
    #pragma omp parallel for schedule(static) if(num_polys >= 64)
    for (int32_t p = 0; p < num_polys; ++p) {
        int32_t fa[256], fb[256], fc[256];
        std::memcpy(fa, a_batch + p * 256, 256 * sizeof(int32_t));
        std::memcpy(fb, b_batch + p * 256, 256 * sizeof(int32_t));
        kem_ntt_inplace(fa);
        kem_ntt_inplace(fb);
        kem_mul_ntts(fa, fb, fc);
        kem_inv_ntt_inplace(fc);
        std::memcpy(out_batch + p * 256, fc, 256 * sizeof(int32_t));
    }
    return 0;
}

QV_API int32_t qv_mldsa_ntt(int32_t* poly256) {
    if (!poly256) return -1;
    dsa_ntt_inplace(poly256);
    return 0;
}

QV_API int32_t qv_mldsa_inv_ntt(int32_t* poly256) {
    if (!poly256) return -1;
    dsa_inv_ntt_inplace(poly256);
    return 0;
}

QV_API int32_t qv_mldsa_batch_poly_mul(
    int32_t num_polys,
    const int32_t* a_batch,
    const int32_t* b_batch,
    int32_t* out_batch
) {
    if (num_polys <= 0 || !a_batch || !b_batch || !out_batch) return -1;
    #pragma omp parallel for schedule(static) if(num_polys >= 64)
    for (int32_t p = 0; p < num_polys; ++p) {
        int32_t fa[256], fb[256], fc[256];
        std::memcpy(fa, a_batch + p * 256, 256 * sizeof(int32_t));
        std::memcpy(fb, b_batch + p * 256, 256 * sizeof(int32_t));
        dsa_ntt_inplace(fa);
        dsa_ntt_inplace(fb);
        for (int i = 0; i < 256; ++i) {
            fc[i] = static_cast<int32_t>((static_cast<int64_t>(fa[i]) * fb[i]) % Q_DSA);
        }
        dsa_inv_ntt_inplace(fc);
        std::memcpy(out_batch + p * 256, fc, 256 * sizeof(int32_t));
    }
    return 0;
}
