// ============================================================================
// QuantumVista Cloud v4.6 — C++20 Matrix Product Operator (MPO / MPDO) Noisy Simulator
// ============================================================================
// Breaks the 2^n x 2^n exact density-matrix memory wall (10-12 qubits) by representing
// the mixed state rho in Liouville-space vectorized Matrix Product Operator form:
//   - Physical index s in {0=(0,0), 1=(0,1), 2=(1,0), 3=(1,1)} per site
//   - Exact 1Q unitary superoperators (U \otimes U*) and Kraus noise channels
//     (Depolarizing + T1 Amplitude Damping + T_phi Pure Dephasing; Virtual-Z noiseless)
//   - Exact 2Q nearest-neighbor superoperators (CX / CZ / RZZ) with pre-SVD noise
//     absorption and Complex One-Sided Jacobi SVD truncation to chi_max
//   - Exact O(n * chi^2) Trace Tr(rho), local <Z_q>, correlators <Z_q Z_{q+1}>,
//     and exact O(n * chi^3) Purity Tr(rho^2) = <vec(rho) | vec(rho)>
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

// Complex One-Sided Jacobi SVD: A (m x n) = U (m x r) * diag(S) * Vdag (r x n)
void mpo_complex_jacobi_svd(
    const std::vector<cd>& A_in,
    int m,
    int n,
    std::vector<cd>& U_out,
    std::vector<double>& S_out,
    std::vector<cd>& Vdag_out
) {
    if (m < n) {
        std::vector<cd> Adag(static_cast<size_t>(n) * static_cast<size_t>(m));
        for (int r = 0; r < m; ++r) {
            for (int c = 0; c < n; ++c) {
                Adag[static_cast<size_t>(c) * static_cast<size_t>(m) + static_cast<size_t>(r)] =
                    std::conj(A_in[static_cast<size_t>(r) * static_cast<size_t>(n) + static_cast<size_t>(c)]);
            }
        }
        std::vector<cd> Ut, Vdagt;
        mpo_complex_jacobi_svd(Adag, n, m, Ut, S_out, Vdagt);
        const int rank = static_cast<int>(S_out.size());
        U_out.assign(static_cast<size_t>(m) * static_cast<size_t>(rank), cd(0.0, 0.0));
        Vdag_out.assign(static_cast<size_t>(rank) * static_cast<size_t>(n), cd(0.0, 0.0));
        for (int i = 0; i < m; ++i) {
            for (int k = 0; k < rank; ++k) {
                U_out[static_cast<size_t>(i) * static_cast<size_t>(rank) + static_cast<size_t>(k)] =
                    std::conj(Vdagt[static_cast<size_t>(k) * static_cast<size_t>(m) + static_cast<size_t>(i)]);
            }
        }
        for (int k = 0; k < rank; ++k) {
            for (int j = 0; j < n; ++j) {
                Vdag_out[static_cast<size_t>(k) * static_cast<size_t>(n) + static_cast<size_t>(j)] =
                    std::conj(Ut[static_cast<size_t>(j) * static_cast<size_t>(rank) + static_cast<size_t>(k)]);
            }
        }
        return;
    }

    std::vector<cd> W = A_in;
    std::vector<cd> V(static_cast<size_t>(n) * static_cast<size_t>(n), cd(0.0, 0.0));
    for (int i = 0; i < n; ++i) {
        V[static_cast<size_t>(i) * static_cast<size_t>(n) + static_cast<size_t>(i)] = cd(1.0, 0.0);
    }

    constexpr int kMaxSweeps = 45;
    for (int sweep = 0; sweep < kMaxSweeps; ++sweep) {
        double max_off = 0.0;
        for (int p = 0; p < n - 1; ++p) {
            for (int q = p + 1; q < n; ++q) {
                double app = 0.0;
                double aqq = 0.0;
                cd apq(0.0, 0.0);
                for (int r = 0; r < m; ++r) {
                    const size_t row_off = static_cast<size_t>(r) * static_cast<size_t>(n);
                    const cd wp = W[row_off + static_cast<size_t>(p)];
                    const cd wq = W[row_off + static_cast<size_t>(q)];
                    app += std::norm(wp);
                    aqq += std::norm(wq);
                    apq += std::conj(wp) * wq;
                }
                const double abs_apq = std::abs(apq);
                if (abs_apq <= 1e-14 * std::sqrt(app * aqq + 1e-34)) continue;
                if (abs_apq > max_off) max_off = abs_apq;

                const cd e_iphi = apq / abs_apq;
                const cd e_mphi = std::conj(e_iphi);
                const double tau = (aqq - app) / (2.0 * abs_apq);
                const double t = (tau >= 0.0 ? 1.0 : -1.0) / (std::abs(tau) + std::hypot(1.0, tau));
                const double c = 1.0 / std::hypot(1.0, t);
                const double s = t * c;

                for (int r = 0; r < m; ++r) {
                    const size_t row_off = static_cast<size_t>(r) * static_cast<size_t>(n);
                    const cd wp = W[row_off + static_cast<size_t>(p)];
                    const cd wq = W[row_off + static_cast<size_t>(q)];
                    W[row_off + static_cast<size_t>(p)] = c * wp - s * e_mphi * wq;
                    W[row_off + static_cast<size_t>(q)] = s * e_iphi * wp + c * wq;
                }
                for (int r = 0; r < n; ++r) {
                    const size_t row_off = static_cast<size_t>(r) * static_cast<size_t>(n);
                    const cd vp = V[row_off + static_cast<size_t>(p)];
                    const cd vq = V[row_off + static_cast<size_t>(q)];
                    V[row_off + static_cast<size_t>(p)] = c * vp - s * e_mphi * vq;
                    V[row_off + static_cast<size_t>(q)] = s * e_iphi * vp + c * vq;
                }
            }
        }
        if (max_off < 1e-14) break;
    }

    std::vector<double> sig(static_cast<size_t>(n), 0.0);
    for (int j = 0; j < n; ++j) {
        double nrm2 = 0.0;
        for (int r = 0; r < m; ++r) {
            nrm2 += std::norm(W[static_cast<size_t>(r) * static_cast<size_t>(n) + static_cast<size_t>(j)]);
        }
        sig[static_cast<size_t>(j)] = std::sqrt(nrm2);
    }

    std::vector<int> perm(static_cast<size_t>(n));
    std::iota(perm.begin(), perm.end(), 0);
    std::sort(perm.begin(), perm.end(), [&](int a, int b) {
        return sig[static_cast<size_t>(a)] > sig[static_cast<size_t>(b)];
    });

    S_out.resize(static_cast<size_t>(n));
    U_out.assign(static_cast<size_t>(m) * static_cast<size_t>(n), cd(0.0, 0.0));
    Vdag_out.assign(static_cast<size_t>(n) * static_cast<size_t>(n), cd(0.0, 0.0));

    for (int k = 0; k < n; ++k) {
        const int src = perm[static_cast<size_t>(k)];
        const double s = sig[static_cast<size_t>(src)];
        S_out[static_cast<size_t>(k)] = s;
        const double inv_s = (s > 1e-16) ? (1.0 / s) : 0.0;
        for (int r = 0; r < m; ++r) {
            U_out[static_cast<size_t>(r) * static_cast<size_t>(n) + static_cast<size_t>(k)] =
                W[static_cast<size_t>(r) * static_cast<size_t>(n) + static_cast<size_t>(src)] * inv_s;
        }
        for (int c = 0; c < n; ++c) {
            Vdag_out[static_cast<size_t>(k) * static_cast<size_t>(n) + static_cast<size_t>(c)] =
                std::conj(V[static_cast<size_t>(c) * static_cast<size_t>(n) + static_cast<size_t>(src)]);
        }
    }
}

struct MpoSite {
    int dl = 1;
    int dr = 1;
    // Layout: data[((a * 4) + s) * dr + b], s in {0=(0,0), 1=(0,1), 2=(1,0), 3=(1,1)}
    std::vector<cd> data;
};

struct NoisyMpoState {
    int n = 0;
    int chi_max = 16;
    std::vector<MpoSite> sites;
    std::vector<double> op_entropy;
    double cumulative_trunc_error = 0.0;

    NoisyMpoState(int num_qubits, int max_bond)
        : n(num_qubits),
          chi_max(max_bond),
          sites(static_cast<size_t>(num_qubits)),
          op_entropy(static_cast<size_t>(std::max(0, num_qubits - 1)), 0.0) {
        for (int i = 0; i < n; ++i) {
            sites[static_cast<size_t>(i)].dl = 1;
            sites[static_cast<size_t>(i)].dr = 1;
            sites[static_cast<size_t>(i)].data = {cd(1.0, 0.0), cd(0.0, 0.0), cd(0.0, 0.0), cd(0.0, 0.0)};
        }
    }

    // Apply arbitrary 4x4 Liouville superoperator S to site q
    void apply_1q_super(int q, const cd S[16]) {
        auto& st = sites[static_cast<size_t>(q)];
        const int dl = st.dl;
        const int dr = st.dr;
        for (int a = 0; a < dl; ++a) {
            for (int b = 0; b < dr; ++b) {
                cd v[4];
                for (int s = 0; s < 4; ++s) {
                    v[s] = st.data[static_cast<size_t>((a * 4 + s) * dr + b)];
                }
                for (int so = 0; so < 4; ++so) {
                    cd acc(0.0, 0.0);
                    for (int si = 0; si < 4; ++si) {
                        acc += S[so * 4 + si] * v[si];
                    }
                    st.data[static_cast<size_t>((a * 4 + so) * dr + b)] = acc;
                }
            }
        }
    }

    // Apply 1Q unitary U = [u00, u01, u10, u11] via U \otimes U*
    void apply_1q_unitary(int q, const cd u[4]) {
        cd S[16];
        for (int ro = 0; ro < 2; ++ro) {
            for (int co = 0; co < 2; ++co) {
                const int so = ro * 2 + co;
                for (int ri = 0; ri < 2; ++ri) {
                    for (int ci = 0; ci < 2; ++ci) {
                        const int si = ri * 2 + ci;
                        S[so * 4 + si] = u[ro * 2 + ri] * std::conj(u[co * 2 + ci]);
                    }
                }
            }
        }
        apply_1q_super(q, S);
    }

    // Exact 1Q depolarizing channel matching density_matrix_engine.cpp
    void apply_depol_1q(int q, double p) {
        if (p <= 0.0) return;
        const double keep = 1.0 - (2.0 / 3.0) * p;
        const double mix = (2.0 / 3.0) * p;
        const double off = 1.0 - (4.0 / 3.0) * p;
        auto& st = sites[static_cast<size_t>(q)];
        const int dl = st.dl;
        const int dr = st.dr;
        for (int a = 0; a < dl; ++a) {
            for (int b = 0; b < dr; ++b) {
                const size_t i0 = static_cast<size_t>((a * 4 + 0) * dr + b);
                const size_t i1 = static_cast<size_t>((a * 4 + 1) * dr + b);
                const size_t i2 = static_cast<size_t>((a * 4 + 2) * dr + b);
                const size_t i3 = static_cast<size_t>((a * 4 + 3) * dr + b);
                const cd r00 = st.data[i0];
                const cd r11 = st.data[i3];
                st.data[i0] = keep * r00 + mix * r11;
                st.data[i3] = mix * r00 + keep * r11;
                st.data[i1] *= off;
                st.data[i2] *= off;
            }
        }
    }

    // Exact 1Q T1 + T_phi relaxation channel matching density_matrix_engine.cpp
    void apply_t1_tphi_1q(int q, double gamma_t1, double damp_off) {
        if (gamma_t1 <= 0.0 && damp_off >= 1.0 - 1e-15) return;
        const double keep11 = 1.0 - gamma_t1;
        const double off_scale = std::sqrt(std::max(0.0, keep11)) * damp_off;
        auto& st = sites[static_cast<size_t>(q)];
        const int dl = st.dl;
        const int dr = st.dr;
        for (int a = 0; a < dl; ++a) {
            for (int b = 0; b < dr; ++b) {
                const size_t i0 = static_cast<size_t>((a * 4 + 0) * dr + b);
                const size_t i1 = static_cast<size_t>((a * 4 + 1) * dr + b);
                const size_t i2 = static_cast<size_t>((a * 4 + 2) * dr + b);
                const size_t i3 = static_cast<size_t>((a * 4 + 3) * dr + b);
                st.data[i0] += gamma_t1 * st.data[i3];
                st.data[i3] *= keep11;
                st.data[i1] *= off_scale;
                st.data[i2] *= off_scale;
            }
        }
    }

    // Apply nearest-neighbor 2Q gate G (4x4 unitary in |r0, r1> basis) on (q, q+1)
    // plus optional local 2Q noise BEFORE SVD truncation (maximizes SVD accuracy!).
    void apply_2q_nn_noisy(
        int q,
        const cd G[16],
        double p_depol_each,
        double gamma_t1,
        double damp_off
    ) {
        const auto& L = sites[static_cast<size_t>(q)];
        const auto& R = sites[static_cast<size_t>(q + 1)];
        const int dl = L.dl;
        const int dm = L.dr;
        const int dr = R.dr;

        // 1. Contract theta[((a * 4 + s0) * 4 + s1) * dr + b] = sum_m L[a,s0,m] * R[m,s1,b]
        std::vector<cd> theta(static_cast<size_t>(dl) * 16 * static_cast<size_t>(dr), cd(0.0, 0.0));
        for (int a = 0; a < dl; ++a) {
            for (int s0 = 0; s0 < 4; ++s0) {
                for (int m = 0; m < dm; ++m) {
                    const cd lv = L.data[static_cast<size_t>((a * 4 + s0) * dm + m)];
                    if (std::norm(lv) == 0.0) continue;
                    for (int s1 = 0; s1 < 4; ++s1) {
                        const cd* rrow = R.data.data() + static_cast<size_t>((m * 4 + s1) * dr);
                        cd* trow = theta.data() + static_cast<size_t>(((a * 4 + s0) * 4 + s1) * dr);
                        for (int b = 0; b < dr; ++b) {
                            trow[b] += lv * rrow[b];
                        }
                    }
                }
            }
        }

        // Build local noise 4x4 superoperator N_loc = T1Tphi * Depol
        const double keep_d = 1.0 - (2.0 / 3.0) * p_depol_each;
        const double mix_d = (2.0 / 3.0) * p_depol_each;
        const double off_d = 1.0 - (4.0 / 3.0) * p_depol_each;
        const double keep11 = 1.0 - gamma_t1;
        const double off_t = std::sqrt(std::max(0.0, keep11)) * damp_off;
        const bool has_noise = (p_depol_each > 0.0) || (gamma_t1 > 0.0) || (damp_off < 1.0 - 1e-15);

        auto apply_local_noise_vec = [&](cd vec[4]) {
            if (p_depol_each > 0.0) {
                const cd a0 = vec[0], a3 = vec[3];
                vec[0] = keep_d * a0 + mix_d * a3;
                vec[3] = mix_d * a0 + keep_d * a3;
                vec[1] *= off_d;
                vec[2] *= off_d;
            }
            if (gamma_t1 > 0.0 || damp_off < 1.0 - 1e-15) {
                vec[0] += gamma_t1 * vec[3];
                vec[3] *= keep11;
                vec[1] *= off_t;
                vec[2] *= off_t;
            }
        };

        // 2. Apply G * M * G^dag + local noise on both qubits, reshape to (dl*4) x (4*dr)
        const int rows = dl * 4;
        const int cols = 4 * dr;
        std::vector<cd> mat(static_cast<size_t>(rows) * static_cast<size_t>(cols), cd(0.0, 0.0));

        for (int a = 0; a < dl; ++a) {
            for (int b = 0; b < dr; ++b) {
                // Unpack local 2-qubit density matrix M[R, C] where R=2*r0+r1, C=2*c0+c1
                cd M[16];
                for (int r0 = 0; r0 < 2; ++r0) {
                    for (int c0 = 0; c0 < 2; ++c0) {
                        const int s0 = r0 * 2 + c0;
                        for (int r1 = 0; r1 < 2; ++r1) {
                            for (int c1 = 0; c1 < 2; ++c1) {
                                const int s1 = r1 * 2 + c1;
                                const int R_idx = r0 * 2 + r1;
                                const int C_idx = c0 * 2 + c1;
                                M[R_idx * 4 + C_idx] = theta[static_cast<size_t>(((a * 4 + s0) * 4 + s1) * dr + b)];
                            }
                        }
                    }
                }
                // tmp = G * M
                cd tmp[16];
                for (int r = 0; r < 4; ++r) {
                    for (int c = 0; c < 4; ++c) {
                        cd acc(0.0, 0.0);
                        for (int k = 0; k < 4; ++k) acc += G[r * 4 + k] * M[k * 4 + c];
                        tmp[r * 4 + c] = acc;
                    }
                }
                // M_out = tmp * G^dag
                cd M_out[16];
                for (int r = 0; r < 4; ++r) {
                    for (int c = 0; c < 4; ++c) {
                        cd acc(0.0, 0.0);
                        for (int k = 0; k < 4; ++k) acc += tmp[r * 4 + k] * std::conj(G[c * 4 + k]);
                        M_out[r * 4 + c] = acc;
                    }
                }
                // Pack back into local 4x4 table P[s0, s1]
                cd P[16];
                for (int r0 = 0; r0 < 2; ++r0) {
                    for (int c0 = 0; c0 < 2; ++c0) {
                        const int s0 = r0 * 2 + c0;
                        for (int r1 = 0; r1 < 2; ++r1) {
                            for (int c1 = 0; c1 < 2; ++c1) {
                                const int s1 = r1 * 2 + c1;
                                P[s0 * 4 + s1] = M_out[(r0 * 2 + r1) * 4 + (c0 * 2 + c1)];
                            }
                        }
                    }
                }
                // Apply local noise channel on qubit left (s0) and qubit right (s1)
                if (has_noise) {
                    for (int s1 = 0; s1 < 4; ++s1) {
                        cd col[4] = {P[0 * 4 + s1], P[1 * 4 + s1], P[2 * 4 + s1], P[3 * 4 + s1]};
                        apply_local_noise_vec(col);
                        for (int s0 = 0; s0 < 4; ++s0) P[s0 * 4 + s1] = col[s0];
                    }
                    for (int s0 = 0; s0 < 4; ++s0) {
                        cd row[4] = {P[s0 * 4 + 0], P[s0 * 4 + 1], P[s0 * 4 + 2], P[s0 * 4 + 3]};
                        apply_local_noise_vec(row);
                        for (int s1 = 0; s1 < 4; ++s1) P[s0 * 4 + s1] = row[s1];
                    }
                }
                for (int s0 = 0; s0 < 4; ++s0) {
                    for (int s1 = 0; s1 < 4; ++s1) {
                        mat[static_cast<size_t>(a * 4 + s0) * static_cast<size_t>(cols) + static_cast<size_t>(s1 * dr + b)] =
                            P[s0 * 4 + s1];
                    }
                }
            }
        }

        // 3. Complex SVD + truncation WITHOUT Frobenius renormalization (preserves Tr(rho) = 1!)
        std::vector<cd> U_svd, Vdag_svd;
        std::vector<double> S;
        mpo_complex_jacobi_svd(mat, rows, cols, U_svd, S, Vdag_svd);
        const int full_r = static_cast<int>(S.size());

        int keep = 0;
        double norm2_all = 0.0;
        double norm2_keep = 0.0;
        for (int k = 0; k < full_r; ++k) norm2_all += S[static_cast<size_t>(k)] * S[static_cast<size_t>(k)];
        for (int k = 0; k < std::min(full_r, chi_max); ++k) {
            if (S[static_cast<size_t>(k)] > 1e-13 || k == 0) {
                ++keep;
                norm2_keep += S[static_cast<size_t>(k)] * S[static_cast<size_t>(k)];
            }
        }
        keep = std::max(1, keep);
        if (norm2_all > 1e-30) {
            const double rel_trunc = std::max(0.0, (norm2_all - norm2_keep) / norm2_all);
            cumulative_trunc_error += rel_trunc;
        }

        // Operator entanglement entropy across bond q
        double ent = 0.0;
        const double inv_n2 = 1.0 / std::max(1e-30, norm2_keep);
        for (int k = 0; k < keep; ++k) {
            const double p = (S[static_cast<size_t>(k)] * S[static_cast<size_t>(k)]) * inv_n2;
            if (p > 1e-15) ent -= p * std::log2(p);
        }
        op_entropy[static_cast<size_t>(q)] = ent;

        // Left site = U (isometric), Right site = diag(S) * Vdag (exact singular values preserved!)
        sites[static_cast<size_t>(q)].dl = dl;
        sites[static_cast<size_t>(q)].dr = keep;
        sites[static_cast<size_t>(q)].data.resize(static_cast<size_t>(dl) * 4 * static_cast<size_t>(keep));
        for (int r = 0; r < rows; ++r) {
            for (int k = 0; k < keep; ++k) {
                sites[static_cast<size_t>(q)].data[static_cast<size_t>(r) * static_cast<size_t>(keep) + static_cast<size_t>(k)] =
                    U_svd[static_cast<size_t>(r) * static_cast<size_t>(full_r) + static_cast<size_t>(k)];
            }
        }

        sites[static_cast<size_t>(q + 1)].dl = keep;
        sites[static_cast<size_t>(q + 1)].dr = dr;
        sites[static_cast<size_t>(q + 1)].data.resize(static_cast<size_t>(keep) * 4 * static_cast<size_t>(dr));
        for (int k = 0; k < keep; ++k) {
            const double sk = S[static_cast<size_t>(k)];
            for (int c = 0; c < cols; ++c) {
                sites[static_cast<size_t>(q + 1)].data[static_cast<size_t>(k) * static_cast<size_t>(cols) + static_cast<size_t>(c)] =
                    sk * Vdag_svd[static_cast<size_t>(k) * static_cast<size_t>(cols) + static_cast<size_t>(c)];
            }
        }
    }

    // Exact O(n * chi^2) Trace Tr(rho), <Z_q>, and <Z_q Z_{q+1}>
    double compute_trace_and_z(double* out_z, double* out_zz) const {
        // Left prefix vectors L_tr[q] of length sites[q].dl
        std::vector<std::vector<cd>> L_tr(static_cast<size_t>(n) + 1);
        L_tr[0] = {cd(1.0, 0.0)};
        for (int q = 0; q < n; ++q) {
            const auto& st = sites[static_cast<size_t>(q)];
            const auto& prev = L_tr[static_cast<size_t>(q)];
            std::vector<cd> nxt(static_cast<size_t>(st.dr), cd(0.0, 0.0));
            for (int a = 0; a < st.dl; ++a) {
                const cd lv = prev[static_cast<size_t>(a)];
                for (int b = 0; b < st.dr; ++b) {
                    const cd tr_ab =
                        st.data[static_cast<size_t>((a * 4 + 0) * st.dr + b)] +
                        st.data[static_cast<size_t>((a * 4 + 3) * st.dr + b)];
                    nxt[static_cast<size_t>(b)] += lv * tr_ab;
                }
            }
            L_tr[static_cast<size_t>(q + 1)] = std::move(nxt);
        }

        // Right suffix vectors R_tr[q] of length sites[q].dl (R_tr[n] = {1})
        std::vector<std::vector<cd>> R_tr(static_cast<size_t>(n) + 1);
        R_tr[static_cast<size_t>(n)] = {cd(1.0, 0.0)};
        for (int q = n - 1; q >= 0; --q) {
            const auto& st = sites[static_cast<size_t>(q)];
            const auto& nxt = R_tr[static_cast<size_t>(q + 1)];
            std::vector<cd> cur(static_cast<size_t>(st.dl), cd(0.0, 0.0));
            for (int a = 0; a < st.dl; ++a) {
                cd acc(0.0, 0.0);
                for (int b = 0; b < st.dr; ++b) {
                    const cd tr_ab =
                        st.data[static_cast<size_t>((a * 4 + 0) * st.dr + b)] +
                        st.data[static_cast<size_t>((a * 4 + 3) * st.dr + b)];
                    acc += tr_ab * nxt[static_cast<size_t>(b)];
                }
                cur[static_cast<size_t>(a)] = acc;
            }
            R_tr[static_cast<size_t>(q)] = std::move(cur);
        }

        const double trace_val = L_tr[static_cast<size_t>(n)][0].real();
        const double inv_tr = (std::abs(trace_val) > 1e-15) ? (1.0 / trace_val) : 1.0;

        if (out_z) {
            for (int q = 0; q < n; ++q) {
                const auto& st = sites[static_cast<size_t>(q)];
                const auto& lv = L_tr[static_cast<size_t>(q)];
                const auto& rv = R_tr[static_cast<size_t>(q + 1)];
                cd acc(0.0, 0.0);
                for (int a = 0; a < st.dl; ++a) {
                    for (int b = 0; b < st.dr; ++b) {
                        const cd z_ab =
                            st.data[static_cast<size_t>((a * 4 + 0) * st.dr + b)] -
                            st.data[static_cast<size_t>((a * 4 + 3) * st.dr + b)];
                        acc += lv[static_cast<size_t>(a)] * z_ab * rv[static_cast<size_t>(b)];
                    }
                }
                out_z[q] = acc.real() * inv_tr;
            }
        }

        if (out_zz) {
            for (int q = 0; q < n - 1; ++q) {
                const auto& stL = sites[static_cast<size_t>(q)];
                const auto& stR = sites[static_cast<size_t>(q + 1)];
                const auto& lv = L_tr[static_cast<size_t>(q)];
                const auto& rv = R_tr[static_cast<size_t>(q + 2)];
                std::vector<cd> mid(static_cast<size_t>(stL.dr), cd(0.0, 0.0));
                for (int a = 0; a < stL.dl; ++a) {
                    for (int m = 0; m < stL.dr; ++m) {
                        const cd z_am =
                            stL.data[static_cast<size_t>((a * 4 + 0) * stL.dr + m)] -
                            stL.data[static_cast<size_t>((a * 4 + 3) * stL.dr + m)];
                        mid[static_cast<size_t>(m)] += lv[static_cast<size_t>(a)] * z_am;
                    }
                }
                cd acc(0.0, 0.0);
                for (int m = 0; m < stR.dl; ++m) {
                    for (int b = 0; b < stR.dr; ++b) {
                        const cd z_mb =
                            stR.data[static_cast<size_t>((m * 4 + 0) * stR.dr + b)] -
                            stR.data[static_cast<size_t>((m * 4 + 3) * stR.dr + b)];
                        acc += mid[static_cast<size_t>(m)] * z_mb * rv[static_cast<size_t>(b)];
                    }
                }
                out_zz[q] = acc.real() * inv_tr;
            }
        }

        return trace_val;
    }

    // Exact Purity Tr(rho^2) = <vec(rho) | vec(rho)> via O(n * chi^3) transfer contraction
    double compute_purity() const {
        std::vector<cd> env_l = {cd(1.0, 0.0)};
        for (int q = 0; q < n; ++q) {
            const auto& st = sites[static_cast<size_t>(q)];
            const int dl = st.dl;
            const int dr = st.dr;
            std::vector<cd> nxt_l(static_cast<size_t>(dr) * static_cast<size_t>(dr), cd(0.0, 0.0));
            for (int s = 0; s < 4; ++s) {
                std::vector<cd> tmp(static_cast<size_t>(dl) * static_cast<size_t>(dr), cd(0.0, 0.0));
                for (int ap = 0; ap < dl; ++ap) {
                    for (int a = 0; a < dl; ++a) {
                        const cd el = env_l[static_cast<size_t>(a) * static_cast<size_t>(dl) + static_cast<size_t>(ap)];
                        if (std::norm(el) == 0.0) continue;
                        const cd* arow = st.data.data() + static_cast<size_t>((a * 4 + s) * dr);
                        cd* trow = tmp.data() + static_cast<size_t>(ap) * static_cast<size_t>(dr);
                        for (int b = 0; b < dr; ++b) trow[b] += el * arow[b];
                    }
                }
                for (int b = 0; b < dr; ++b) {
                    for (int bp = 0; bp < dr; ++bp) {
                        cd acc(0.0, 0.0);
                        for (int ap = 0; ap < dl; ++ap) {
                            acc += tmp[static_cast<size_t>(ap) * static_cast<size_t>(dr) + static_cast<size_t>(b)] *
                                   std::conj(st.data[static_cast<size_t>((ap * 4 + s) * dr + bp)]);
                        }
                        nxt_l[static_cast<size_t>(b) * static_cast<size_t>(dr) + static_cast<size_t>(bp)] += acc;
                    }
                }
            }
            env_l = std::move(nxt_l);
        }
        return env_l[0].real();
    }
};

}  // namespace

// Run 1D Noisy MPO Tensor-Network Circuit
// op_codes: 1=X, 2=Y, 3=Z, 4=H, 5=S, 6=SDG, 7=T, 8=TDG, 9=SX, 10=RX, 11=RY, 12=RZ,
//           20=CX(q0->q1), 21=CZ(q0,q1), 24=RZZ(q0,q1,theta)
QV_API int32_t qv_mpo_run_noisy_circuit(
    int32_t num_qubits,
    int32_t chi_max,
    const int32_t* op_codes,
    const int32_t* q0,
    const int32_t* q1,
    const double* theta,
    int32_t num_ops,
    double p_depol_1q,
    double p_depol_2q,
    double t1_us,
    double t2_us,
    double gate_1q_ns,
    double gate_2q_ns,
    double* out_z_exp,         // [num_qubits]
    double* out_zz_exp,        // [num_qubits - 1]
    double* out_op_entropy,    // [num_qubits - 1]
    int32_t* out_bond_dims,    // [num_qubits - 1]
    double* out_trace,         // [1]
    double* out_purity,        // [1]
    double* out_trunc_error    // [1]
) {
    if (!op_codes || !q0 || !q1 || !theta || !out_z_exp || !out_zz_exp || !out_op_entropy ||
        !out_bond_dims || !out_trace || !out_purity || !out_trunc_error ||
        num_qubits < 2 || num_qubits > 128 || chi_max < 1 || chi_max > 64) {
        return -1;
    }

    auto compute_t1_tphi = [&](double dt_ns, double& g1, double& d_off) {
        g1 = 0.0;
        d_off = 1.0;
        if (dt_ns <= 0.0 || t1_us <= 0.0) return;
        const double dt_us = dt_ns * 1e-3;
        g1 = 1.0 - std::exp(-dt_us / t1_us);
        if (t2_us > 0.0) {
            const double r_phi = std::max(0.0, (1.0 / t2_us) - 0.5 / t1_us);
            d_off = std::exp(-dt_us * r_phi);
        }
    };

    double g1_1q = 0.0, doff_1q = 1.0, g1_2q = 0.0, doff_2q = 1.0;
    compute_t1_tphi(gate_1q_ns, g1_1q, doff_1q);
    compute_t1_tphi(gate_2q_ns, g1_2q, doff_2q);

    NoisyMpoState mpo(num_qubits, chi_max);

    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t op = op_codes[k];
        const int32_t a = q0[k];
        const int32_t b = q1[k];
        const double ang = theta[k];

        if (op == 20 || op == 21 || op == 24) {
            if (a < 0 || a >= num_qubits || b < 0 || b >= num_qubits || std::abs(a - b) != 1) {
                return -2;
            }
            const int left = std::min(a, b);
            cd G[16] = {};
            if (op == 20) {
                for (int i = 0; i < 4; ++i) G[i * 4 + i] = cd(1.0, 0.0);
                if (a < b) {
                    G[2 * 4 + 2] = 0.0; G[3 * 4 + 3] = 0.0;
                    G[2 * 4 + 3] = 1.0; G[3 * 4 + 2] = 1.0;
                } else {
                    G[1 * 4 + 1] = 0.0; G[3 * 4 + 3] = 0.0;
                    G[1 * 4 + 3] = 1.0; G[3 * 4 + 1] = 1.0;
                }
            } else if (op == 21) {
                G[0] = 1.0; G[5] = 1.0; G[10] = 1.0; G[15] = -1.0;
            } else {
                const cd em(std::cos(0.5 * ang), -std::sin(0.5 * ang));
                const cd ep(std::cos(0.5 * ang), std::sin(0.5 * ang));
                G[0] = em; G[5] = ep; G[10] = ep; G[15] = em;
            }
            mpo.apply_2q_nn_noisy(left, G, 0.5 * p_depol_2q, g1_2q, doff_2q);
        } else {
            if (a < 0 || a >= num_qubits) return -3;
            cd u[4] = {1.0, 0.0, 0.0, 1.0};
            if (op == 1) { u[0] = 0; u[1] = 1; u[2] = 1; u[3] = 0; }
            else if (op == 2) { u[0] = 0; u[1] = cd(0, -1); u[2] = cd(0, 1); u[3] = 0; }
            else if (op == 3) { u[0] = 1; u[1] = 0; u[2] = 0; u[3] = -1; }
            else if (op == 4) { u[0] = kInvSqrt2; u[1] = kInvSqrt2; u[2] = kInvSqrt2; u[3] = -kInvSqrt2; }
            else if (op == 5) { u[3] = cd(0, 1); }
            else if (op == 6) { u[3] = cd(0, -1); }
            else if (op == 7) { u[3] = cd(kInvSqrt2, kInvSqrt2); }
            else if (op == 8) { u[3] = cd(kInvSqrt2, -kInvSqrt2); }
            else if (op == 9) { u[0] = cd(0.5, 0.5); u[1] = cd(0.5, -0.5); u[2] = cd(0.5, -0.5); u[3] = cd(0.5, 0.5); }
            else if (op == 10) {
                const double c = std::cos(0.5 * ang), s = std::sin(0.5 * ang);
                u[0] = c; u[1] = cd(0, -s); u[2] = cd(0, -s); u[3] = c;
            } else if (op == 11) {
                const double c = std::cos(0.5 * ang), s = std::sin(0.5 * ang);
                u[0] = c; u[1] = -s; u[2] = s; u[3] = c;
            } else if (op == 12) {
                const double c = std::cos(0.5 * ang), s = std::sin(0.5 * ang);
                u[0] = cd(c, -s); u[1] = 0; u[2] = 0; u[3] = cd(c, s);
            }
            mpo.apply_1q_unitary(a, u);
            if (op != 12) {  // Virtual-Z is noiseless
                mpo.apply_depol_1q(a, p_depol_1q);
                mpo.apply_t1_tphi_1q(a, g1_1q, doff_1q);
            }
        }
    }

    *out_trace = mpo.compute_trace_and_z(out_z_exp, out_zz_exp);
    *out_purity = mpo.compute_purity();
    *out_trunc_error = mpo.cumulative_trunc_error;
    for (int i = 0; i < num_qubits - 1; ++i) {
        out_op_entropy[i] = mpo.op_entropy[static_cast<size_t>(i)];
        out_bond_dims[i] = mpo.sites[static_cast<size_t>(i)].dr;
    }
    return 0;
}
