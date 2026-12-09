// QuantumVista Cloud v4.2 — C++20 OpenMP Exact Density-Matrix & Kraus Channel Simulator
// Simulates exact 2^n x 2^n density matrices (up to n=10 qubits -> 1024x1024 complex)
// with unitary 1Q/2Q gates + exact Amplitude Damping (T1), Phase Damping (T_phi) & Depolarizing channels.

#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

#if defined(_WIN32)
#define QV_API extern "C" __declspec(dllexport)
#else
#define QV_API extern "C" __attribute__((visibility("default")))
#endif

namespace {

constexpr double INV_SQRT2 = 0.70710678118654752440;

struct Cpx {
    double r;
    double i;
};

inline Cpx cmul(Cpx a, Cpx b) { return {a.r * b.r - a.i * b.i, a.r * b.i + a.i * b.r}; }
inline Cpx cmul_conj(Cpx a, Cpx b) { return {a.r * b.r + a.i * b.i, a.i * b.r - a.r * b.i}; }
inline Cpx cadd(Cpx a, Cpx b) { return {a.r + b.r, a.i + b.i}; }

inline void get_1q_gate(int32_t code, double p0, double p1, double p2, Cpx u[4]) {
    // u = [u00, u01, u10, u11]
    u[0] = {1.0, 0.0}; u[1] = {0.0, 0.0}; u[2] = {0.0, 0.0}; u[3] = {1.0, 0.0};
    switch (code) {
        case 1: // X
            u[0] = {0, 0}; u[1] = {1, 0}; u[2] = {1, 0}; u[3] = {0, 0}; break;
        case 2: // Y
            u[0] = {0, 0}; u[1] = {0, -1}; u[2] = {0, 1}; u[3] = {0, 0}; break;
        case 3: // Z
            u[0] = {1, 0}; u[1] = {0, 0}; u[2] = {0, 0}; u[3] = {-1, 0}; break;
        case 4: // H
            u[0] = {INV_SQRT2, 0}; u[1] = {INV_SQRT2, 0}; u[2] = {INV_SQRT2, 0}; u[3] = {-INV_SQRT2, 0}; break;
        case 5: // S
            u[3] = {0, 1}; break;
        case 6: // SDG
            u[3] = {0, -1}; break;
        case 7: // T
            u[3] = {INV_SQRT2, INV_SQRT2}; break;
        case 8: // TDG
            u[3] = {INV_SQRT2, -INV_SQRT2}; break;
        case 9: // SX
            u[0] = {0.5, 0.5}; u[1] = {0.5, -0.5}; u[2] = {0.5, -0.5}; u[3] = {0.5, 0.5}; break;
        case 10: { // RX
            double c = std::cos(0.5 * p0), s = std::sin(0.5 * p0);
            u[0] = {c, 0}; u[1] = {0, -s}; u[2] = {0, -s}; u[3] = {c, 0}; break;
        }
        case 11: { // RY
            double c = std::cos(0.5 * p0), s = std::sin(0.5 * p0);
            u[0] = {c, 0}; u[1] = {-s, 0}; u[2] = {s, 0}; u[3] = {c, 0}; break;
        }
        case 12: { // RZ
            double c = std::cos(0.5 * p0), s = std::sin(0.5 * p0);
            u[0] = {c, -s}; u[3] = {c, s}; break;
        }
        case 13: { // U3(theta, phi, lam)
            double c = std::cos(0.5 * p0), s = std::sin(0.5 * p0);
            u[0] = {c, 0};
            u[1] = {-std::cos(p2) * s, -std::sin(p2) * s};
            u[2] = {std::cos(p1) * s, std::sin(p1) * s};
            u[3] = {std::cos(p1 + p2) * c, std::sin(p1 + p2) * c};
            break;
        }
        default: break;
    }
}

void apply_1q_unitary_dm(double* re, double* im, int32_t dim, int32_t q, const Cpx u[4]) {
    const int32_t bit = 1 << q;
    // Step 1: rho <- U_q * rho (transform row pairs for every col)
    #pragma omp parallel for schedule(static) if(dim >= 64)
    for (int32_t r0 = 0; r0 < dim; ++r0) {
        if (r0 & bit) continue;
        int32_t r1 = r0 | bit;
        double* r0_re = re + static_cast<size_t>(r0) * dim;
        double* r0_im = im + static_cast<size_t>(r0) * dim;
        double* r1_re = re + static_cast<size_t>(r1) * dim;
        double* r1_im = im + static_cast<size_t>(r1) * dim;
        for (int32_t c = 0; c < dim; ++c) {
            Cpx a{r0_re[c], r0_im[c]};
            Cpx b{r1_re[c], r1_im[c]};
            Cpx n0 = cadd(cmul(u[0], a), cmul(u[1], b));
            Cpx n1 = cadd(cmul(u[2], a), cmul(u[3], b));
            r0_re[c] = n0.r; r0_im[c] = n0.i;
            r1_re[c] = n1.r; r1_im[c] = n1.i;
        }
    }
    // Step 2: rho <- rho * U_q^dag (transform col pairs for every row)
    #pragma omp parallel for schedule(static) if(dim >= 64)
    for (int32_t r = 0; r < dim; ++r) {
        double* row_re = re + static_cast<size_t>(r) * dim;
        double* row_im = im + static_cast<size_t>(r) * dim;
        for (int32_t c0 = 0; c0 < dim; ++c0) {
            if (c0 & bit) continue;
            int32_t c1 = c0 | bit;
            Cpx a{row_re[c0], row_im[c0]};
            Cpx b{row_re[c1], row_im[c1]};
            Cpx n0 = cadd(cmul_conj(a, u[0]), cmul_conj(b, u[1]));
            Cpx n1 = cadd(cmul_conj(a, u[2]), cmul_conj(b, u[3]));
            row_re[c0] = n0.r; row_im[c0] = n0.i;
            row_re[c1] = n1.r; row_im[c1] = n1.i;
        }
    }
}

void apply_cx_dm(double* re, double* im, int32_t dim, int32_t ctrl, int32_t tgt) {
    const int32_t cbit = 1 << ctrl;
    const int32_t tbit = 1 << tgt;
    // Swap rows (r0, r1) when ctrl bit is 1
    #pragma omp parallel for schedule(static) if(dim >= 64)
    for (int32_t r0 = 0; r0 < dim; ++r0) {
        if (!(r0 & cbit) || (r0 & tbit)) continue;
        int32_t r1 = r0 | tbit;
        double* a_re = re + static_cast<size_t>(r0) * dim;
        double* a_im = im + static_cast<size_t>(r0) * dim;
        double* b_re = re + static_cast<size_t>(r1) * dim;
        double* b_im = im + static_cast<size_t>(r1) * dim;
        for (int32_t c = 0; c < dim; ++c) {
            std::swap(a_re[c], b_re[c]);
            std::swap(a_im[c], b_im[c]);
        }
    }
    // Swap cols (c0, c1) when ctrl bit is 1
    #pragma omp parallel for schedule(static) if(dim >= 64)
    for (int32_t r = 0; r < dim; ++r) {
        double* row_re = re + static_cast<size_t>(r) * dim;
        double* row_im = im + static_cast<size_t>(r) * dim;
        for (int32_t c0 = 0; c0 < dim; ++c0) {
            if (!(c0 & cbit) || (c0 & tbit)) continue;
            int32_t c1 = c0 | tbit;
            std::swap(row_re[c0], row_re[c1]);
            std::swap(row_im[c0], row_im[c1]);
        }
    }
}

void apply_cz_dm(double* re, double* im, int32_t dim, int32_t ctrl, int32_t tgt) {
    const int32_t mask = (1 << ctrl) | (1 << tgt);
    #pragma omp parallel for schedule(static) if(dim >= 64)
    for (int32_t r = 0; r < dim; ++r) {
        int r_flip = ((r & mask) == mask) ? 1 : 0;
        double* row_re = re + static_cast<size_t>(r) * dim;
        double* row_im = im + static_cast<size_t>(r) * dim;
        for (int32_t c = 0; c < dim; ++c) {
            int c_flip = ((c & mask) == mask) ? 1 : 0;
            if (r_flip ^ c_flip) {
                row_re[c] = -row_re[c];
                row_im[c] = -row_im[c];
            }
        }
    }
}

void apply_depol_1q_dm(double* re, double* im, int32_t dim, int32_t q, double p) {
    if (p <= 0.0) return;
    const int32_t bit = 1 << q;
    const double keep = 1.0 - (2.0 / 3.0) * p;
    const double mix = (2.0 / 3.0) * p;
    const double off = 1.0 - (4.0 / 3.0) * p;

    #pragma omp parallel for schedule(static) if(dim >= 64)
    for (int32_t r0 = 0; r0 < dim; ++r0) {
        if (r0 & bit) continue;
        int32_t r1 = r0 | bit;
        double* r0_re = re + static_cast<size_t>(r0) * dim;
        double* r0_im = im + static_cast<size_t>(r0) * dim;
        double* r1_re = re + static_cast<size_t>(r1) * dim;
        double* r1_im = im + static_cast<size_t>(r1) * dim;
        for (int32_t c0 = 0; c0 < dim; ++c0) {
            if (c0 & bit) continue;
            int32_t c1 = c0 | bit;
            double a_re = r0_re[c0], a_im = r0_im[c0];
            double d_re = r1_re[c1], d_im = r1_im[c1];
            r0_re[c0] = keep * a_re + mix * d_re;
            r0_im[c0] = keep * a_im + mix * d_im;
            r1_re[c1] = mix * a_re + keep * d_re;
            r1_im[c1] = mix * a_im + keep * d_im;

            r0_re[c1] *= off; r0_im[c1] *= off;
            r1_re[c0] *= off; r1_im[c0] *= off;
        }
    }
}

void apply_t1_tphi_1q_dm(double* re, double* im, int32_t dim, int32_t q, double gamma_t1, double damp_off) {
    if (gamma_t1 <= 0.0 && damp_off >= 1.0 - 1e-15) return;
    const int32_t bit = 1 << q;
    const double keep11 = 1.0 - gamma_t1;
    const double off_scale = std::sqrt(std::max(0.0, keep11)) * damp_off;

    #pragma omp parallel for schedule(static) if(dim >= 64)
    for (int32_t r0 = 0; r0 < dim; ++r0) {
        if (r0 & bit) continue;
        int32_t r1 = r0 | bit;
        double* r0_re = re + static_cast<size_t>(r0) * dim;
        double* r0_im = im + static_cast<size_t>(r0) * dim;
        double* r1_re = re + static_cast<size_t>(r1) * dim;
        double* r1_im = im + static_cast<size_t>(r1) * dim;
        for (int32_t c0 = 0; c0 < dim; ++c0) {
            if (c0 & bit) continue;
            int32_t c1 = c0 | bit;
            r0_re[c0] += gamma_t1 * r1_re[c1];
            r0_im[c0] += gamma_t1 * r1_im[c1];
            r1_re[c1] *= keep11;
            r1_im[c1] *= keep11;

            r0_re[c1] *= off_scale; r0_im[c1] *= off_scale;
            r1_re[c0] *= off_scale; r1_im[c0] *= off_scale;
        }
    }
}

} // namespace

// Run exact C++20 OpenMP noisy density-matrix simulation:
//   Supports n <= 10 qubits with per-1Q/2Q depolarizing noise + T1/T2 thermal relaxation after every gate.
QV_API int32_t qv_dm_run_noisy_circuit(
    int32_t num_qubits,
    double* rho_re,      // dim x dim row-major (initialized by caller or zeroed with rho[0,0]=1)
    double* rho_im,
    const int32_t* codes,
    const int32_t* tgts,
    const int32_t* ctrls,
    const double* p0,
    const double* p1,
    const double* p2,
    int32_t num_ops,
    double p_depol_1q,
    double p_depol_2q,
    double t1_us,
    double t2_us,
    double gate_1q_ns,
    double gate_2q_ns,
    double* out_purity,
    double* out_trace
) {
    if (num_qubits < 1 || num_qubits > 10 || !rho_re || !rho_im) return -1;
    const int32_t dim = 1 << num_qubits;

    auto compute_t1_tphi = [&](double dt_ns, double& g1, double& d_off) {
        g1 = 0.0; d_off = 1.0;
        if (dt_ns <= 0.0 || t1_us <= 0.0) return;
        double dt_us = dt_ns * 1e-3;
        g1 = 1.0 - std::exp(-dt_us / t1_us);
        if (t2_us > 0.0) {
            double r_phi = std::max(0.0, (1.0 / t2_us) - 0.5 / t1_us);
            d_off = std::exp(-dt_us * r_phi);
        }
    };

    double g1_1q = 0.0, doff_1q = 1.0, g1_2q = 0.0, doff_2q = 1.0;
    compute_t1_tphi(gate_1q_ns, g1_1q, doff_1q);
    compute_t1_tphi(gate_2q_ns, g1_2q, doff_2q);

    for (int32_t op = 0; op < num_ops; ++op) {
        int32_t code = codes[op];
        int32_t t = tgts[op];
        int32_t c = ctrls[op];
        if (code == 20) { // CX
            apply_cx_dm(rho_re, rho_im, dim, c, t);
            apply_depol_1q_dm(rho_re, rho_im, dim, c, p_depol_2q * 0.5);
            apply_depol_1q_dm(rho_re, rho_im, dim, t, p_depol_2q * 0.5);
            apply_t1_tphi_1q_dm(rho_re, rho_im, dim, c, g1_2q, doff_2q);
            apply_t1_tphi_1q_dm(rho_re, rho_im, dim, t, g1_2q, doff_2q);
        } else if (code == 21) { // CZ
            apply_cz_dm(rho_re, rho_im, dim, c, t);
            apply_depol_1q_dm(rho_re, rho_im, dim, c, p_depol_2q * 0.5);
            apply_depol_1q_dm(rho_re, rho_im, dim, t, p_depol_2q * 0.5);
            apply_t1_tphi_1q_dm(rho_re, rho_im, dim, c, g1_2q, doff_2q);
            apply_t1_tphi_1q_dm(rho_re, rho_im, dim, t, g1_2q, doff_2q);
        } else if (code == 22) { // SWAP = 3 CX
            apply_cx_dm(rho_re, rho_im, dim, c, t);
            apply_cx_dm(rho_re, rho_im, dim, t, c);
            apply_cx_dm(rho_re, rho_im, dim, c, t);
        } else {
            Cpx u[4];
            get_1q_gate(code, p0[op], p1[op], p2[op], u);
            apply_1q_unitary_dm(rho_re, rho_im, dim, t, u);
            if (code != 12) { // Virtual-Z (RZ) is zero-time & zero-noise on superconducting QPU!
                apply_depol_1q_dm(rho_re, rho_im, dim, t, p_depol_1q);
                apply_t1_tphi_1q_dm(rho_re, rho_im, dim, t, g1_1q, doff_1q);
            }
        }
    }

    double tr = 0.0;
    double pur = 0.0;
    #pragma omp parallel for reduction(+:tr,pur) schedule(static) if(dim >= 64)
    for (int32_t r = 0; r < dim; ++r) {
        tr += rho_re[static_cast<size_t>(r) * dim + r];
        const double* rr = rho_re + static_cast<size_t>(r) * dim;
        const double* ri = rho_im + static_cast<size_t>(r) * dim;
        for (int32_t c = 0; c < dim; ++c) {
            pur += rr[c] * rr[c] + ri[c] * ri[c];
        }
    }
    if (out_trace) *out_trace = tr;
    if (out_purity) *out_purity = pur;
    return 0;
}
