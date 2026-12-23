// Lowest eigenvalues of a Hamiltonian given as a sum of Pauli strings,
// H = sum_k c_k P_k on up to 16 qubits, by the Lanczos method.
//
// H is never stored: y = H x is computed term by term. The Krylov basis is
// kept and fully re-orthogonalised (two Gram-Schmidt passes), so the projected
// matrix G = V^dagger H V is formed from the computed overlaps. When the basis
// reaches max_krylov_dim vectors the method restarts thickly: it keeps the
// Ritz vectors of the lowest eigenvalues and continues from the residual
// direction (Wu and Simon's thick-restart Lanczos).
//
// Every reported eigenvalue comes with the norm of its residual
// ||H u - theta u||, computed explicitly with an extra product by H, and a
// flag saying whether that norm is below tol * max(1, sum_k |c_k|). The run
// stops when the four lowest Ritz pairs are converged, when the Krylov space
// is invariant (then the results are exact), or after max_matvecs products.
// One start vector finds every distinct eigenvalue once: the extra copies of a
// degenerate eigenvalue are not listed, and fewer than four values come back
// when the operator has fewer than four distinct eigenvalues.

#include <algorithm>
#include <cmath>
#include <complex>
#include <cstdint>
#include <numeric>
#include <vector>

#include "qv_common.h"

namespace {

using cd = std::complex<double>;

inline uint32_t popcnt32(uint32_t x) {
    uint32_t c = 0;
    while (x) {
        x &= (x - 1);
        ++c;
    }
    return c;
}

struct PauliTerm {
    double coeff;
    uint32_t x_mask;   // bits where Pauli is X or Y
    uint32_t z_mask;   // bits where Pauli is Z or Y
    cd y_phase;        // i^(number of Y): P|s> = i^{#Y} (-1)^{popcount(s & z_mask)} |s ^ x_mask>
};

// y = H x without storing H (each Pauli term maps basis state s to s ^ x_mask)
void apply_pauli_hamiltonian(
    const std::vector<PauliTerm>& terms,
    const std::vector<cd>& x,
    std::vector<cd>& y,
    size_t dim
) {
    const int64_t n_dim = static_cast<int64_t>(dim);
    const size_t n_terms = terms.size();
    QV_OMP(omp parallel for schedule(static) if(dim >= 512))
    for (int64_t r = 0; r < n_dim; ++r) {
        const uint32_t ru = static_cast<uint32_t>(r);
        cd acc(0.0, 0.0);
        for (size_t k = 0; k < n_terms; ++k) {
            const auto& tm = terms[k];
            const uint32_t su = ru ^ tm.x_mask;
            const uint32_t parity = popcnt32(su & tm.z_mask) & 1U;
            const double sgn = parity ? -tm.coeff : tm.coeff;
            acc += (sgn * tm.y_phase) * x[static_cast<size_t>(su)];
        }
        y[static_cast<size_t>(r)] = acc;
    }
}

// Eigenvalues (ascending) and eigenvectors (columns) of a small real symmetric matrix, by Jacobi rotations
void small_sym_eigh(
    std::vector<double> A,
    int n,
    std::vector<double>& evals_out,
    std::vector<double>& V_out
) {
    V_out.assign(static_cast<size_t>(n) * static_cast<size_t>(n), 0.0);
    for (int i = 0; i < n; ++i) V_out[static_cast<size_t>(i) * n + i] = 1.0;

    for (int sweep = 0; sweep < 60; ++sweep) {
        double max_off = 0.0;
        for (int p = 0; p < n - 1; ++p) {
            for (int q = p + 1; q < n; ++q) {
                const double apq = A[static_cast<size_t>(p) * n + q];
                const double abs_apq = std::abs(apq);
                if (abs_apq > max_off) max_off = abs_apq;
                if (abs_apq < 1e-14) continue;
                const double app = A[static_cast<size_t>(p) * n + p];
                const double aqq = A[static_cast<size_t>(q) * n + q];
                const double tau = (aqq - app) / (2.0 * apq);
                const double t = (tau >= 0.0 ? 1.0 : -1.0) / (std::abs(tau) + std::hypot(1.0, tau));
                const double c = 1.0 / std::hypot(1.0, t);
                const double s = t * c;
                A[static_cast<size_t>(p) * n + p] = app - t * apq;
                A[static_cast<size_t>(q) * n + q] = aqq + t * apq;
                A[static_cast<size_t>(p) * n + q] = 0.0;
                A[static_cast<size_t>(q) * n + p] = 0.0;
                for (int r = 0; r < n; ++r) {
                    if (r == p || r == q) continue;
                    const double arp = A[static_cast<size_t>(r) * n + p];
                    const double arq = A[static_cast<size_t>(r) * n + q];
                    const double nrp = c * arp - s * arq;
                    const double nrq = s * arp + c * arq;
                    A[static_cast<size_t>(r) * n + p] = nrp;
                    A[static_cast<size_t>(p) * n + r] = nrp;
                    A[static_cast<size_t>(r) * n + q] = nrq;
                    A[static_cast<size_t>(q) * n + r] = nrq;
                }
                for (int r = 0; r < n; ++r) {
                    const double vp = V_out[static_cast<size_t>(r) * n + p];
                    const double vq = V_out[static_cast<size_t>(r) * n + q];
                    V_out[static_cast<size_t>(r) * n + p] = c * vp - s * vq;
                    V_out[static_cast<size_t>(r) * n + q] = s * vp + c * vq;
                }
            }
        }
        if (max_off < 1e-13) break;
    }

    std::vector<int> perm(static_cast<size_t>(n));
    std::iota(perm.begin(), perm.end(), 0);
    std::sort(perm.begin(), perm.end(), [&](int a, int b) {
        return A[static_cast<size_t>(a) * n + a] < A[static_cast<size_t>(b) * n + b];
    });
    evals_out.resize(static_cast<size_t>(n));
    std::vector<double> V_sorted(static_cast<size_t>(n) * static_cast<size_t>(n), 0.0);
    for (int k = 0; k < n; ++k) {
        const int src = perm[static_cast<size_t>(k)];
        evals_out[static_cast<size_t>(k)] = A[static_cast<size_t>(src) * n + src];
        for (int r = 0; r < n; ++r) {
            V_sorted[static_cast<size_t>(r) * n + k] = V_out[static_cast<size_t>(r) * n + src];
        }
    }
    V_out = std::move(V_sorted);
}

double norm2(const std::vector<cd>& v) {
    double s = 0.0;
    for (const cd& z : v) s += std::norm(z);
    return s;
}

cd dot(const std::vector<cd>& a, const std::vector<cd>& b) {  // <a|b>
    double re = 0.0, im = 0.0;
    const int64_t n = static_cast<int64_t>(a.size());
    QV_OMP(omp parallel for reduction(+:re,im) schedule(static) if(n >= 4096))
    for (int64_t i = 0; i < n; ++i) {
        const cd p = std::conj(a[static_cast<size_t>(i)]) * b[static_cast<size_t>(i)];
        re += p.real();
        im += p.imag();
    }
    return cd(re, im);
}

}  // namespace

// pauli_codes: [num_terms * num_qubits], 0=I, 1=X, 2=Y, 3=Z; entry q of a term acts on qubit q.
// Outputs: up to four lowest Ritz values (ascending), their residual norms and converged flags (1/0),
// <Z_q> in the lowest Ritz vector, and out_info = {number of values written, products by H used}.
// Entries past the number of values are left at 0.
QV_API int32_t qv_lanczos_pauli(
    int32_t num_qubits,
    int32_t num_terms,
    const double* coeffs,
    const uint8_t* pauli_codes,
    int32_t max_krylov_dim,     // 8..200
    int32_t max_matvecs,        // >= max_krylov_dim
    double tol,                 // > 0, e.g. 1e-9
    uint64_t seed,
    double* out_eigenvalues,    // [4]
    double* out_residuals,      // [4]
    int32_t* out_converged,     // [4]
    double* out_z_ground,       // [num_qubits]
    int32_t* out_info           // [2]
) {
    if (!coeffs || !pauli_codes || !out_eigenvalues || !out_residuals || !out_converged || !out_z_ground ||
        !out_info || num_qubits < 1 || num_qubits > 16 || num_terms < 1 || num_terms > 100000 ||
        max_krylov_dim < 8 || max_krylov_dim > 200 || max_matvecs < max_krylov_dim || !(tol > 0.0) || !qv::finite(tol)) {
        return QV_ERR_ARG;
    }
    const size_t dim = size_t{1} << static_cast<unsigned>(num_qubits);
    const int m_max = static_cast<int>(std::min<size_t>(dim, static_cast<size_t>(max_krylov_dim)));
    const int n_want = std::min(4, m_max);

    std::vector<PauliTerm> terms;
    terms.reserve(static_cast<size_t>(num_terms));
    static constexpr cd kIPow[4] = {cd(1, 0), cd(0, 1), cd(-1, 0), cd(0, -1)};
    double h_scale = 0.0;
    for (int32_t t = 0; t < num_terms; ++t) {
        if (!qv::finite(coeffs[t])) return QV_ERR_ARG;
        uint32_t xm = 0, zm = 0;
        int ny = 0;
        for (int32_t q = 0; q < num_qubits; ++q) {
            const uint8_t p = pauli_codes[static_cast<size_t>(t) * static_cast<size_t>(num_qubits) + static_cast<size_t>(q)];
            if (p > 3) return QV_ERR_ARG;
            if (p == 1) xm |= (1U << static_cast<unsigned>(q));
            else if (p == 2) { xm |= (1U << static_cast<unsigned>(q)); zm |= (1U << static_cast<unsigned>(q)); ++ny; }
            else if (p == 3) zm |= (1U << static_cast<unsigned>(q));
        }
        if (coeffs[t] == 0.0) continue;
        h_scale += std::abs(coeffs[t]);
        terms.push_back({coeffs[t], xm, zm, kIPow[ny & 3]});
    }
    const double res_tol = tol * std::max(1.0, h_scale);

    // deterministic random start vector
    std::vector<std::vector<cd>> V;
    V.reserve(static_cast<size_t>(m_max) + 1);
    {
        std::vector<cd> v0(dim);
        uint64_t rng = seed ? seed : 0x9e3779b97f4a7c15ULL;
        for (size_t i = 0; i < dim; ++i) {
            rng += 0x9e3779b97f4a7c15ULL;
            uint64_t z = (rng ^ (rng >> 30)) * 0xbf58476d1ce4e5b9ULL;
            z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
            z ^= z >> 31;
            v0[i] = cd(static_cast<double>(z >> 11) * 0x1.0p-53 - 0.5, static_cast<double>(z & 0xFFFFF) * 0x1.0p-20 - 0.5);
        }
        const double inv = 1.0 / std::sqrt(norm2(v0));
        for (cd& z : v0) z *= inv;
        V.push_back(std::move(v0));
    }

    std::vector<double> G(static_cast<size_t>(m_max + 1) * static_cast<size_t>(m_max + 1), 0.0);
    auto g = [&](int i, int j) -> double& { return G[static_cast<size_t>(i) * static_cast<size_t>(m_max + 1) + static_cast<size_t>(j)]; };
    int processed = 0;   // V[0..processed-1] have their column of G
    int matvecs = 0;
    std::vector<cd> w(dim);
    std::vector<double> theta, Y;
    double w_norm = 0.0;
    bool invariant = false;

    auto ritz = [&](int k) {  // eigen-decomposition of the k x k leading block of G
        std::vector<double> A(static_cast<size_t>(k) * static_cast<size_t>(k));
        for (int i = 0; i < k; ++i)
            for (int j = 0; j < k; ++j) A[static_cast<size_t>(i) * k + j] = g(i, j);
        small_sym_eigh(A, k, theta, Y);
    };

    while (true) {
        const int j = processed;  // process V[j]
        apply_pauli_hamiltonian(terms, V[static_cast<size_t>(j)], w, dim);
        ++matvecs;
        for (int i = 0; i <= j; ++i) g(i, j) = 0.0;
        for (int pass = 0; pass < 2; ++pass) {
            for (int i = 0; i <= j; ++i) {
                const cd ov = dot(V[static_cast<size_t>(i)], w);
                g(i, j) += ov.real();
                const int64_t n = static_cast<int64_t>(dim);
                const auto& vi = V[static_cast<size_t>(i)];
                QV_OMP(omp parallel for schedule(static) if(n >= 4096))
                for (int64_t r = 0; r < n; ++r) w[static_cast<size_t>(r)] -= ov * vi[static_cast<size_t>(r)];
            }
        }
        for (int i = 0; i < j; ++i) g(j, i) = g(i, j);
        processed = j + 1;
        w_norm = std::sqrt(norm2(w));
        invariant = (w_norm < 1e-12 * std::max(1.0, h_scale)) || (processed == static_cast<int>(dim));

        // Ritz pairs of the current basis (every fifth step, and whenever the step may be the last);
        // the residual of pair i is w_norm * |Y[last, i]|
        const bool look = invariant || processed == m_max || matvecs >= max_matvecs || processed % 5 == 0;
        if (look) ritz(processed);
        const int k_have = std::min(n_want, processed);
        bool all_conv = look && (k_have == n_want);
        for (int i = 0; all_conv && i < k_have; ++i) {
            if (w_norm * std::abs(Y[static_cast<size_t>(processed - 1) * processed + i]) > 0.1 * res_tol) all_conv = false;
        }
        if (invariant || all_conv || matvecs >= max_matvecs) break;

        if (processed < m_max) {
            std::vector<cd> nv(dim);
            const double inv = 1.0 / w_norm;
            for (size_t r = 0; r < dim; ++r) nv[r] = w[r] * inv;
            V.push_back(std::move(nv));
            continue;
        }
        // thick restart: keep the Ritz vectors of the lowest k_keep values, continue from w
        const int k_keep = std::max(n_want + 2, m_max / 2);
        std::vector<std::vector<cd>> U(static_cast<size_t>(k_keep), std::vector<cd>(dim, cd(0.0, 0.0)));
        for (int c = 0; c < k_keep; ++c) {
            auto& u = U[static_cast<size_t>(c)];
            for (int i = 0; i < processed; ++i) {
                const double y = Y[static_cast<size_t>(i) * processed + c];
                if (y == 0.0) continue;
                const auto& vi = V[static_cast<size_t>(i)];
                for (size_t r = 0; r < dim; ++r) u[r] += y * vi[r];
            }
        }
        std::fill(G.begin(), G.end(), 0.0);
        for (int c = 0; c < k_keep; ++c) g(c, c) = theta[static_cast<size_t>(c)];
        V = std::move(U);
        std::vector<cd> nv(dim);
        const double inv = 1.0 / w_norm;
        for (size_t r = 0; r < dim; ++r) nv[r] = w[r] * inv;
        V.push_back(std::move(nv));
        processed = k_keep;
    }

    // Ritz vectors of the lowest values, explicit residuals, <Z> in the lowest one
    const int k_out = std::min(n_want, processed);
    std::vector<cd> u(dim), hu(dim);
    for (int c = 0; c < 4; ++c) {
        out_eigenvalues[c] = 0.0;
        out_residuals[c] = 0.0;
        out_converged[c] = 0;
        if (c >= k_out) continue;
        std::fill(u.begin(), u.end(), cd(0.0, 0.0));
        for (int i = 0; i < processed; ++i) {
            const double y = Y[static_cast<size_t>(i) * processed + c];
            const auto& vi = V[static_cast<size_t>(i)];
            for (size_t r = 0; r < dim; ++r) u[r] += y * vi[r];
        }
        const double un = std::sqrt(norm2(u));
        for (cd& z : u) z /= un;
        apply_pauli_hamiltonian(terms, u, hu, dim);
        ++matvecs;
        const double th = theta[static_cast<size_t>(c)];
        double rs = 0.0;
        for (size_t r = 0; r < dim; ++r) rs += std::norm(hu[r] - th * u[r]);
        out_eigenvalues[c] = th;
        out_residuals[c] = std::sqrt(rs);
        out_converged[c] = (out_residuals[c] <= res_tol) ? 1 : 0;
        if (c == 0) {
            for (int32_t q = 0; q < num_qubits; ++q) {
                const size_t bit = size_t{1} << static_cast<unsigned>(q);
                double z_acc = 0.0;
                for (size_t r = 0; r < dim; ++r) z_acc += (r & bit) ? -std::norm(u[r]) : std::norm(u[r]);
                out_z_ground[q] = z_acc;
            }
        }
    }
    out_info[0] = k_out;
    out_info[1] = matvecs;
    for (int c = 0; c < 4; ++c) {
        if (!std::isfinite(out_eigenvalues[c]) || !std::isfinite(out_residuals[c])) return QV_ERR_NUMERIC;
    }
    return QV_OK;
}
