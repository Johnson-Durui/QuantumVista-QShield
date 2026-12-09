// ============================================================================
// QuantumVista Cloud v4.0 — C++20 Matrix Product State (MPS) Tensor-Network Engine
// ============================================================================
// 真正基于奇异值分解 (One-Sided Complex Jacobi SVD) 截断的一维矩阵乘积态模拟器：
//   - 将 n 比特波函数分解为 n 个三阶张量 A^[k]_{alpha, s, beta} (键维 chi <= chi_max)
//   - 空间复杂度 O(n * chi^2) 彻底突破 2^n 指数内存墙，可模拟 40~100 比特非 Clifford 浅层线路！
//   - 实时计算每条键割的冯诺依曼纠缠熵 S(l) = -sum_i s_i^2 ln(s_i^2) 与保真度下界！
// ============================================================================

#include <algorithm>
#include <cmath>
#include <complex>
#include <cstdint>
#include <numeric>
#include <vector>

#if defined(_WIN32)
  #define QV_API extern "C" __declspec(dllexport)
#else
  #define QV_API extern "C" __attribute__((visibility("default")))
#endif

namespace {

using cd = std::complex<double>;
constexpr double kInvSqrt2 = 0.70710678118654752440084436210485;

// Complex One-Sided Jacobi SVD for m x n matrix A (row-major), computing A = U * diag(S) * V^dag
// Works cleanly for arbitrary m, n (typically m, n <= 2*chi_max <= 64).
void complex_jacobi_svd(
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
    std::vector<MpsSite> sites;
    std::vector<double> bond_entropy;  // [n - 1]
    double fidelity_bound = 1.0;

    MpsState(int num_qubits, int max_bond)
        : n(num_qubits), chi_max(max_bond), sites(num_qubits), bond_entropy(std::max(0, num_qubits - 1), 0.0) {
        for (int i = 0; i < n; ++i) {
            sites[i].dl = 1;
            sites[i].dr = 1;
            sites[i].data = {cd(1.0, 0.0), cd(0.0, 0.0)};  // |0>
        }
    }

    void apply_1q(int q, cd u00, cd u01, cd u10, cd u11) {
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

    // Apply nearest-neighbor 2Q gate U (4x4 in |s0, s1> basis) on (q, q+1) with SVD truncation
    void apply_2q_nn(int q, const cd U[16]) {
        const auto& L = sites[q];
        const auto& R = sites[q + 1];
        const int dl = L.dl;
        const int dm = L.dr;
        const int dr = R.dr;

        // 1. Contract theta[a, s0, s1, b] = sum_m L[a, s0, m] * R[m, s1, b]
        std::vector<cd> theta(static_cast<size_t>(dl) * 4 * dr, cd(0.0, 0.0));
        for (int a = 0; a < dl; ++a) {
            for (int s0 = 0; s0 < 2; ++s0) {
                for (int m = 0; m < dm; ++m) {
                    const cd lv = L.data[static_cast<size_t>((a * 2 + s0) * dm + m)];
                    if (std::norm(lv) == 0.0) continue;
                    for (int s1 = 0; s1 < 2; ++s1) {
                        const cd* rrow = R.data.data() + static_cast<size_t>((m * 2 + s1) * dr);
                        cd* trow = theta.data() + static_cast<size_t>(((a * 2 + s0) * 2 + s1) * dr);
                        for (int b = 0; b < dr; ++b) trow[b] += lv * rrow[b];
                    }
                }
            }
        }

        // 2. Apply 4x4 gate U on physical indices (s0, s1) and reshape to matrix (dl*2) x (2*dr)
        const int rows = dl * 2;
        const int cols = 2 * dr;
        std::vector<cd> mat(static_cast<size_t>(rows) * cols, cd(0.0, 0.0));
        for (int a = 0; a < dl; ++a) {
            for (int b = 0; b < dr; ++b) {
                cd v[4];
                for (int p = 0; p < 4; ++p) {
                    v[p] = theta[static_cast<size_t>((a * 4 + p) * dr + b)];
                }
                for (int p_out = 0; p_out < 4; ++p_out) {
                    cd acc(0.0, 0.0);
                    for (int p_in = 0; p_in < 4; ++p_in) {
                        acc += U[p_out * 4 + p_in] * v[p_in];
                    }
                    const int s0 = p_out >> 1;
                    const int s1 = p_out & 1;
                    mat[static_cast<size_t>(a * 2 + s0) * cols + (s1 * dr + b)] = acc;
                }
            }
        }

        // 3. Complex SVD + truncation to chi_max
        std::vector<cd> U_svd, Vdag_svd;
        std::vector<double> S;
        complex_jacobi_svd(mat, rows, cols, U_svd, S, Vdag_svd);
        const int full_r = static_cast<int>(S.size());

        int keep = 0;
        double norm2_all = 0.0, norm2_keep = 0.0;
        for (int k = 0; k < full_r; ++k) norm2_all += S[k] * S[k];
        for (int k = 0; k < std::min(full_r, chi_max); ++k) {
            if (S[k] > 1e-12 || k == 0) {
                ++keep;
                norm2_keep += S[k] * S[k];
            }
        }
        keep = std::max(1, keep);
        if (norm2_all > 1e-18) {
            fidelity_bound *= (norm2_keep / norm2_all);
        }

        // Compute von Neumann entanglement entropy across bond q
        double ent = 0.0;
        const double inv_n2 = 1.0 / std::max(1e-18, norm2_keep);
        for (int k = 0; k < keep; ++k) {
            const double p = (S[k] * S[k]) * inv_n2;
            if (p > 1e-15) ent -= p * std::log2(p);
        }
        bond_entropy[q] = ent;

        // Absorb singular values into right tensor R' = diag(S_norm) * Vdag, left tensor L' = U
        const double inv_norm = 1.0 / std::sqrt(std::max(1e-18, norm2_keep));
        sites[q].dl = dl;
        sites[q].dr = keep;
        sites[q].data.resize(static_cast<size_t>(dl) * 2 * keep);
        for (int r = 0; r < rows; ++r) {
            for (int k = 0; k < keep; ++k) {
                sites[q].data[static_cast<size_t>(r) * keep + k] = U_svd[static_cast<size_t>(r) * full_r + k];
            }
        }

        sites[q + 1].dl = keep;
        sites[q + 1].dr = dr;
        sites[q + 1].data.resize(static_cast<size_t>(keep) * 2 * dr);
        for (int k = 0; k < keep; ++k) {
            const double sk = S[k] * inv_norm;
            for (int c = 0; c < cols; ++c) {
                sites[q + 1].data[static_cast<size_t>(k) * cols + c] = sk * Vdag_svd[static_cast<size_t>(k) * cols + c];
            }
        }
    }

    // Exact local <Z_q> expectation values via left/right environment contraction
    void local_z_expectations(double* out_z) const {
        // Compute right environments E_R[q] (dr x dr) from right to left
        std::vector<std::vector<cd>> env_r(n);
        env_r[n - 1] = {cd(1.0, 0.0)};  // 1x1 identity at right boundary
        for (int q = n - 1; q >= 1; --q) {
            const auto& st = sites[q];
            const auto& er = env_r[q];
            const int dl = st.dl, dr = st.dr;
            std::vector<cd> nxt(static_cast<size_t>(dl) * dl, cd(0.0, 0.0));
            for (int s = 0; s < 2; ++s) {
                // tmp[a, b'] = sum_b A[a,s,b] * er[b, b']
                std::vector<cd> tmp(static_cast<size_t>(dl) * dr, cd(0.0, 0.0));
                for (int a = 0; a < dl; ++a)
                    for (int b = 0; b < dr; ++b) {
                        const cd av = st.data[static_cast<size_t>((a * 2 + s) * dr + b)];
                        for (int bp = 0; bp < dr; ++bp)
                            tmp[static_cast<size_t>(a) * dr + bp] += av * er[static_cast<size_t>(b) * dr + bp];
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

        // Sweep left to right maintaining left environment E_L (dl x dl)
        std::vector<cd> env_l = {cd(1.0, 0.0)};
        for (int q = 0; q < n; ++q) {
            const auto& st = sites[q];
            const auto& er = env_r[q];
            const int dl = st.dl, dr = st.dr;

            double p0 = 0.0, p1 = 0.0;
            std::vector<cd> nxt_l(static_cast<size_t>(dr) * dr, cd(0.0, 0.0));
            for (int s = 0; s < 2; ++s) {
                // M[b, b'] = sum_{a, a'} env_l[a, a'] * A[a,s,b] * conj(A[a',s,b'])
                std::vector<cd> tmp(static_cast<size_t>(dl) * dr, cd(0.0, 0.0));
                for (int ap = 0; ap < dl; ++ap)
                    for (int a = 0; a < dl; ++a) {
                        const cd el = env_l[static_cast<size_t>(a) * dl + ap];
                        for (int b = 0; b < dr; ++b)
                            tmp[static_cast<size_t>(ap) * dr + b] += el * st.data[static_cast<size_t>((a * 2 + s) * dr + b)];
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
                    for (int bp = 0; bp < dr; ++bp)
                        tr += m_s[static_cast<size_t>(b) * dr + bp] * er[static_cast<size_t>(b) * dr + bp];
                if (s == 0) p0 = tr.real(); else p1 = tr.real();
            }
            const double norm = std::max(1e-15, p0 + p1);
            out_z[q] = (p0 - p1) / norm;
            env_l = std::move(nxt_l);
        }
    }
};

}  // namespace

// Run a 1D nearest-neighbor MPS circuit (supporting 1Q H/X/Y/Z/RX/RY/RZ & 2Q CX/CZ/RZZ on adjacent qubits)
// op_codes: 1=X, 2=Y, 3=Z, 4=H, 10=RX, 11=RY, 12=RZ, 20=CX(q0->q1), 21=CZ(q0,q1), 24=RZZ(q0,q1,theta)
QV_API int32_t qv_mps_run_circuit(
    int32_t num_qubits,
    int32_t chi_max,
    const int32_t* op_codes,
    const int32_t* q0,
    const int32_t* q1,
    const double* theta,
    int32_t num_ops,
    double* out_z_exp,         // [num_qubits]
    double* out_bond_entropy,  // [num_qubits - 1]
    int32_t* out_bond_dims,    // [num_qubits - 1]
    double* out_fidelity_bound // [1]
) {
    if (!op_codes || !q0 || !q1 || !theta || !out_z_exp || !out_bond_entropy || !out_bond_dims || !out_fidelity_bound ||
        num_qubits < 2 || num_qubits > 256 || chi_max < 1 || chi_max > 64) {
        return -1;
    }

    MpsState mps(num_qubits, chi_max);
    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t op = op_codes[k];
        const int32_t a = q0[k];
        const int32_t b = q1[k];
        const double ang = theta[k];

        if (op == 1) mps.apply_1q(a, 0, 1, 1, 0);
        else if (op == 2) mps.apply_1q(a, 0, cd(0, -1), cd(0, 1), 0);
        else if (op == 3) mps.apply_1q(a, 1, 0, 0, -1);
        else if (op == 4) mps.apply_1q(a, kInvSqrt2, kInvSqrt2, kInvSqrt2, -kInvSqrt2);
        else if (op == 10) {
            const double c = std::cos(0.5 * ang), s = std::sin(0.5 * ang);
            mps.apply_1q(a, c, cd(0, -s), cd(0, -s), c);
        } else if (op == 11) {
            const double c = std::cos(0.5 * ang), s = std::sin(0.5 * ang);
            mps.apply_1q(a, c, -s, s, c);
        } else if (op == 12) {
            const double c = std::cos(0.5 * ang), s = std::sin(0.5 * ang);
            mps.apply_1q(a, cd(c, -s), 0, 0, cd(c, s));
        } else if (op == 20 || op == 21 || op == 24) {
            if (std::abs(a - b) != 1) return -2;  // nearest neighbor required
            const int left = std::min(a, b);
            cd U[16] = {};
            if (op == 20) {
                // CX: if a < b, control=left (|10> <-> |11>); if a > b, control=right (|01> <-> |11>)
                for (int i = 0; i < 4; ++i) U[i * 4 + i] = 1.0;
                if (a < b) {
                    U[2 * 4 + 2] = 0; U[3 * 4 + 3] = 0;
                    U[2 * 4 + 3] = 1; U[3 * 4 + 2] = 1;
                } else {
                    U[1 * 4 + 1] = 0; U[3 * 4 + 3] = 0;
                    U[1 * 4 + 3] = 1; U[3 * 4 + 1] = 1;
                }
            } else if (op == 21) {
                U[0] = 1; U[5] = 1; U[10] = 1; U[15] = -1;
            } else {
                const cd em(std::cos(0.5 * ang), -std::sin(0.5 * ang));
                const cd ep(std::cos(0.5 * ang), std::sin(0.5 * ang));
                U[0] = em; U[5] = ep; U[10] = ep; U[15] = em;
            }
            mps.apply_2q_nn(left, U);
        }
    }

    mps.local_z_expectations(out_z_exp);
    for (int i = 0; i < num_qubits - 1; ++i) {
        out_bond_entropy[i] = mps.bond_entropy[i];
        out_bond_dims[i] = mps.sites[i].dr;
    }
    *out_fidelity_bound = mps.fidelity_bound;
    return 0;
}
