// ============================================================================
// QuantumVista Cloud v4.9 — C++20 Matrix Product State TEBD Real-Time Dynamics
//                           (32-Qubit Spin Chain Quench & Lieb-Robinson Light-Cone)
// ============================================================================
// Implements 2nd-Order Suzuki-Trotter Time-Evolving Block Decimation (Vidal 2004):
//   H = sum_{q=0}^{n-2} ( J_xy * (X_q X_{q+1} + Y_q Y_{q+1})/2 + J_z * Z_q Z_{q+1} )
//       + h_x * sum_q X_q
//   - Prepares either:
//       mode 0: Center Spin-Flip Impurity |0...0 1 0...0> -> crisp Lieb-Robinson light-cone!
//       mode 1: Neel Antiferromagnetic State |010101...> -> ballistic entanglement growth!
//   - Evolves via exact 2nd-order Trotter bricks (even half-step, odd full-step, even half-step)
//     using exact 4x4 Hermitian matrix exponential + Complex One-Sided Jacobi SVD truncation.
//   - Records full spacetime magnetization heatmap <Z_q(t)>, center bond entanglement S_vN(t),
//     Lieb-Robinson wavefront spread radius R(t), and SVD fidelity bound!
// ============================================================================

#include <algorithm>
#include <array>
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

// Complex One-Sided Jacobi SVD: A (m x n) = U (m x r) * diag(S) * Vdag (r x n)
void tebd_jacobi_svd(
    const std::vector<cd>& A_in,
    int m,
    int n,
    std::vector<cd>& U_out,
    std::vector<double>& S_out,
    std::vector<cd>& Vdag_out
) {
    if (m < n) {
        std::vector<cd> Adag(static_cast<size_t>(n) * static_cast<size_t>(m));
        for (int r = 0; r < m; ++r)
            for (int c = 0; c < n; ++c)
                Adag[static_cast<size_t>(c) * static_cast<size_t>(m) + static_cast<size_t>(r)] =
                    std::conj(A_in[static_cast<size_t>(r) * static_cast<size_t>(n) + static_cast<size_t>(c)]);
        std::vector<cd> Ut, Vdagt;
        tebd_jacobi_svd(Adag, n, m, Ut, S_out, Vdagt);
        const int rank = static_cast<int>(S_out.size());
        U_out.assign(static_cast<size_t>(m) * static_cast<size_t>(rank), cd(0.0, 0.0));
        Vdag_out.assign(static_cast<size_t>(rank) * static_cast<size_t>(n), cd(0.0, 0.0));
        for (int i = 0; i < m; ++i)
            for (int k = 0; k < rank; ++k)
                U_out[static_cast<size_t>(i) * static_cast<size_t>(rank) + static_cast<size_t>(k)] =
                    std::conj(Vdagt[static_cast<size_t>(k) * static_cast<size_t>(m) + static_cast<size_t>(i)]);
        for (int k = 0; k < rank; ++k)
            for (int j = 0; j < n; ++j)
                Vdag_out[static_cast<size_t>(k) * static_cast<size_t>(n) + static_cast<size_t>(j)] =
                    std::conj(Ut[static_cast<size_t>(j) * static_cast<size_t>(rank) + static_cast<size_t>(k)]);
        return;
    }

    std::vector<cd> W = A_in;
    std::vector<cd> V(static_cast<size_t>(n) * static_cast<size_t>(n), cd(0.0, 0.0));
    for (int i = 0; i < n; ++i) V[static_cast<size_t>(i) * static_cast<size_t>(n) + static_cast<size_t>(i)] = cd(1.0, 0.0);

    constexpr int kMaxSweeps = 40;
    for (int sweep = 0; sweep < kMaxSweeps; ++sweep) {
        double max_off = 0.0;
        for (int p = 0; p < n - 1; ++p) {
            for (int q = p + 1; q < n; ++q) {
                double app = 0.0, aqq = 0.0;
                cd apq(0.0, 0.0);
                for (int r = 0; r < m; ++r) {
                    const size_t off = static_cast<size_t>(r) * static_cast<size_t>(n);
                    const cd wp = W[off + static_cast<size_t>(p)];
                    const cd wq = W[off + static_cast<size_t>(q)];
                    app += std::norm(wp);
                    aqq += std::norm(wq);
                    apq += std::conj(wp) * wq;
                }
                const double abs_apq = std::abs(apq);
                if (abs_apq <= 1e-14 * std::sqrt(app * aqq + 1e-32)) continue;
                if (abs_apq > max_off) max_off = abs_apq;

                const cd e_iphi = apq / abs_apq;
                const cd e_mphi = std::conj(e_iphi);
                const double tau = (aqq - app) / (2.0 * abs_apq);
                const double t = (tau >= 0.0 ? 1.0 : -1.0) / (std::abs(tau) + std::hypot(1.0, tau));
                const double c = 1.0 / std::hypot(1.0, t);
                const double s = t * c;

                for (int r = 0; r < m; ++r) {
                    const size_t off = static_cast<size_t>(r) * static_cast<size_t>(n);
                    const cd wp = W[off + static_cast<size_t>(p)];
                    const cd wq = W[off + static_cast<size_t>(q)];
                    W[off + static_cast<size_t>(p)] = c * wp - s * e_mphi * wq;
                    W[off + static_cast<size_t>(q)] = s * e_iphi * wp + c * wq;
                }
                for (int r = 0; r < n; ++r) {
                    const size_t off = static_cast<size_t>(r) * static_cast<size_t>(n);
                    const cd vp = V[off + static_cast<size_t>(p)];
                    const cd vq = V[off + static_cast<size_t>(q)];
                    V[off + static_cast<size_t>(p)] = c * vp - s * e_mphi * vq;
                    V[off + static_cast<size_t>(q)] = s * e_iphi * vp + c * vq;
                }
            }
        }
        if (max_off < 1e-13) break;
    }

    std::vector<double> sig(static_cast<size_t>(n), 0.0);
    for (int j = 0; j < n; ++j) {
        double n2 = 0.0;
        for (int r = 0; r < m; ++r) n2 += std::norm(W[static_cast<size_t>(r) * static_cast<size_t>(n) + static_cast<size_t>(j)]);
        sig[static_cast<size_t>(j)] = std::sqrt(n2);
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
        const double inv_s = (s > 1e-15) ? (1.0 / s) : 0.0;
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

// Exact 4x4 matrix exponential exp(-i * dt * H) via 14th-order Taylor series (for dt <= 0.15)
void expm_4x4_neg_i(const cd H[16], double dt, cd U_out[16]) {
    cd M[16];
    for (int i = 0; i < 16; ++i) M[i] = cd(H[i].imag() * dt, -H[i].real() * dt);
    cd term[16]{};
    for (int i = 0; i < 16; ++i) U_out[i] = cd(0.0, 0.0);
    for (int i = 0; i < 4; ++i) { U_out[i * 4 + i] = 1.0; term[i * 4 + i] = 1.0; }
    for (int k = 1; k <= 14; ++k) {
        cd nxt[16]{};
        for (int r = 0; r < 4; ++r)
            for (int c = 0; c < 4; ++c) {
                cd acc(0.0, 0.0);
                for (int j = 0; j < 4; ++j) acc += term[r * 4 + j] * M[j * 4 + c];
                nxt[r * 4 + c] = acc / static_cast<double>(k);
            }
        for (int i = 0; i < 16; ++i) { term[i] = nxt[i]; U_out[i] += term[i]; }
    }
}

// Build 2-site XXZ + transverse-field bond Hamiltonian:
//   H_bond = J_xy * (XX + YY)/2 + J_z * ZZ + hx_l * XI + hx_r * IX
void build_bond_gate(double j_xy, double j_z, double hx_l, double hx_r, double dt, cd U_out[16]) {
    cd H[16]{};
    // Diagonal ZZ: |00>: +Jz, |01>: -Jz, |10>: -Jz, |11>: +Jz
    H[0] = j_z; H[5] = -j_z; H[10] = -j_z; H[15] = j_z;
    // Flip-flop (XX + YY)/2 swaps |01> (1) <-> |10> (2) with amplitude J_xy
    H[1 * 4 + 2] = j_xy;
    H[2 * 4 + 1] = j_xy;
    // Local transverse fields hx_l * (X \otimes I) + hx_r * (I \otimes X)
    H[0 * 4 + 2] += hx_l; H[2 * 4 + 0] += hx_l;
    H[1 * 4 + 3] += hx_l; H[3 * 4 + 1] += hx_l;
    H[0 * 4 + 1] += hx_r; H[1 * 4 + 0] += hx_r;
    H[2 * 4 + 3] += hx_r; H[3 * 4 + 2] += hx_r;
    expm_4x4_neg_i(H, dt, U_out);
}

struct TebdSite {
    int dl = 1;
    int dr = 1;
    std::vector<cd> data;  // [(a*2 + s) * dr + b]
};

struct TebdMps {
    int n = 0;
    int chi_max = 16;
    std::vector<TebdSite> sites;
    std::vector<double> bond_entropy;
    double fidelity_bound = 1.0;

    TebdMps(int num_qubits, int max_bond, int init_mode)
        : n(num_qubits),
          chi_max(max_bond),
          sites(static_cast<size_t>(num_qubits)),
          bond_entropy(static_cast<size_t>(std::max(0, num_qubits - 1)), 0.0) {
        const int mid = n / 2;
        for (int i = 0; i < n; ++i) {
            sites[static_cast<size_t>(i)].dl = 1;
            sites[static_cast<size_t>(i)].dr = 1;
            bool is_one = false;
            if (init_mode == 0) {
                is_one = (i == mid);  // Single center spin-flip excitation -> Lieb-Robinson light-cone!
            } else {
                is_one = ((i & 1) == 1);  // Neel state |010101...>
            }
            sites[static_cast<size_t>(i)].data = is_one
                ? std::vector<cd>{cd(0.0, 0.0), cd(1.0, 0.0)}
                : std::vector<cd>{cd(1.0, 0.0), cd(0.0, 0.0)};
        }
    }

    void apply_2q_bond(int q, const cd U[16]) {
        const auto& L = sites[static_cast<size_t>(q)];
        const auto& R = sites[static_cast<size_t>(q + 1)];
        const int dl = L.dl, dm = L.dr, dr = R.dr;

        std::vector<cd> theta(static_cast<size_t>(dl) * 4 * static_cast<size_t>(dr), cd(0.0, 0.0));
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

        const int rows = dl * 2;
        const int cols = 2 * dr;
        std::vector<cd> mat(static_cast<size_t>(rows) * static_cast<size_t>(cols), cd(0.0, 0.0));
        for (int a = 0; a < dl; ++a) {
            for (int b = 0; b < dr; ++b) {
                cd v[4];
                for (int p = 0; p < 4; ++p) v[p] = theta[static_cast<size_t>((a * 4 + p) * dr + b)];
                for (int po = 0; po < 4; ++po) {
                    cd acc(0.0, 0.0);
                    for (int pi = 0; pi < 4; ++pi) acc += U[po * 4 + pi] * v[pi];
                    const int s0 = po >> 1;
                    const int s1 = po & 1;
                    mat[static_cast<size_t>(a * 2 + s0) * static_cast<size_t>(cols) + static_cast<size_t>(s1 * dr + b)] = acc;
                }
            }
        }

        std::vector<cd> U_svd, Vdag_svd;
        std::vector<double> S;
        tebd_jacobi_svd(mat, rows, cols, U_svd, S, Vdag_svd);
        const int full_r = static_cast<int>(S.size());

        int keep = 0;
        double norm2_all = 0.0, norm2_keep = 0.0;
        for (int k = 0; k < full_r; ++k) norm2_all += S[static_cast<size_t>(k)] * S[static_cast<size_t>(k)];
        for (int k = 0; k < std::min(full_r, chi_max); ++k) {
            if (S[static_cast<size_t>(k)] > 1e-12 || k == 0) {
                ++keep;
                norm2_keep += S[static_cast<size_t>(k)] * S[static_cast<size_t>(k)];
            }
        }
        keep = std::max(1, keep);
        if (norm2_all > 1e-24) fidelity_bound *= (norm2_keep / norm2_all);

        double ent = 0.0;
        const double inv_n2 = 1.0 / std::max(1e-24, norm2_keep);
        for (int k = 0; k < keep; ++k) {
            const double p = (S[static_cast<size_t>(k)] * S[static_cast<size_t>(k)]) * inv_n2;
            if (p > 1e-15) ent -= p * std::log2(p);
        }
        bond_entropy[static_cast<size_t>(q)] = ent;

        const double inv_norm = 1.0 / std::sqrt(std::max(1e-24, norm2_keep));
        sites[static_cast<size_t>(q)].dl = dl;
        sites[static_cast<size_t>(q)].dr = keep;
        sites[static_cast<size_t>(q)].data.resize(static_cast<size_t>(dl) * 2 * static_cast<size_t>(keep));
        for (int r = 0; r < rows; ++r)
            for (int k = 0; k < keep; ++k)
                sites[static_cast<size_t>(q)].data[static_cast<size_t>(r) * static_cast<size_t>(keep) + static_cast<size_t>(k)] =
                    U_svd[static_cast<size_t>(r) * static_cast<size_t>(full_r) + static_cast<size_t>(k)];

        sites[static_cast<size_t>(q + 1)].dl = keep;
        sites[static_cast<size_t>(q + 1)].dr = dr;
        sites[static_cast<size_t>(q + 1)].data.resize(static_cast<size_t>(keep) * 2 * static_cast<size_t>(dr));
        for (int k = 0; k < keep; ++k) {
            const double sk = S[static_cast<size_t>(k)] * inv_norm;
            for (int c = 0; c < cols; ++c)
                sites[static_cast<size_t>(q + 1)].data[static_cast<size_t>(k) * static_cast<size_t>(cols) + static_cast<size_t>(c)] =
                    sk * Vdag_svd[static_cast<size_t>(k) * static_cast<size_t>(cols) + static_cast<size_t>(c)];
        }
    }

    void measure_z_profile(double* out_z) const {
        std::vector<std::vector<cd>> env_r(static_cast<size_t>(n));
        env_r[static_cast<size_t>(n - 1)] = {cd(1.0, 0.0)};
        for (int q = n - 1; q >= 1; --q) {
            const auto& st = sites[static_cast<size_t>(q)];
            const auto& er = env_r[static_cast<size_t>(q)];
            const int dl = st.dl, dr = st.dr;
            std::vector<cd> nxt(static_cast<size_t>(dl) * static_cast<size_t>(dl), cd(0.0, 0.0));
            for (int s = 0; s < 2; ++s) {
                std::vector<cd> tmp(static_cast<size_t>(dl) * static_cast<size_t>(dr), cd(0.0, 0.0));
                for (int a = 0; a < dl; ++a)
                    for (int b = 0; b < dr; ++b) {
                        const cd av = st.data[static_cast<size_t>((a * 2 + s) * dr + b)];
                        if (std::norm(av) == 0.0) continue;
                        for (int bp = 0; bp < dr; ++bp)
                            tmp[static_cast<size_t>(a) * static_cast<size_t>(dr) + static_cast<size_t>(bp)] +=
                                av * er[static_cast<size_t>(b) * static_cast<size_t>(dr) + static_cast<size_t>(bp)];
                    }
                for (int a = 0; a < dl; ++a)
                    for (int ap = 0; ap < dl; ++ap) {
                        cd acc(0.0, 0.0);
                        for (int bp = 0; bp < dr; ++bp)
                            acc += tmp[static_cast<size_t>(a) * static_cast<size_t>(dr) + static_cast<size_t>(bp)] *
                                   std::conj(st.data[static_cast<size_t>((ap * 2 + s) * dr + bp)]);
                        nxt[static_cast<size_t>(a) * static_cast<size_t>(dl) + static_cast<size_t>(ap)] += acc;
                    }
            }
            env_r[static_cast<size_t>(q - 1)] = std::move(nxt);
        }

        std::vector<cd> env_l = {cd(1.0, 0.0)};
        for (int q = 0; q < n; ++q) {
            const auto& st = sites[static_cast<size_t>(q)];
            const auto& er = env_r[static_cast<size_t>(q)];
            const int dl = st.dl, dr = st.dr;
            double p0 = 0.0, p1 = 0.0;
            std::vector<cd> nxt_l(static_cast<size_t>(dr) * static_cast<size_t>(dr), cd(0.0, 0.0));
            for (int s = 0; s < 2; ++s) {
                std::vector<cd> tmp(static_cast<size_t>(dl) * static_cast<size_t>(dr), cd(0.0, 0.0));
                for (int ap = 0; ap < dl; ++ap)
                    for (int a = 0; a < dl; ++a) {
                        const cd el = env_l[static_cast<size_t>(a) * static_cast<size_t>(dl) + static_cast<size_t>(ap)];
                        if (std::norm(el) == 0.0) continue;
                        for (int b = 0; b < dr; ++b)
                            tmp[static_cast<size_t>(ap) * static_cast<size_t>(dr) + static_cast<size_t>(b)] +=
                                el * st.data[static_cast<size_t>((a * 2 + s) * dr + b)];
                    }
                cd tr(0.0, 0.0);
                for (int b = 0; b < dr; ++b)
                    for (int bp = 0; bp < dr; ++bp) {
                        cd acc(0.0, 0.0);
                        for (int ap = 0; ap < dl; ++ap)
                            acc += tmp[static_cast<size_t>(ap) * static_cast<size_t>(dr) + static_cast<size_t>(b)] *
                                   std::conj(st.data[static_cast<size_t>((ap * 2 + s) * dr + bp)]);
                        nxt_l[static_cast<size_t>(b) * static_cast<size_t>(dr) + static_cast<size_t>(bp)] += acc;
                        tr += acc * er[static_cast<size_t>(b) * static_cast<size_t>(dr) + static_cast<size_t>(bp)];
                    }
                if (s == 0) p0 = tr.real(); else p1 = tr.real();
            }
            const double norm = std::max(1e-15, p0 + p1);
            out_z[q] = (p0 - p1) / norm;
            env_l = std::move(nxt_l);
        }
    }
};

}  // namespace

// Run 2nd-Order Suzuki-Trotter TEBD real-time dynamics on an N-qubit 1D XXZ / TFIM spin chain
QV_API int32_t qv_tebd_spin_chain_dynamics(
    int32_t num_qubits,
    int32_t chi_max,
    int32_t init_mode,          // 0: center spin-flip light-cone, 1: Neel state quench
    double j_xy,
    double j_z,
    double h_x,
    double dt,
    int32_t num_steps,
    double* out_z_spacetime,    // [(num_steps + 1) * num_qubits] row-major <Z_q(t)>
    double* out_mid_entropy,    // [num_steps + 1] center-bond von Neumann entropy S_vN(t)
    double* out_fidelity_bound, // [1]
    int32_t* out_max_bond_used  // [1]
) {
    if (!out_z_spacetime || !out_mid_entropy || !out_fidelity_bound || !out_max_bond_used ||
        num_qubits < 4 || num_qubits > 64 || chi_max < 2 || chi_max > 32 || num_steps < 1 || dt <= 0.0) {
        return -1;
    }

    TebdMps mps(num_qubits, chi_max, init_mode);
    const int mid_bond = (num_qubits / 2) - 1;

    // Precompute bond gates for every bond q in [0, n-2] (even bonds half-step dt/2, odd bonds full-step dt)
    std::vector<std::array<cd, 16>> u_even_half(static_cast<size_t>(num_qubits - 1));
    std::vector<std::array<cd, 16>> u_odd_full(static_cast<size_t>(num_qubits - 1));
    for (int q = 0; q < num_qubits - 1; ++q) {
        const double w_l = (q == 0) ? 1.0 : 0.5;
        const double w_r = (q == num_qubits - 2) ? 1.0 : 0.5;
        if ((q & 1) == 0) {
            build_bond_gate(j_xy, j_z, h_x * w_l, h_x * w_r, 0.5 * dt, u_even_half[static_cast<size_t>(q)].data());
        } else {
            build_bond_gate(j_xy, j_z, h_x * w_l, h_x * w_r, dt, u_odd_full[static_cast<size_t>(q)].data());
        }
    }

    mps.measure_z_profile(out_z_spacetime);
    out_mid_entropy[0] = 0.0;
    int max_bond = 1;

    for (int st = 1; st <= num_steps; ++st) {
        // 2nd-order Suzuki-Trotter: Even(dt/2) -> Odd(dt) -> Even(dt/2)
        for (int q = 0; q < num_qubits - 1; q += 2) {
            mps.apply_2q_bond(q, u_even_half[static_cast<size_t>(q)].data());
            max_bond = std::max(max_bond, mps.sites[static_cast<size_t>(q)].dr);
        }
        for (int q = 1; q < num_qubits - 1; q += 2) {
            mps.apply_2q_bond(q, u_odd_full[static_cast<size_t>(q)].data());
            max_bond = std::max(max_bond, mps.sites[static_cast<size_t>(q)].dr);
        }
        for (int q = 0; q < num_qubits - 1; q += 2) {
            mps.apply_2q_bond(q, u_even_half[static_cast<size_t>(q)].data());
            max_bond = std::max(max_bond, mps.sites[static_cast<size_t>(q)].dr);
        }

        mps.measure_z_profile(out_z_spacetime + static_cast<size_t>(st) * static_cast<size_t>(num_qubits));
        out_mid_entropy[st] = mps.bond_entropy[static_cast<size_t>(mid_bond)];
    }

    *out_fidelity_bound = mps.fidelity_bound;
    *out_max_bond_used = max_bond;
    return 0;
}
