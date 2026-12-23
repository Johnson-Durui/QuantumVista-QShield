// State-vector simulator: exact amplitudes of an n-qubit pure state (n <= 24),
// stored as two arrays re[2^n] and im[2^n]. Qubit q is bit q of the index
// (little-endian, as in OpenQASM and Qiskit).
//
// Gates: every one-qubit gate below, the same gates with one or two controls,
// SWAP, iSWAP, RZZ, RXX, RYY and controlled SWAP. A circuit is checked in full
// (gate codes, qubit indices, finite parameters) before the state is touched;
// an invalid circuit leaves the state unchanged and returns a negative code.
//
// Built with --native the one-qubit kernel uses AVX2; with --openmp the loops
// over amplitudes run on several threads. Results are the same either way up to
// floating-point rounding.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <random>
#include <vector>

#include "qv_common.h"
#include "qv_gates.h"

#if defined(__AVX2__)
  #include <immintrin.h>
#endif

namespace {

using namespace qv;

constexpr int32_t kMaxQubits = 24;

void apply_1q_soa(double* __restrict re, double* __restrict im, size_t dim, int32_t target, const U2& u) {
    const size_t stride = size_t(1) << target;
    const size_t block = stride << 1;
    const int64_t num_blocks = static_cast<int64_t>(dim / block);

#if defined(__AVX2__)
    if (stride >= 4) {
        const __m256d vu00r = _mm256_set1_pd(u.u00r), vu00i = _mm256_set1_pd(u.u00i);
        const __m256d vu01r = _mm256_set1_pd(u.u01r), vu01i = _mm256_set1_pd(u.u01i);
        const __m256d vu10r = _mm256_set1_pd(u.u10r), vu10i = _mm256_set1_pd(u.u10i);
        const __m256d vu11r = _mm256_set1_pd(u.u11r), vu11i = _mm256_set1_pd(u.u11i);
        QV_OMP(omp parallel for schedule(static) if(dim >= 4096))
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
                __m256d n0r = _mm256_fmsub_pd(vu00r, a0r, _mm256_mul_pd(vu00i, a0i));
                n0r = _mm256_fmadd_pd(vu01r, a1r, n0r);
                n0r = _mm256_fnmadd_pd(vu01i, a1i, n0r);
                __m256d n0i = _mm256_fmadd_pd(vu00r, a0i, _mm256_mul_pd(vu00i, a0r));
                n0i = _mm256_fmadd_pd(vu01r, a1i, n0i);
                n0i = _mm256_fmadd_pd(vu01i, a1r, n0i);
                __m256d n1r = _mm256_fmsub_pd(vu10r, a0r, _mm256_mul_pd(vu10i, a0i));
                n1r = _mm256_fmadd_pd(vu11r, a1r, n1r);
                n1r = _mm256_fnmadd_pd(vu11i, a1i, n1r);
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

    QV_OMP(omp parallel for schedule(static) if(dim >= 4096))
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
    QV_OMP(omp parallel for schedule(static) if(dim >= 4096))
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
    QV_OMP(omp parallel for schedule(static) if(dim >= 4096))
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
    QV_OMP(omp parallel for schedule(static) if(dim >= 4096))
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t i = static_cast<size_t>(idx);
        if ((i & mask) == mask) {
            re[i] = -re[i];
            im[i] = -im[i];
        }
    }
}

// SWAP / iSWAP on (q0, q1), only where every bit of ctrl_mask is set (ctrl_mask 0: unconditional).
void apply_swap_soa(double* __restrict re, double* __restrict im, size_t dim, int32_t q0, int32_t q1, bool iswap,
                    size_t ctrl_mask) {
    const size_t m0 = size_t(1) << q0;
    const size_t m1 = size_t(1) << q1;
    const int64_t n = static_cast<int64_t>(dim);
    QV_OMP(omp parallel for schedule(static) if(dim >= 4096))
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t k = static_cast<size_t>(idx);
        if ((k & ctrl_mask) != ctrl_mask) continue;
        if (!(k & m0) && (k & m1)) {
            const size_t p = (k | m0) & ~m1;
            if (!iswap) {
                std::swap(re[k], re[p]);
                std::swap(im[k], im[p]);
            } else {
                // iSWAP multiplies the exchanged |01>, |10> amplitudes by +i: i*(a + ib) = -b + ia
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
    QV_OMP(omp parallel for schedule(static) if(dim >= 4096))
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t i = static_cast<size_t>(idx);
        const bool same = (((i & m0) != 0) == ((i & m1) != 0));
        const double si = same ? -s : s;  // exp(-i theta/2) on equal bits, exp(+i theta/2) otherwise
        const double r = re[i], imv = im[i];
        re[i] = r * c - imv * si;
        im[i] = r * si + imv * c;
    }
}

// exp(-i theta/2 P P) for P = X (yy = false) or P = Y (yy = true).
// XX maps |b0 b1> to |~b0 ~b1>; YY does the same with a factor -1 when b0 == b1.
void apply_rpp_soa(double* __restrict re, double* __restrict im, size_t dim, int32_t q0, int32_t q1, double theta, bool yy) {
    const size_t m0 = size_t(1) << q0;
    const size_t m1 = size_t(1) << q1;
    const size_t both = m0 | m1;
    const double c = std::cos(0.5 * theta);
    const double s = std::sin(0.5 * theta);
    const int64_t n = static_cast<int64_t>(dim);
    QV_OMP(omp parallel for schedule(static) if(dim >= 4096))
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t i = static_cast<size_t>(idx);
        if (i & m0) continue;               // visit each pair once: i has bit q0 = 0
        const size_t j = i ^ both;          // partner with both bits flipped
        const bool same = ((i & m1) == 0);  // i holds (0, 0), partner (1, 1)
        // new_i = c a_i - i s g a_j, new_j = c a_j - i s g a_i, with g = -1 for YY on equal bits
        const double sg = (yy && same) ? -s : s;
        const double air = re[i], aii = im[i], ajr = re[j], aji = im[j];
        re[i] = c * air + sg * aji;
        im[i] = c * aii - sg * ajr;
        re[j] = c * ajr + sg * aii;
        im[j] = c * aji - sg * air;
    }
}

}  // namespace

QV_API const char* qv_core_version() {
#if defined(_OPENMP) && defined(__AVX2__)
    return "quantumvista-core 10.0.0 (avx2, openmp)";
#elif defined(_OPENMP)
    return "quantumvista-core 10.0.0 (openmp)";
#elif defined(__AVX2__)
    return "quantumvista-core 10.0.0 (avx2)";
#else
    return "quantumvista-core 10.0.0 (portable)";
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
    return c;
}

// Applies num_ops gates to the state (re, im) in place.
// Gate k: op_codes[k] on targets[k]; controls1/controls2 are -1 when unused.
// Two-qubit gates (SWAP, iSWAP, RZZ, RXX, RYY, CX, CZ, CRX, CRY, CRZ) act on (controls1[k], targets[k]);
// CCX uses controls1[k] and controls2[k]; CSWAP is controlled by controls1[k] and swaps controls2[k] with targets[k].
QV_API int32_t qv_sv_run_circuit(
    int32_t num_qubits,
    double* re,                 // [2^n]
    double* im,                 // [2^n]
    const int32_t* op_codes,    // [num_ops]
    const int32_t* targets,     // [num_ops]
    const int32_t* controls1,   // [num_ops]
    const int32_t* controls2,   // [num_ops]
    const double* p0,           // [num_ops]
    const double* p1,           // [num_ops]
    const double* p2,           // [num_ops]
    int32_t num_ops
) {
    if (!re || !im || num_qubits <= 0 || num_qubits > kMaxQubits || num_ops < 0) return QV_ERR_ARG;
    if (num_ops > 0 && (!op_codes || !targets || !controls1 || !controls2 || !p0 || !p1 || !p2)) return QV_ERR_ARG;
    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t rc = validate_op(num_qubits, op_codes[k], targets[k], controls1[k], controls2[k], p0[k], p1[k], p2[k]);
        if (rc != QV_OK) return rc;
    }
    const size_t dim = size_t(1) << num_qubits;

    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t code = op_codes[k];
        const int32_t t = targets[k];
        const int32_t c1 = controls1[k];
        const int32_t c2 = controls2[k];
        switch (code) {
            case G_I: break;
            case G_CX: apply_cx_soa(re, im, dim, c1, t); break;
            case G_CZ: apply_cz_soa(re, im, dim, c1, t); break;
            case G_SWAP: apply_swap_soa(re, im, dim, c1, t, false, 0); break;
            case G_ISWAP: apply_swap_soa(re, im, dim, c1, t, true, 0); break;
            case G_RZZ: apply_rzz_soa(re, im, dim, c1, t, p0[k]); break;
            case G_RXX: apply_rpp_soa(re, im, dim, c1, t, p0[k], false); break;
            case G_RYY: apply_rpp_soa(re, im, dim, c1, t, p0[k], true); break;
            case G_CCX:
                apply_ctrl_u2_soa(re, im, dim, (size_t(1) << c1) | (size_t(1) << c2), t, make_u2(G_X, 0, 0, 0));
                break;
            case G_CSWAP: apply_swap_soa(re, im, dim, c2, t, false, size_t(1) << c1); break;
            case G_CRX: apply_ctrl_u2_soa(re, im, dim, size_t(1) << c1, t, make_u2(G_RX, p0[k], 0, 0)); break;
            case G_CRY: apply_ctrl_u2_soa(re, im, dim, size_t(1) << c1, t, make_u2(G_RY, p0[k], 0, 0)); break;
            case G_CRZ: apply_ctrl_u2_soa(re, im, dim, size_t(1) << c1, t, make_u2(G_RZ, p0[k], 0, 0)); break;
            default: {  // one-qubit gate, optionally with one or two controls
                const U2 u = make_u2(code, p0[k], p1[k], p2[k]);
                if (c1 >= 0) {
                    size_t cmask = size_t(1) << c1;
                    if (c2 >= 0) cmask |= (size_t(1) << c2);
                    apply_ctrl_u2_soa(re, im, dim, cmask, t, u);
                } else {
                    apply_1q_soa(re, im, dim, t, u);
                }
            }
        }
    }
    return QV_OK;
}

// <psi | P_0 (x) ... (x) P_{n-1} | psi> for paulis[q] in {0: I, 1: X, 2: Y, 3: Z}; result in *out.
QV_API int32_t qv_sv_pauli_expectation(
    int32_t num_qubits,
    const double* re,
    const double* im,
    const uint8_t* paulis,      // [n]
    double* out
) {
    if (!re || !im || !paulis || !out || num_qubits <= 0 || num_qubits > kMaxQubits) return QV_ERR_ARG;
    const size_t dim = size_t(1) << num_qubits;
    size_t x_mask = 0;
    size_t z_mask = 0;
    int32_t y_count = 0;
    for (int32_t q = 0; q < num_qubits; ++q) {
        if (paulis[q] > 3) return QV_ERR_ARG;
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
    // Y|b> = i (-1)^b |b^1>, so P|j> = i^{#Y} (-1)^{popcount(j & z_mask)} |j ^ x_mask> and
    // <psi|P|psi> = i^{#Y} sum_j conj(psi[j ^ x_mask]) psi[j] (-1)^{popcount(j & z_mask)}.
    double phase_re = 1.0, phase_im = 0.0;
    switch (y_count & 3) {
        case 1: phase_re = 0.0; phase_im = 1.0; break;
        case 2: phase_re = -1.0; phase_im = 0.0; break;
        case 3: phase_re = 0.0; phase_im = -1.0; break;
        default: break;
    }
    double sum_re = 0.0;
    const int64_t n = static_cast<int64_t>(dim);
    QV_OMP(omp parallel for reduction(+:sum_re) schedule(static) if(dim >= 4096))
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t j = static_cast<size_t>(idx);
        const size_t k = j ^ x_mask;
        uint64_t m = static_cast<uint64_t>(j & z_mask);
        int parity = 0;
        while (m) { m &= (m - 1); parity ^= 1; }
        const double sgn = parity ? -1.0 : 1.0;
        const double pr = re[k] * re[j] + im[k] * im[j];
        const double pi = re[k] * im[j] - im[k] * re[j];
        sum_re += sgn * (pr * phase_re - pi * phase_im);
    }
    *out = sum_re;
    return QV_OK;
}

// Draws `shots` basis-state indices from |psi|^2 (normalised here) into out_samples.
QV_API int32_t qv_sv_sample_shots(
    int32_t num_qubits,
    const double* re,
    const double* im,
    int32_t shots,
    uint32_t seed,
    uint32_t* out_samples   // [shots]
) {
    if (!re || !im || !out_samples || num_qubits <= 0 || num_qubits > kMaxQubits || shots <= 0) return QV_ERR_ARG;
    const size_t dim = size_t(1) << num_qubits;
    std::vector<double> cdf(dim);
    double acc = 0.0;
    for (size_t i = 0; i < dim; ++i) {
        acc += re[i] * re[i] + im[i] * im[i];
        cdf[i] = acc;
    }
    if (!(acc > 0.0) || !std::isfinite(acc)) return QV_ERR_NUMERIC;
    const double inv = 1.0 / acc;
    for (size_t i = 0; i < dim; ++i) cdf[i] *= inv;
    cdf[dim - 1] = 1.0;

    QV_OMP(omp parallel if(shots >= 2048))
    {
        const int tid = qv::thread_id();
        std::mt19937_64 rng(static_cast<uint64_t>(seed) ^ (static_cast<uint64_t>(tid + 1) * 0x9E3779B97F4A7C15ULL));
        std::uniform_real_distribution<double> uni(0.0, 1.0);
        QV_OMP(omp for schedule(static))
        for (int32_t s = 0; s < shots; ++s) {
            const double u = uni(rng);
            auto it = std::lower_bound(cdf.begin(), cdf.end(), u);
            size_t idx = static_cast<size_t>(it - cdf.begin());
            if (idx >= dim) idx = dim - 1;
            out_samples[s] = static_cast<uint32_t>(idx);
        }
    }
    return QV_OK;
}
