// QuantumVista Cloud v4.5 — C++20 OpenMP Parallel Parameter-Shift VQA Gradient & Adam Optimizer
// Evaluates exact multi-term Pauli Hamiltonians H = sum_k c_k P_k on hardware-efficient ansatze
// (RY-RZ-CZ brickwork layers) and computes ALL 2*M analytic parameter-shift circuits in parallel
// across all OpenMP CPU threads in a single native call!

#include <algorithm>
#include <cmath>
#include <cstdint>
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

constexpr double HALF_PI = 1.57079632679489661923;

// Apply RY(theta) on qubit q of real-valued or complex SoA statevector
inline void apply_ry_soa(std::vector<double>& re, std::vector<double>& im, int n, int q, double theta) {
    const size_t dim = size_t{1} << n;
    const size_t step = size_t{1} << q;
    const size_t stride = step << 1;
    const double c = std::cos(0.5 * theta);
    const double s = std::sin(0.5 * theta);
    for (size_t base = 0; base < dim; base += stride) {
        for (size_t off = 0; off < step; ++off) {
            size_t i0 = base + off;
            size_t i1 = i0 + step;
            double r0 = re[i0], r1 = re[i1];
            double m0 = im[i0], m1 = im[i1];
            re[i0] = c * r0 - s * r1;
            re[i1] = s * r0 + c * r1;
            im[i0] = c * m0 - s * m1;
            im[i1] = s * m0 + c * m1;
        }
    }
}

inline void apply_rz_soa(std::vector<double>& re, std::vector<double>& im, int n, int q, double theta) {
    const size_t dim = size_t{1} << n;
    const size_t bit = size_t{1} << q;
    const double c = std::cos(0.5 * theta);
    const double s = std::sin(0.5 * theta);
    for (size_t i = 0; i < dim; ++i) {
        double r = re[i], m = im[i];
        if (i & bit) {
            // exp(+i theta / 2)
            re[i] = c * r - s * m;
            im[i] = s * r + c * m;
        } else {
            // exp(-i theta / 2)
            re[i] = c * r + s * m;
            im[i] = -s * r + c * m;
        }
    }
}

inline void apply_cz_soa(std::vector<double>& re, std::vector<double>& im, int n, int q0, int q1) {
    const size_t dim = size_t{1} << n;
    const size_t mask = (size_t{1} << q0) | (size_t{1} << q1);
    for (size_t i = 0; i < dim; ++i) {
        if ((i & mask) == mask) {
            re[i] = -re[i];
            im[i] = -im[i];
        }
    }
}

// Compute exact <psi|P|psi> for a single Pauli string encoded as pauli_codes[0..n-1] (0=I, 1=X, 2=Y, 3=Z)
inline double eval_single_pauli(
    const std::vector<double>& re,
    const std::vector<double>& im,
    int n,
    const uint8_t* p_codes
) {
    size_t x_mask = 0;
    size_t z_mask = 0;
    int n_y = 0;
    for (int q = 0; q < n; ++q) {
        uint8_t p = p_codes[q];
        if (p == 1) {
            x_mask |= (size_t{1} << q);
        } else if (p == 2) {
            x_mask |= (size_t{1} << q);
            z_mask |= (size_t{1} << q);
            ++n_y;
        } else if (p == 3) {
            z_mask |= (size_t{1} << q);
        }
    }

    const size_t dim = size_t{1} << n;
    // Phase of i^{n_y} * (-1)^{popcount(i & z_mask)}
    // Notice P|j> = i^{n_y} * (-1)^{popcount(j & z_mask)} |j ^ x_mask>
    // Wait: for Hermitian P = tensor of {I,X,Y,Z}, Y|0> = +i|1>, Y|1> = -i|0>
    // Let j_bits = popcount(j & z_mask): each Y on bit=0 gives +i, on bit=1 gives -i = +i*(-1).
    // So P|j> = (i)^{n_y} * (-1)^{popcount(j & z_mask)} |j ^ x_mask>!
    double sum_re = 0.0;
    double sum_im = 0.0;
    for (size_t j = 0; j < dim; ++j) {
        size_t i = j ^ x_mask;
        // Count parity of (j & z_mask)
        size_t v = j & z_mask;
        int par = 0;
        while (v) { v &= (v - 1); par ^= 1; }
        double sgn = par ? -1.0 : 1.0;
        // conj(psi[i]) * psi[j] * sgn
        double cr = re[i] * re[j] + im[i] * im[j];
        double ci = re[i] * im[j] - im[i] * re[j];
        sum_re += sgn * cr;
        sum_im += sgn * ci;
    }

    // Multiply (sum_re + i * sum_im) by i^{n_y} and take real part!
    int mod4 = n_y & 3;
    if (mod4 == 0) return sum_re;
    if (mod4 == 1) return -sum_im;
    if (mod4 == 2) return -sum_re;
    return sum_im;
}

// Evaluate Hardware-Efficient Ansatz energy <psi(theta)|H|psi(theta)>
// Parameter layout: num_layers layers, each layer has n RY params (+ n RZ params if use_rz=1),
// followed by ring CZ entanglement, plus a final RY layer of size n!
// Total params M = num_layers * (use_rz ? 2*n : n) + n.
inline double eval_hea_energy(
    int n,
    int num_layers,
    int use_rz,
    const double* params,
    int num_terms,
    const double* coeffs,
    const uint8_t* pauli_terms,
    std::vector<double>& re,
    std::vector<double>& im
) {
    const size_t dim = size_t{1} << n;
    re.assign(dim, 0.0);
    im.assign(dim, 0.0);
    re[0] = 1.0;

    int p_idx = 0;
    for (int l = 0; l < num_layers; ++l) {
        for (int q = 0; q < n; ++q) {
            apply_ry_soa(re, im, n, q, params[p_idx++]);
        }
        if (use_rz) {
            for (int q = 0; q < n; ++q) {
                apply_rz_soa(re, im, n, q, params[p_idx++]);
            }
        }
        // Brickwork CZ entanglement
        for (int q = 0; q + 1 < n; q += 2) apply_cz_soa(re, im, n, q, q + 1);
        for (int q = 1; q + 1 < n; q += 2) apply_cz_soa(re, im, n, q, q + 1);
    }
    for (int q = 0; q < n; ++q) {
        apply_ry_soa(re, im, n, q, params[p_idx++]);
    }

    double energy = 0.0;
    for (int k = 0; k < num_terms; ++k) {
        energy += coeffs[k] * eval_single_pauli(re, im, n, &pauli_terms[static_cast<size_t>(k) * n]);
    }
    return energy;
}

} // namespace

// 1. Evaluate HEA energy + ALL M exact analytic parameter-shift gradients in parallel via OpenMP!
QV_API int32_t qv_vqa_energy_and_grad(
    int32_t num_qubits,
    int32_t num_layers,
    int32_t use_rz,
    const double* params,
    int32_t num_terms,
    const double* coeffs,
    const uint8_t* pauli_terms,
    double* out_energy,
    double* out_grad
) {
    if (num_qubits <= 0 || num_qubits > 14 || num_layers <= 0 || num_terms <= 0) return -1;
    const int n_params = num_layers * (use_rz ? 2 * num_qubits : num_qubits) + num_qubits;

    // Base energy
    std::vector<double> base_re, base_im;
    double e0 = eval_hea_energy(num_qubits, num_layers, use_rz, params, num_terms, coeffs, pauli_terms, base_re, base_im);
    if (out_energy) *out_energy = e0;

    if (out_grad) {
        #pragma omp parallel
        {
            std::vector<double> local_p(params, params + n_params);
            std::vector<double> re, im;

            #pragma omp for schedule(static)
            for (int j = 0; j < n_params; ++j) {
                double orig = local_p[j];
                local_p[j] = orig + HALF_PI;
                double ep = eval_hea_energy(num_qubits, num_layers, use_rz, local_p.data(), num_terms, coeffs, pauli_terms, re, im);
                local_p[j] = orig - HALF_PI;
                double em = eval_hea_energy(num_qubits, num_layers, use_rz, local_p.data(), num_terms, coeffs, pauli_terms, re, im);
                local_p[j] = orig;
                out_grad[j] = 0.5 * (ep - em);
            }
        }
    }
    return 0;
}

// 2. Full OpenMP-Accelerated VQE Optimizer (Exact Parameter-Shift + Adam) inside C++20!
QV_API int32_t qv_vqa_optimize_vqe_adam(
    int32_t num_qubits,
    int32_t num_layers,
    int32_t use_rz,
    int32_t num_terms,
    const double* coeffs,
    const uint8_t* pauli_terms,
    double learning_rate,
    int32_t max_iters,
    double* inout_params,
    double* out_energy_history,
    double* out_best_energy
) {
    if (num_qubits <= 0 || num_qubits > 14 || num_layers <= 0 || num_terms <= 0 || max_iters <= 0) return -1;
    const int n_params = num_layers * (use_rz ? 2 * num_qubits : num_qubits) + num_qubits;

    std::vector<double> grad(n_params, 0.0);
    std::vector<double> m_adam(n_params, 0.0);
    std::vector<double> v_adam(n_params, 0.0);
    std::vector<double> best_p(inout_params, inout_params + n_params);
    double best_e = 1e18;

    const double b1 = 0.9, b2 = 0.999, eps = 1e-8;
    double b1_t = 1.0, b2_t = 1.0;

    for (int it = 0; it < max_iters; ++it) {
        double e_cur = 0.0;
        qv_vqa_energy_and_grad(num_qubits, num_layers, use_rz, inout_params, num_terms, coeffs, pauli_terms, &e_cur, grad.data());
        if (out_energy_history) out_energy_history[it] = e_cur;
        if (e_cur < best_e) {
            best_e = e_cur;
            best_p.assign(inout_params, inout_params + n_params);
        }

        b1_t *= b1;
        b2_t *= b2;
        for (int j = 0; j < n_params; ++j) {
            m_adam[j] = b1 * m_adam[j] + (1.0 - b1) * grad[j];
            v_adam[j] = b2 * v_adam[j] + (1.0 - b2) * grad[j] * grad[j];
            double mh = m_adam[j] / (1.0 - b1_t);
            double vh = v_adam[j] / (1.0 - b2_t);
            inout_params[j] -= learning_rate * mh / (std::sqrt(vh) + eps);
        }
    }

    // Final evaluation at best_p
    std::vector<double> re, im;
    double e_end = eval_hea_energy(num_qubits, num_layers, use_rz, inout_params, num_terms, coeffs, pauli_terms, re, im);
    if (e_end < best_e) {
        best_e = e_end;
    } else {
        for (int j = 0; j < n_params; ++j) inout_params[j] = best_p[j];
    }
    if (out_best_energy) *out_best_energy = best_e;
    return 0;
}
