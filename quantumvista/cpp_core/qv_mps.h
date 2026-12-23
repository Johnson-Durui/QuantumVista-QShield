// Matrix product state shared by mps_engine.cpp and tebd_spin_chain.cpp.
//
// The n-qubit state is a chain of tensors A[q] (left bond, physical bit, right
// bond) in mixed canonical form: every tensor left of the orthogonality centre
// is left-orthonormal and every tensor right of it is right-orthonormal. A gate
// on neighbours (q, q+1) first moves the centre to q, so the singular values of
// the two-site block are the Schmidt coefficients of the state across bond q;
// keeping the largest chi_max of them is the best truncation in 2-norm, and the
// discarded weight is exact.

#pragma once

#include <algorithm>
#include <cmath>
#include <complex>
#include <cstdint>
#include <numeric>
#include <utility>
#include <vector>

#include "qv_common.h"
#include "qv_gates.h"

namespace qv {

using cd = std::complex<double>;

// Complex One-Sided Jacobi SVD for m x n matrix A (row-major), computing A = U * diag(S) * V^dag
// Works cleanly for arbitrary m, n (typically m, n <= 2*chi_max <= 64).
inline void complex_jacobi_svd(
    const std::vector<cd>& A_in,
    int m,
    int n,
    std::vector<cd>& U_out,     // m x r
    std::vector<double>& S_out, // r
    std::vector<cd>& Vdag_out   // r x n
) {
    // If m < n, transpose-conjugate A^dag (n x m), run SVD, and swap U/V!
    if (m < n) {
        std::vector<cd> Adag(static_cast<size_t>(n) * m);
        for (int r = 0; r < m; ++r)
            for (int c = 0; c < n; ++c)
                Adag[static_cast<size_t>(c) * m + r] = std::conj(A_in[static_cast<size_t>(r) * n + c]);
        std::vector<cd> Ut, Vdagt;
        complex_jacobi_svd(Adag, n, m, Ut, S_out, Vdagt);
        const int rank = static_cast<int>(S_out.size());
        // A = (Vdagt)^dag * S * (Ut)^dag
        U_out.assign(static_cast<size_t>(m) * rank, cd(0.0, 0.0));
        Vdag_out.assign(static_cast<size_t>(rank) * n, cd(0.0, 0.0));
        for (int i = 0; i < m; ++i)
            for (int k = 0; k < rank; ++k)
                U_out[static_cast<size_t>(i) * rank + k] = std::conj(Vdagt[static_cast<size_t>(k) * m + i]);
        for (int k = 0; k < rank; ++k)
            for (int j = 0; j < n; ++j)
                Vdag_out[static_cast<size_t>(k) * n + j] = std::conj(Ut[static_cast<size_t>(j) * rank + k]);
        return;
    }

    // Now m >= n: orthogonalize columns of W = A via Hermitian Jacobi rotations
    std::vector<cd> W = A_in;
    std::vector<cd> V(static_cast<size_t>(n) * n, cd(0.0, 0.0));
    for (int i = 0; i < n; ++i) V[static_cast<size_t>(i) * n + i] = cd(1.0, 0.0);

    constexpr int kMaxSweeps = 40;
    for (int sweep = 0; sweep < kMaxSweeps; ++sweep) {
        double max_off = 0.0;
        for (int p = 0; p < n - 1; ++p) {
            for (int q = p + 1; q < n; ++q) {
                double app = 0.0, aqq = 0.0;
                cd apq(0.0, 0.0);
                for (int r = 0; r < m; ++r) {
                    const cd wp = W[static_cast<size_t>(r) * n + p];
                    const cd wq = W[static_cast<size_t>(r) * n + q];
                    app += std::norm(wp);
                    aqq += std::norm(wq);
                    apq += std::conj(wp) * wq;
                }
                const double abs_apq = std::abs(apq);
                if (abs_apq <= 1e-14 * std::sqrt(app * aqq + 1e-30)) continue;
                max_off = std::max(max_off, abs_apq);

                // Phase factor e^{i*phi} = apq / |apq| so e^{-i*phi}*apq is real positive
                const cd e_iphi = apq / abs_apq;
                const cd e_mphi = std::conj(e_iphi);
                const double tau = (aqq - app) / (2.0 * abs_apq);
                const double t = (tau >= 0.0 ? 1.0 : -1.0) / (std::abs(tau) + std::hypot(1.0, tau));
                const double c = 1.0 / std::hypot(1.0, t);
                const double s = t * c;

                // Rotate columns p and q of W and V:
                // w'_p = c * w_p - s * e^{-i*phi} * w_q
                // w'_q = s * e^{i*phi} * w_p + c * w_q
                for (int r = 0; r < m; ++r) {
                    const cd wp = W[static_cast<size_t>(r) * n + p];
                    const cd wq = W[static_cast<size_t>(r) * n + q];
                    W[static_cast<size_t>(r) * n + p] = c * wp - s * e_mphi * wq;
                    W[static_cast<size_t>(r) * n + q] = s * e_iphi * wp + c * wq;
                }
                for (int r = 0; r < n; ++r) {
                    const cd vp = V[static_cast<size_t>(r) * n + p];
                    const cd vq = V[static_cast<size_t>(r) * n + q];
                    V[static_cast<size_t>(r) * n + p] = c * vp - s * e_mphi * vq;
                    V[static_cast<size_t>(r) * n + q] = s * e_iphi * vp + c * vq;
                }
            }
        }
        if (max_off < 1e-13) break;
    }

    // Extract column norms as singular values and sort descending
    std::vector<double> sig(n);
    for (int j = 0; j < n; ++j) {
        double nrm2 = 0.0;
        for (int r = 0; r < m; ++r) nrm2 += std::norm(W[static_cast<size_t>(r) * n + j]);
        sig[j] = std::sqrt(nrm2);
    }
    std::vector<int> perm(n);
    std::iota(perm.begin(), perm.end(), 0);
    std::sort(perm.begin(), perm.end(), [&](int a, int b) { return sig[a] > sig[b]; });

    S_out.resize(n);
    U_out.assign(static_cast<size_t>(m) * n, cd(0.0, 0.0));
    Vdag_out.assign(static_cast<size_t>(n) * n, cd(0.0, 0.0));

    for (int k = 0; k < n; ++k) {
        const int src = perm[k];
        const double s = sig[src];
        S_out[k] = s;
        const double inv_s = (s > 1e-15) ? (1.0 / s) : 0.0;
        for (int r = 0; r < m; ++r) {
            U_out[static_cast<size_t>(r) * n + k] = W[static_cast<size_t>(r) * n + src] * inv_s;
        }
        for (int c = 0; c < n; ++c) {
            // Vdag[k, c] = conj(V[c, src])
            Vdag_out[static_cast<size_t>(k) * n + c] = std::conj(V[static_cast<size_t>(c) * n + src]);
        }
    }
}

struct MpsSite {
    int dl;
    int dr;
    // data[(a * 2 + s) * dr + b]
    std::vector<cd> data;
};

struct MpsState {
    int n;
    int chi_max;
    int center = 0;
    std::vector<MpsSite> sites;
    double discarded_weight = 0.0;
    double fs_angle = 0.0;  // sum of Fubini-Study angles of the truncations

    MpsState(int num_qubits, int max_bond) : n(num_qubits), chi_max(max_bond), sites(num_qubits) {
        for (int i = 0; i < n; ++i) {
            sites[i].dl = 1;
            sites[i].dr = 1;
            sites[i].data = {cd(1.0, 0.0), cd(0.0, 0.0)};  // |0>, canonical for any centre
        }
    }

    // Computational basis state with bit(i) on site i.
    template <typename BitOf>
    void set_basis_state(BitOf bit) {
        for (int i = 0; i < n; ++i) {
            sites[i].dl = 1;
            sites[i].dr = 1;
            sites[i].data = {cd(bit(i) ? 0.0 : 1.0, 0.0), cd(bit(i) ? 1.0 : 0.0, 0.0)};
        }
        center = 0;
        discarded_weight = 0.0;
        fs_angle = 0.0;
    }

    void apply_1q(int q, const qv::U2& u) {
        const cd u00(u.u00r, u.u00i), u01(u.u01r, u.u01i), u10(u.u10r, u.u10i), u11(u.u11r, u.u11i);
        auto& st = sites[q];
        for (int a = 0; a < st.dl; ++a) {
            for (int b = 0; b < st.dr; ++b) {
                const size_t i0 = static_cast<size_t>((a * 2 + 0) * st.dr + b);
                const size_t i1 = static_cast<size_t>((a * 2 + 1) * st.dr + b);
                const cd v0 = st.data[i0];
                const cd v1 = st.data[i1];
                st.data[i0] = u00 * v0 + u01 * v1;
                st.data[i1] = u10 * v0 + u11 * v1;
            }
        }
    }

    static int rank_of(const std::vector<double>& S) {
        int r = 0;
        const double smax = S.empty() ? 0.0 : S[0];
        for (double s : S) {
            if (s > 1e-14 * smax || r == 0) ++r;
        }
        return std::max(1, r);
    }

    // Move the orthogonality centre one site to the right: A[i] = U, A[i+1] = S V^dag A[i+1].
    void shift_right(int i) {
        auto& L = sites[i];
        auto& R = sites[i + 1];
        const int rows = L.dl * 2, cols = L.dr;
        std::vector<cd> U, Vd;
        std::vector<double> S;
        complex_jacobi_svd(L.data, rows, cols, U, S, Vd);
        const int full = static_cast<int>(S.size());
        const int r = rank_of(S);
        std::vector<cd> nl(static_cast<size_t>(rows) * r);
        for (int x = 0; x < rows; ++x)
            for (int k = 0; k < r; ++k) nl[static_cast<size_t>(x) * r + k] = U[static_cast<size_t>(x) * full + k];
        // SV[k, m] = S[k] * Vd[k, m]; new R[k, s, b] = sum_m SV[k, m] R[m, s, b]
        std::vector<cd> nr(static_cast<size_t>(r) * 2 * R.dr, cd(0.0, 0.0));
        for (int k = 0; k < r; ++k)
            for (int m = 0; m < cols; ++m) {
                const cd sv = S[k] * Vd[static_cast<size_t>(k) * cols + m];
                if (sv == cd(0.0, 0.0)) continue;
                for (int c = 0; c < 2 * R.dr; ++c) nr[static_cast<size_t>(k) * 2 * R.dr + c] += sv * R.data[static_cast<size_t>(m) * 2 * R.dr + c];
            }
        L.dr = r;
        L.data = std::move(nl);
        R.dl = r;
        R.data = std::move(nr);
    }

    // Move the orthogonality centre one site to the left: A[i] = V^dag, A[i-1] = A[i-1] U S.
    void shift_left(int i) {
        auto& R = sites[i];
        auto& L = sites[i - 1];
        const int rows = R.dl, cols = 2 * R.dr;
        std::vector<cd> U, Vd;
        std::vector<double> S;
        complex_jacobi_svd(R.data, rows, cols, U, S, Vd);
        const int full = static_cast<int>(S.size());
        const int r = rank_of(S);
        std::vector<cd> nr(static_cast<size_t>(r) * cols);
        for (int k = 0; k < r; ++k)
            for (int c = 0; c < cols; ++c) nr[static_cast<size_t>(k) * cols + c] = Vd[static_cast<size_t>(k) * cols + c];
        // new L[a, s, k] = sum_m L[a, s, m] U[m, k] S[k]
        std::vector<cd> nl(static_cast<size_t>(L.dl) * 2 * r, cd(0.0, 0.0));
        for (int x = 0; x < L.dl * 2; ++x)
            for (int m = 0; m < rows; ++m) {
                const cd lv = L.data[static_cast<size_t>(x) * rows + m];
                if (lv == cd(0.0, 0.0)) continue;
                for (int k = 0; k < r; ++k) nl[static_cast<size_t>(x) * r + k] += lv * U[static_cast<size_t>(m) * full + k] * S[k];
            }
        R.dl = r;
        R.data = std::move(nr);
        L.dr = r;
        L.data = std::move(nl);
    }

    void move_center(int target) {
        while (center < target) { shift_right(center); ++center; }
        while (center > target) { shift_left(center); --center; }
    }

    // Two-qubit gate U (4x4 in the basis |s_q s_{q+1}>, s_q the more significant bit) on (q, q+1).
    // The centre ends on q+1 (center_right) or on q, whichever suits the direction of a sweep.
    void apply_2q_nn(int q, const cd U[16], bool center_right = true) {
        if (center < q) move_center(q);
        if (center > q + 1) move_center(q + 1);
        const auto& L = sites[q];
        const auto& R = sites[q + 1];
        const int dl = L.dl, dm = L.dr, dr = R.dr;

        std::vector<cd> theta(static_cast<size_t>(dl) * 4 * dr, cd(0.0, 0.0));
        for (int a = 0; a < dl; ++a)
            for (int s0 = 0; s0 < 2; ++s0)
                for (int m = 0; m < dm; ++m) {
                    const cd lv = L.data[static_cast<size_t>((a * 2 + s0) * dm + m)];
                    if (lv == cd(0.0, 0.0)) continue;
                    for (int s1 = 0; s1 < 2; ++s1) {
                        const cd* rrow = R.data.data() + static_cast<size_t>((m * 2 + s1) * dr);
                        cd* trow = theta.data() + static_cast<size_t>(((a * 2 + s0) * 2 + s1) * dr);
                        for (int b = 0; b < dr; ++b) trow[b] += lv * rrow[b];
                    }
                }

        const int rows = dl * 2, cols = 2 * dr;
        std::vector<cd> mat(static_cast<size_t>(rows) * cols, cd(0.0, 0.0));
        for (int a = 0; a < dl; ++a)
            for (int b = 0; b < dr; ++b) {
                cd v[4];
                for (int p = 0; p < 4; ++p) v[p] = theta[static_cast<size_t>((a * 4 + p) * dr + b)];
                for (int po = 0; po < 4; ++po) {
                    cd acc(0.0, 0.0);
                    for (int pi = 0; pi < 4; ++pi) acc += U[po * 4 + pi] * v[pi];
                    mat[static_cast<size_t>(a * 2 + (po >> 1)) * cols + ((po & 1) * dr + b)] = acc;
                }
            }

        std::vector<cd> U_svd, Vdag_svd;
        std::vector<double> S;
        complex_jacobi_svd(mat, rows, cols, U_svd, S, Vdag_svd);
        const int full_r = static_cast<int>(S.size());
        const int keep = std::min(rank_of(S), chi_max);
        double norm2_keep = 0.0;
        for (int k = 0; k < keep; ++k) norm2_keep += S[k] * S[k];
        double norm2_disc = 0.0;
        for (int k = keep; k < full_r; ++k) norm2_disc += S[k] * S[k];
        const double norm2_all = norm2_keep + norm2_disc;
        if (norm2_all > 0.0) {
            const double eps = std::min(1.0, norm2_disc / norm2_all);
            discarded_weight += eps;
            fs_angle += std::asin(std::sqrt(eps));
        }

        const double inv_norm = 1.0 / std::sqrt(std::max(1e-300, norm2_keep));
        sites[q].dr = keep;
        sites[q].data.assign(static_cast<size_t>(dl) * 2 * keep, cd(0.0, 0.0));
        for (int r = 0; r < rows; ++r)
            for (int k = 0; k < keep; ++k)
                sites[q].data[static_cast<size_t>(r) * keep + k] =
                    (center_right ? 1.0 : S[k] * inv_norm) * U_svd[static_cast<size_t>(r) * full_r + k];
        sites[q + 1].dl = keep;
        sites[q + 1].data.assign(static_cast<size_t>(keep) * cols, cd(0.0, 0.0));
        for (int k = 0; k < keep; ++k) {
            const double sk = center_right ? S[k] * inv_norm : 1.0;
            for (int c = 0; c < cols; ++c)
                sites[q + 1].data[static_cast<size_t>(k) * cols + c] = sk * Vdag_svd[static_cast<size_t>(k) * cols + c];
        }
        center = center_right ? q + 1 : q;
    }

    static double entropy_bits(const std::vector<double>& S) {
        double tot = 0.0;
        for (double s : S) tot += s * s;
        double ent = 0.0;
        for (double s : S) {
            const double p = (tot > 0.0) ? s * s / tot : 0.0;
            if (p > 1e-300) ent -= p * std::log2(p);
        }
        return ent;
    }

    // Schmidt entropy (bits) of bond i, between sites i and i+1.
    double bond_entropy(int i) {
        move_center(i);
        std::vector<cd> U, Vd;
        std::vector<double> S;
        complex_jacobi_svd(sites[i].data, sites[i].dl * 2, sites[i].dr, U, S, Vd);
        return entropy_bits(S);
    }

    // Schmidt entropies of every bond, sweeping the centre from site 0 to the right.
    void bond_entropies(double* out) {
        for (int i = 0; i + 1 < n; ++i) out[i] = bond_entropy(i);
    }

    // Lower bound on the fidelity with the state that was never truncated.
    double fidelity_bound() const {
        const double ang = std::min(fs_angle, 0.5 * kPi);
        return std::cos(ang) * std::cos(ang);
    }

    int max_bond() const {
        int m = 1;
        for (const auto& s : sites) m = std::max(m, s.dr);
        return m;
    }

    // <Z_q> for every q with left and right environments (valid for any gauge).
    void local_z_expectations(double* out_z) const {
        std::vector<std::vector<cd>> env_r(n);
        env_r[n - 1] = {cd(1.0, 0.0)};
        for (int q = n - 1; q >= 1; --q) {
            const auto& st = sites[q];
            const auto& er = env_r[q];
            const int dl = st.dl, dr = st.dr;
            std::vector<cd> nxt(static_cast<size_t>(dl) * dl, cd(0.0, 0.0));
            for (int s = 0; s < 2; ++s) {
                std::vector<cd> tmp(static_cast<size_t>(dl) * dr, cd(0.0, 0.0));
                for (int a = 0; a < dl; ++a)
                    for (int b = 0; b < dr; ++b) {
                        const cd av = st.data[static_cast<size_t>((a * 2 + s) * dr + b)];
                        for (int bp = 0; bp < dr; ++bp) tmp[static_cast<size_t>(a) * dr + bp] += av * er[static_cast<size_t>(b) * dr + bp];
                    }
                for (int a = 0; a < dl; ++a)
                    for (int ap = 0; ap < dl; ++ap) {
                        cd acc(0.0, 0.0);
                        for (int bp = 0; bp < dr; ++bp)
                            acc += tmp[static_cast<size_t>(a) * dr + bp] * std::conj(st.data[static_cast<size_t>((ap * 2 + s) * dr + bp)]);
                        nxt[static_cast<size_t>(a) * dl + ap] += acc;
                    }
            }
            env_r[q - 1] = std::move(nxt);
        }
        std::vector<cd> env_l = {cd(1.0, 0.0)};
        for (int q = 0; q < n; ++q) {
            const auto& st = sites[q];
            const auto& er = env_r[q];
            const int dl = st.dl, dr = st.dr;
            double p0 = 0.0, p1 = 0.0;
            std::vector<cd> nxt_l(static_cast<size_t>(dr) * dr, cd(0.0, 0.0));
            for (int s = 0; s < 2; ++s) {
                std::vector<cd> tmp(static_cast<size_t>(dl) * dr, cd(0.0, 0.0));
                for (int ap = 0; ap < dl; ++ap)
                    for (int a = 0; a < dl; ++a) {
                        const cd el = env_l[static_cast<size_t>(a) * dl + ap];
                        for (int b = 0; b < dr; ++b) tmp[static_cast<size_t>(ap) * dr + b] += el * st.data[static_cast<size_t>((a * 2 + s) * dr + b)];
                    }
                std::vector<cd> m_s(static_cast<size_t>(dr) * dr, cd(0.0, 0.0));
                for (int b = 0; b < dr; ++b)
                    for (int bp = 0; bp < dr; ++bp) {
                        cd acc(0.0, 0.0);
                        for (int ap = 0; ap < dl; ++ap)
                            acc += tmp[static_cast<size_t>(ap) * dr + b] * std::conj(st.data[static_cast<size_t>((ap * 2 + s) * dr + bp)]);
                        m_s[static_cast<size_t>(b) * dr + bp] = acc;
                        nxt_l[static_cast<size_t>(b) * dr + bp] += acc;
                    }
                cd tr(0.0, 0.0);
                for (int b = 0; b < dr; ++b)
                    for (int bp = 0; bp < dr; ++bp) tr += m_s[static_cast<size_t>(b) * dr + bp] * er[static_cast<size_t>(b) * dr + bp];
                if (s == 0) p0 = tr.real(); else p1 = tr.real();
            }
            const double norm = std::max(1e-300, p0 + p1);
            out_z[q] = (p0 - p1) / norm;
            env_l = std::move(nxt_l);
        }
    }
};

}  // namespace qv
