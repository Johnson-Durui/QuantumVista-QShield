// ============================================================================
// QuantumVista Cloud v4.0 — C++20 AVX2+FMA+OpenMP SoA Statevector Engine
// ============================================================================
// Structure-of-Arrays (re[2^n], im[2^n]) 布局：
//   - 单条 AVX2 指令并行处理 4 对复数蝴蝶变换 (零 shuffle 开销 + FMA 乘加融合)
//   - OpenMP 多核并行，在 20 核 CPU 上轻松实现 20 比特 (1,048,576 态幅) 毫秒级演化
//   - 完整支持 1Q 任意 U3 / 2Q (CX, CZ, SWAP, ISWAP, RZZ, CRX, CRY, CRZ) / 3Q CCX
//   - 支持精确泡利串期望值 <psi|P|psi> 与前缀和二分快速多发采样
// ============================================================================

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <random>
#include <vector>

#if defined(_MSC_VER) || defined(__AVX2__)
  #include <immintrin.h>
#endif

#if defined(_OPENMP)
  #include <omp.h>
#endif

#if defined(_WIN32)
  #define QV_API extern "C" __declspec(dllexport)
#else
  #define QV_API extern "C" __attribute__((visibility("default")))
#endif

namespace {

constexpr double kInvSqrt2 = 0.70710678118654752440084436210485;

// Gate opcode table (matched with Python cpp_engine.py)
enum GateCode : int32_t {
    G_I = 0,
    G_X = 1,
    G_Y = 2,
    G_Z = 3,
    G_H = 4,
    G_S = 5,
    G_SDG = 6,
    G_T = 7,
    G_TDG = 8,
    G_SX = 9,
    G_RX = 10,
    G_RY = 11,
    G_RZ = 12,
    G_U3 = 13,
    G_CX = 20,
    G_CZ = 21,
    G_SWAP = 22,
    G_ISWAP = 23,
    G_RZZ = 24,
    G_CRX = 25,
    G_CRY = 26,
    G_CRZ = 27,
    G_CCX = 30,
};

struct U2 {
    double u00r, u00i, u01r, u01i;
    double u10r, u10i, u11r, u11i;
};

U2 make_u2(int32_t code, double p0, double p1, double p2) {
    switch (code) {
        case G_X:   return {0, 0, 1, 0, 1, 0, 0, 0};
        case G_Y:   return {0, 0, 0, -1, 0, 1, 0, 0};
        case G_Z:   return {1, 0, 0, 0, 0, 0, -1, 0};
        case G_H:   return {kInvSqrt2, 0, kInvSqrt2, 0, kInvSqrt2, 0, -kInvSqrt2, 0};
        case G_S:   return {1, 0, 0, 0, 0, 0, 0, 1};
        case G_SDG: return {1, 0, 0, 0, 0, 0, 0, -1};
        case G_T:   return {1, 0, 0, 0, 0, 0, kInvSqrt2, kInvSqrt2};
        case G_TDG: return {1, 0, 0, 0, 0, 0, kInvSqrt2, -kInvSqrt2};
        case G_SX:  return {0.5, 0.5, 0.5, -0.5, 0.5, -0.5, 0.5, 0.5};
        case G_RX: {
            const double c = std::cos(0.5 * p0);
            const double s = std::sin(0.5 * p0);
            return {c, 0, 0, -s, 0, -s, c, 0};
        }
        case G_RY: {
            const double c = std::cos(0.5 * p0);
            const double s = std::sin(0.5 * p0);
            return {c, 0, -s, 0, s, 0, c, 0};
        }
        case G_RZ: {
            const double c = std::cos(0.5 * p0);
            const double s = std::sin(0.5 * p0);
            return {c, -s, 0, 0, 0, 0, c, s};
        }
        case G_U3: {
            // Exact OpenQASM U3(theta, phi, lam)
            const double ct = std::cos(0.5 * p0);
            const double st = std::sin(0.5 * p0);
            const double cp = std::cos(p1), sp = std::sin(p1);
            const double cl = std::cos(p2), sl = std::sin(p2);
            const double cpl = std::cos(p1 + p2), spl = std::sin(p1 + p2);
            return {ct, 0, -cl * st, -sl * st, cp * st, sp * st, cpl * ct, spl * ct};
        }
        default:
            return {1, 0, 0, 0, 0, 0, 1, 0};
    }
}

void apply_1q_soa(double* __restrict re, double* __restrict im, size_t dim, int32_t target, const U2& u) {
    const size_t stride = size_t(1) << target;
    const size_t block = stride << 1;

    // Fast AVX2 vectorized inner loop when target >= 2 (contiguous stride >= 4 doubles!)
#if defined(__AVX2__)
    if (stride >= 4) {
        const __m256d vu00r = _mm256_set1_pd(u.u00r), vu00i = _mm256_set1_pd(u.u00i);
        const __m256d vu01r = _mm256_set1_pd(u.u01r), vu01i = _mm256_set1_pd(u.u01i);
        const __m256d vu10r = _mm256_set1_pd(u.u10r), vu10i = _mm256_set1_pd(u.u10i);
        const __m256d vu11r = _mm256_set1_pd(u.u11r), vu11i = _mm256_set1_pd(u.u11i);

        const int64_t num_blocks = static_cast<int64_t>(dim / block);
        #pragma omp parallel for schedule(static) if(dim >= 4096)
        for (int64_t b = 0; b < num_blocks; ++b) {
            const size_t base = static_cast<size_t>(b) * block;
            double* r0p = re + base;
            double* i0p = im + base;
            double* r1p = r0p + stride;
            double* i1p = i0p + stride;
            for (size_t k = 0; k < stride; k += 4) {
                const __m256d a0r = _mm256_loadu_pd(r0p + k);
                const __m256d a0i = _mm256_loadu_pd(i0p + k);
                const __m256d a1r = _mm256_loadu_pd(r1p + k);
                const __m256d a1i = _mm256_loadu_pd(i1p + k);

                // n0r = u00r*a0r - u00i*a0i + u01r*a1r - u01i*a1i
                __m256d n0r = _mm256_fmsub_pd(vu00r, a0r, _mm256_mul_pd(vu00i, a0i));
                n0r = _mm256_fmadd_pd(vu01r, a1r, n0r);
                n0r = _mm256_fnmadd_pd(vu01i, a1i, n0r);

                // n0i = u00r*a0i + u00i*a0r + u01r*a1i + u01i*a1r
                __m256d n0i = _mm256_fmadd_pd(vu00r, a0i, _mm256_mul_pd(vu00i, a0r));
                n0i = _mm256_fmadd_pd(vu01r, a1i, n0i);
                n0i = _mm256_fmadd_pd(vu01i, a1r, n0i);

                // n1r = u10r*a0r - u10i*a0i + u11r*a1r - u11i*a1i
                __m256d n1r = _mm256_fmsub_pd(vu10r, a0r, _mm256_mul_pd(vu10i, a0i));
                n1r = _mm256_fmadd_pd(vu11r, a1r, n1r);
                n1r = _mm256_fnmadd_pd(vu11i, a1i, n1r);

                // n1i = u10r*a0i + u10i*a0r + u11r*a1i + u11i*a1r
                __m256d n1i = _mm256_fmadd_pd(vu10r, a0i, _mm256_mul_pd(vu10i, a0r));
                n1i = _mm256_fmadd_pd(vu11r, a1i, n1i);
                n1i = _mm256_fmadd_pd(vu11i, a1r, n1i);

                _mm256_storeu_pd(r0p + k, n0r);
                _mm256_storeu_pd(i0p + k, n0i);
                _mm256_storeu_pd(r1p + k, n1r);
                _mm256_storeu_pd(i1p + k, n1i);
            }
        }
        return;
    }
#endif

    const int64_t num_blocks = static_cast<int64_t>(dim / block);
    #pragma omp parallel for schedule(static) if(dim >= 4096)
    for (int64_t b = 0; b < num_blocks; ++b) {
        const size_t base = static_cast<size_t>(b) * block;
        for (size_t k = 0; k < stride; ++k) {
            const size_t i0 = base + k;
            const size_t i1 = i0 + stride;
            const double a0r = re[i0], a0i = im[i0];
            const double a1r = re[i1], a1i = im[i1];
            re[i0] = u.u00r * a0r - u.u00i * a0i + u.u01r * a1r - u.u01i * a1i;
            im[i0] = u.u00r * a0i + u.u00i * a0r + u.u01r * a1i + u.u01i * a1r;
            re[i1] = u.u10r * a0r - u.u10i * a0i + u.u11r * a1r - u.u11i * a1i;
            im[i1] = u.u10r * a0i + u.u10i * a0r + u.u11r * a1i + u.u11i * a1r;
        }
    }
}

void apply_ctrl_u2_soa(double* __restrict re, double* __restrict im, size_t dim, size_t ctrl_mask, int32_t target, const U2& u) {
    const size_t t_mask = size_t(1) << target;
    const int64_t n = static_cast<int64_t>(dim);
    #pragma omp parallel for schedule(static) if(dim >= 4096)
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t i0 = static_cast<size_t>(idx);
        if ((i0 & t_mask) != 0) continue;
        if ((i0 & ctrl_mask) != ctrl_mask) continue;
        const size_t i1 = i0 | t_mask;
        const double a0r = re[i0], a0i = im[i0];
        const double a1r = re[i1], a1i = im[i1];
        re[i0] = u.u00r * a0r - u.u00i * a0i + u.u01r * a1r - u.u01i * a1i;
        im[i0] = u.u00r * a0i + u.u00i * a0r + u.u01r * a1i + u.u01i * a1r;
        re[i1] = u.u10r * a0r - u.u10i * a0i + u.u11r * a1r - u.u11i * a1i;
        im[i1] = u.u10r * a0i + u.u10i * a0r + u.u11r * a1i + u.u11i * a1r;
    }
}

void apply_cx_soa(double* __restrict re, double* __restrict im, size_t dim, int32_t ctrl, int32_t target) {
    const size_t c_mask = size_t(1) << ctrl;
    const size_t t_mask = size_t(1) << target;
    const int64_t n = static_cast<int64_t>(dim);
    #pragma omp parallel for schedule(static) if(dim >= 4096)
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t i0 = static_cast<size_t>(idx);
        if ((i0 & c_mask) && !(i0 & t_mask)) {
            const size_t i1 = i0 | t_mask;
            std::swap(re[i0], re[i1]);
            std::swap(im[i0], im[i1]);
        }
    }
}

void apply_cz_soa(double* __restrict re, double* __restrict im, size_t dim, int32_t q0, int32_t q1) {
    const size_t mask = (size_t(1) << q0) | (size_t(1) << q1);
    const int64_t n = static_cast<int64_t>(dim);
    #pragma omp parallel for schedule(static) if(dim >= 4096)
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t i = static_cast<size_t>(idx);
        if ((i & mask) == mask) {
            re[i] = -re[i];
            im[i] = -im[i];
        }
    }
}

void apply_swap_soa(double* __restrict re, double* __restrict im, size_t dim, int32_t q0, int32_t q1, bool iswap) {
    const size_t m0 = size_t(1) << q0;
    const size_t m1 = size_t(1) << q1;
    const int64_t n = static_cast<int64_t>(dim);
    #pragma omp parallel for schedule(static) if(dim >= 4096)
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t k = static_cast<size_t>(idx);
        if (!(k & m0) && (k & m1)) {
            const size_t p = (k | m0) & ~m1;
            if (!iswap) {
                std::swap(re[k], re[p]);
                std::swap(im[k], im[p]);
            } else {
                // iSWAP multiplies swapped |01>, |10> amplitudes by +i: i*(a + ib) = -b + ia
                const double rk = re[k], ik = im[k];
                const double rp = re[p], ip = im[p];
                re[k] = -ip; im[k] = rp;
                re[p] = -ik; im[p] = rk;
            }
        }
    }
}

void apply_rzz_soa(double* __restrict re, double* __restrict im, size_t dim, int32_t q0, int32_t q1, double theta) {
    const size_t m0 = size_t(1) << q0;
    const size_t m1 = size_t(1) << q1;
    const double c = std::cos(0.5 * theta);
    const double s = std::sin(0.5 * theta);
    const int64_t n = static_cast<int64_t>(dim);
    #pragma omp parallel for schedule(static) if(dim >= 4096)
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t i = static_cast<size_t>(idx);
        const bool same = (((i & m0) != 0) == ((i & m1) != 0));
        // exp(-i theta/2) if same, exp(+i theta/2) if different
        const double si = same ? -s : s;
        const double r = re[i], imv = im[i];
        re[i] = r * c - imv * si;
        im[i] = r * si + imv * c;
    }
}

}  // namespace

QV_API const char* qv_core_version() {
#if defined(_OPENMP) && defined(__AVX2__)
    return "QuantumVista-CPP20-AVX2-FMA-OpenMP-9.0.0";
#elif defined(_OPENMP)
    return "QuantumVista-CPP20-OpenMP-9.0.0";
#else
    return "QuantumVista-CPP20-9.0.0";
#endif
}

QV_API int32_t qv_core_caps() {
    int32_t c = 0;
#if defined(__AVX2__)
    c |= 1;
#endif
#if defined(_OPENMP)
    c |= 2;
#endif
    c |= 4;  // Bit-packed Stabilizer + MPS present
    return c;
}

QV_API int32_t qv_sv_run_circuit(
    int32_t num_qubits,
    double* re,                 // [2^n], initialized by caller (or |0...0>)
    double* im,                 // [2^n]
    const int32_t* op_codes,    // [num_ops]
    const int32_t* targets,     // [num_ops]
    const int32_t* controls1,   // [num_ops] (-1 if none)
    const int32_t* controls2,   // [num_ops] (-1 if none)
    const double* p0,           // [num_ops]
    const double* p1,           // [num_ops]
    const double* p2,           // [num_ops]
    int32_t num_ops
) {
    if (!re || !im || num_qubits <= 0 || num_qubits > 24 || num_ops < 0) {
        return -1;
    }
    const size_t dim = size_t(1) << num_qubits;

    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t code = op_codes[k];
        const int32_t t = targets[k];
        const int32_t c1 = controls1[k];
        const int32_t c2 = controls2[k];
        if (code == G_I) continue;
        if (code == G_CX) {
            apply_cx_soa(re, im, dim, c1, t);
        } else if (code == G_CZ) {
            apply_cz_soa(re, im, dim, c1, t);
        } else if (code == G_SWAP) {
            apply_swap_soa(re, im, dim, c1, t, false);
        } else if (code == G_ISWAP) {
            apply_swap_soa(re, im, dim, c1, t, true);
        } else if (code == G_RZZ) {
            apply_rzz_soa(re, im, dim, c1, t, p0[k]);
        } else if (code == G_CCX) {
            const size_t cmask = (size_t(1) << c1) | (size_t(1) << c2);
            apply_ctrl_u2_soa(re, im, dim, cmask, t, make_u2(G_X, 0, 0, 0));
        } else if (code == G_CRX) {
            apply_ctrl_u2_soa(re, im, dim, size_t(1) << c1, t, make_u2(G_RX, p0[k], 0, 0));
        } else if (code == G_CRY) {
            apply_ctrl_u2_soa(re, im, dim, size_t(1) << c1, t, make_u2(G_RY, p0[k], 0, 0));
        } else if (code == G_CRZ) {
            apply_ctrl_u2_soa(re, im, dim, size_t(1) << c1, t, make_u2(G_RZ, p0[k], 0, 0));
        } else if (c1 >= 0) {
            size_t cmask = size_t(1) << c1;
            if (c2 >= 0) cmask |= (size_t(1) << c2);
            apply_ctrl_u2_soa(re, im, dim, cmask, t, make_u2(code, p0[k], p1[k], p2[k]));
        } else {
            apply_1q_soa(re, im, dim, t, make_u2(code, p0[k], p1[k], p2[k]));
        }
    }
    return 0;
}

// Compute exact expectation value <psi | P_0 (x) ... (x) P_{n-1} | psi>
// paulis[q]: 0=I, 1=X, 2=Y, 3=Z
QV_API double qv_sv_pauli_expectation(
    int32_t num_qubits,
    const double* re,
    const double* im,
    const uint8_t* paulis
) {
    if (!re || !im || !paulis || num_qubits <= 0 || num_qubits > 24) {
        return 0.0;
    }
    const size_t dim = size_t(1) << num_qubits;
    size_t x_mask = 0;
    size_t z_mask = 0;
    int32_t y_count = 0;
    for (int32_t q = 0; q < num_qubits; ++q) {
        if (paulis[q] == 1) {
            x_mask |= (size_t(1) << q);
        } else if (paulis[q] == 2) {
            x_mask |= (size_t(1) << q);
            z_mask |= (size_t(1) << q);
            ++y_count;
        } else if (paulis[q] == 3) {
            z_mask |= (size_t(1) << q);
        }
    }

    // Factor (-i)^{y_count} for P|j> = i^{y_count} (-1)^{popcount(j & z_mask)} |j ^ x_mask>
    // Wait: Y|0> = +i|1>, Y|1> = -i|0> => Y|b> = i * (-1)^b |b^1>.
    // So <psi|P|psi> = sum_j conj(psi[j ^ x_mask]) * psi[j] * i^{y_count} * (-1)^{popcount(j & z_mask)}
    double phase_re = 1.0, phase_im = 0.0;
    switch (y_count & 3) {
        case 0: phase_re = 1.0; phase_im = 0.0; break;
        case 1: phase_re = 0.0; phase_im = 1.0; break;
        case 2: phase_re = -1.0; phase_im = 0.0; break;
        case 3: phase_re = 0.0; phase_im = -1.0; break;
    }

    double sum_re = 0.0;
    const int64_t n = static_cast<int64_t>(dim);
    #pragma omp parallel for reduction(+:sum_re) schedule(static) if(dim >= 4096)
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t j = static_cast<size_t>(idx);
        const size_t k = j ^ x_mask;
        // Count parity of (j & z_mask)
        uint64_t m = static_cast<uint64_t>(j & z_mask);
        int parity = 0;
        while (m) { m &= (m - 1); parity ^= 1; }
        const double sgn = parity ? -1.0 : 1.0;

        // conj(psi[k]) * psi[j] = (rk - i*ik)*(rj + i*ij)
        const double pr = re[k] * re[j] + im[k] * im[j];
        const double pi = re[k] * im[j] - im[k] * re[j];
        sum_re += sgn * (pr * phase_re - pi * phase_im);
    }
    return sum_re;
}

// Fast CDF binary-search shot sampler in C++20
QV_API int32_t qv_sv_sample_shots(
    int32_t num_qubits,
    const double* re,
    const double* im,
    int32_t shots,
    uint32_t seed,
    uint32_t* out_samples   // [shots]
) {
    if (!re || !im || !out_samples || num_qubits <= 0 || num_qubits > 24 || shots <= 0) {
        return -1;
    }
    const size_t dim = size_t(1) << num_qubits;
    std::vector<double> cdf(dim);
    double acc = 0.0;
    for (size_t i = 0; i < dim; ++i) {
        acc += re[i] * re[i] + im[i] * im[i];
        cdf[i] = acc;
    }
    if (acc > 0.0) {
        const double inv = 1.0 / acc;
        for (size_t i = 0; i < dim; ++i) cdf[i] *= inv;
        cdf[dim - 1] = 1.0;
    }

    #pragma omp parallel if(shots >= 2048)
    {
        const int tid =
#if defined(_OPENMP)
            omp_get_thread_num();
#else
            0;
#endif
        std::mt19937_64 rng(static_cast<uint64_t>(seed) ^ (static_cast<uint64_t>(tid + 1) * 0x9E3779B97F4A7C15ULL));
        std::uniform_real_distribution<double> uni(0.0, 1.0);
        #pragma omp for schedule(static)
        for (int32_t s = 0; s < shots; ++s) {
            const double u = uni(rng);
            auto it = std::lower_bound(cdf.begin(), cdf.end(), u);
            size_t idx = static_cast<size_t>(it - cdf.begin());
            if (idx >= dim) idx = dim - 1;
            out_samples[s] = static_cast<uint32_t>(idx);
        }
    }
    return 0;
}
