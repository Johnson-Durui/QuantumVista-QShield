// Density-matrix simulator for up to 10 qubits: rho is a dim x dim complex
// matrix (dim = 2^n, row-major, separate re and im arrays).
//
// Gates: every gate of the state-vector engine, with the same codes and
// conventions (qv_gates.h). A gate U acting on k qubits is applied exactly as
// rho -> U rho U^dagger: U on the row index and conj(U) on the column index.
// Unknown gate codes and bad qubit indices are refused before rho is touched.
//
// Noise after every gate (all of it optional; zero parameters give the ideal
// result, |psi><psi| of the state-vector engine):
//   * one-qubit gates except RZ and P (frame changes, no duration): one-qubit
//     depolarizing channel with error probability p_1q (X, Y, Z each p_1q/3),
//     then amplitude damping (T1) and pure dephasing for gate_1q_ns;
//   * gates on k = 2 or 3 qubits: k-qubit depolarizing channel with error
//     probability p_2q (each of the 4^k - 1 non-identity Pauli products with
//     probability p_2q / (4^k - 1); for k = 2 the usual 15-Pauli channel), then
//     T1 and dephasing for gate_2q_ns on each of the k qubits.
// T1 <= 0 switches amplitude damping off; T2 <= 0 switches extra dephasing off.
// The dephasing rate is 1/T2 - 1/(2 T1) (clamped at 0).

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

#include "qv_common.h"
#include "qv_gates.h"

namespace {

using namespace qv;

struct Cpx {
    double r;
    double i;
};

inline Cpx cmul(Cpx a, Cpx b) { return {a.r * b.r - a.i * b.i, a.r * b.i + a.i * b.r}; }

// Full 2^k x 2^k matrix of one gate and the qubits it acts on (local bit j <-> qubit qs[j]).
struct GateMatrix {
    int k = 0;
    int32_t qs[3] = {-1, -1, -1};
    Cpx m[64] = {};
    Cpx& at(int r, int c) { return m[r * (1 << k) + c]; }
};

void set_identity(GateMatrix& g) {
    const int d = 1 << g.k;
    for (int i = 0; i < d * d; ++i) g.m[i] = {0.0, 0.0};
    for (int i = 0; i < d; ++i) g.at(i, i) = {1.0, 0.0};
}

// Controlled (or plain) one-qubit gate: local bit 0 is the target, bits 1.. are controls.
void controlled_u(GateMatrix& g, const U2& u, int32_t t, int32_t c1, int32_t c2) {
    g.k = 1 + (c1 >= 0 ? 1 : 0) + (c2 >= 0 ? 1 : 0);
    g.qs[0] = t;
    g.qs[1] = c1;
    g.qs[2] = c2;
    set_identity(g);
    const int d = 1 << g.k;
    const int l0 = d - 2, l1 = d - 1;  // all controls 1, target 0 / 1
    g.at(l0, l0) = {u.u00r, u.u00i};
    g.at(l0, l1) = {u.u01r, u.u01i};
    g.at(l1, l0) = {u.u10r, u.u10i};
    g.at(l1, l1) = {u.u11r, u.u11i};
}

void build_gate(GateMatrix& g, int32_t code, int32_t t, int32_t c1, int32_t c2, double p0, double p1, double p2) {
    if (is_one_qubit(code)) {
        controlled_u(g, make_u2(code, p0, p1, p2), t, c1, c2);
        return;
    }
    switch (code) {
        case G_CX: controlled_u(g, make_u2(G_X, 0, 0, 0), t, c1, -1); return;
        case G_CZ: controlled_u(g, make_u2(G_Z, 0, 0, 0), t, c1, -1); return;
        case G_CRX: controlled_u(g, make_u2(G_RX, p0, 0, 0), t, c1, -1); return;
        case G_CRY: controlled_u(g, make_u2(G_RY, p0, 0, 0), t, c1, -1); return;
        case G_CRZ: controlled_u(g, make_u2(G_RZ, p0, 0, 0), t, c1, -1); return;
        case G_CCX: controlled_u(g, make_u2(G_X, 0, 0, 0), t, c1, c2); return;
        case G_CSWAP:  // control c1 (bit 2) swaps c2 (bit 0) and t (bit 1)
            g.k = 3;
            g.qs[0] = c2; g.qs[1] = t; g.qs[2] = c1;
            set_identity(g);
            g.at(5, 5) = {0, 0}; g.at(6, 6) = {0, 0};
            g.at(5, 6) = {1, 0}; g.at(6, 5) = {1, 0};
            return;
        default: break;
    }
    // the symmetric two-qubit gates on (c1, t): local bit 0 = c1, bit 1 = t
    g.k = 2;
    g.qs[0] = c1; g.qs[1] = t; g.qs[2] = -1;
    set_identity(g);
    const double c = std::cos(0.5 * p0), s = std::sin(0.5 * p0);
    switch (code) {
        case G_SWAP:
            g.at(1, 1) = {0, 0}; g.at(2, 2) = {0, 0};
            g.at(1, 2) = {1, 0}; g.at(2, 1) = {1, 0};
            break;
        case G_ISWAP:
            g.at(1, 1) = {0, 0}; g.at(2, 2) = {0, 0};
            g.at(1, 2) = {0, 1}; g.at(2, 1) = {0, 1};
            break;
        case G_RZZ:  // exp(-i p0/2) on equal bits, exp(+i p0/2) otherwise
            g.at(0, 0) = {c, -s}; g.at(3, 3) = {c, -s};
            g.at(1, 1) = {c, s}; g.at(2, 2) = {c, s};
            break;
        case G_RXX:
        case G_RYY:
            for (int l = 0; l < 4; ++l) {
                g.at(l, l) = {c, 0};
                const bool equal_bits = (l == 0 || l == 3);
                const double sg = (code == G_RYY && equal_bits) ? -s : s;
                g.at(l, l ^ 3) = {0, -sg};  // -i s g
            }
            break;
        default: break;
    }
}

// Applies M (2^k x 2^k) to the bit positions bits[0..k-1] of the vector (re, im) of length 2^total_bits.
void apply_matrix(double* re, double* im, int total_bits, const int* bits, int k, const Cpx* M, bool conjugate) {
    const int d = 1 << k;
    size_t off[8];
    size_t mask = 0;
    for (int l = 0; l < d; ++l) {
        size_t o = 0;
        for (int j = 0; j < k; ++j) {
            if ((l >> j) & 1) o |= size_t(1) << bits[j];
        }
        off[l] = o;
    }
    for (int j = 0; j < k; ++j) mask |= size_t(1) << bits[j];
    const double sgn = conjugate ? -1.0 : 1.0;
    const int64_t n = int64_t(1) << total_bits;
    QV_OMP(omp parallel for schedule(static) if(n >= 4096))
    for (int64_t idx = 0; idx < n; ++idx) {
        const size_t base = static_cast<size_t>(idx);
        if (base & mask) continue;
        Cpx in[8];
        for (int l = 0; l < d; ++l) in[l] = {re[base + off[l]], im[base + off[l]]};
        for (int r = 0; r < d; ++r) {
            double ar = 0.0, ai = 0.0;
            for (int c = 0; c < d; ++c) {
                const Cpx m = M[r * d + c];
                const Cpx p = cmul({m.r, sgn * m.i}, in[c]);
                ar += p.r;
                ai += p.i;
            }
            re[base + off[r]] = ar;
            im[base + off[r]] = ai;
        }
    }
}

// rho -> lam rho + (1 - lam) Tr_S(rho) (x) I_S / 2^k on the qubit set qs[0..k-1]: the error
// probability p spread uniformly over the 4^k - 1 non-identity Pauli products.
void apply_depolarizing(double* re, double* im, int32_t dim, const int32_t* qs, int k, double p) {
    if (p <= 0.0) return;
    const int d = 1 << k;
    const double four_k = static_cast<double>(1 << (2 * k));
    const double lam = 1.0 - p * four_k / (four_k - 1.0);
    size_t off[8];
    size_t mask = 0;
    for (int l = 0; l < d; ++l) {
        size_t o = 0;
        for (int j = 0; j < k; ++j) {
            if ((l >> j) & 1) o |= size_t(1) << qs[j];
        }
        off[l] = o;
    }
    for (int j = 0; j < k; ++j) mask |= size_t(1) << qs[j];
    const size_t sd = static_cast<size_t>(dim);
    QV_OMP(omp parallel for schedule(static) if(dim >= 64))
    for (int32_t r = 0; r < dim; ++r) {
        if (static_cast<size_t>(r) & mask) continue;
        for (int32_t c = 0; c < dim; ++c) {
            if (static_cast<size_t>(c) & mask) continue;
            double tr_r = 0.0, tr_i = 0.0;
            for (int l = 0; l < d; ++l) {
                const size_t e = (static_cast<size_t>(r) + off[l]) * sd + static_cast<size_t>(c) + off[l];
                tr_r += re[e];
                tr_i += im[e];
            }
            for (int l1 = 0; l1 < d; ++l1) {
                for (int l2 = 0; l2 < d; ++l2) {
                    const size_t e = (static_cast<size_t>(r) + off[l1]) * sd + static_cast<size_t>(c) + off[l2];
                    re[e] *= lam;
                    im[e] *= lam;
                    if (l1 == l2) {
                        re[e] += (1.0 - lam) * tr_r / d;
                        im[e] += (1.0 - lam) * tr_i / d;
                    }
                }
            }
        }
    }
}

// Amplitude damping (gamma) and pure dephasing (off-diagonal factor damp_off) on qubit q.
void apply_t1_tphi_1q_dm(double* re, double* im, int32_t dim, int32_t q, double gamma_t1, double damp_off) {
    if (gamma_t1 <= 0.0 && damp_off >= 1.0) return;
    const int32_t bit = 1 << q;
    const double keep11 = 1.0 - gamma_t1;
    const double off_scale = std::sqrt(std::max(0.0, keep11)) * damp_off;
    QV_OMP(omp parallel for schedule(static) if(dim >= 64))
    for (int32_t r0 = 0; r0 < dim; ++r0) {
        if (r0 & bit) continue;
        const int32_t r1 = r0 | bit;
        double* r0_re = re + static_cast<size_t>(r0) * dim;
        double* r0_im = im + static_cast<size_t>(r0) * dim;
        double* r1_re = re + static_cast<size_t>(r1) * dim;
        double* r1_im = im + static_cast<size_t>(r1) * dim;
        for (int32_t c0 = 0; c0 < dim; ++c0) {
            if (c0 & bit) continue;
            const int32_t c1 = c0 | bit;
            r0_re[c0] += gamma_t1 * r1_re[c1];
            r0_im[c0] += gamma_t1 * r1_im[c1];
            r1_re[c1] *= keep11;
            r1_im[c1] *= keep11;
            r0_re[c1] *= off_scale; r0_im[c1] *= off_scale;
            r1_re[c0] *= off_scale; r1_im[c0] *= off_scale;
        }
    }
}

}  // namespace

// rho_re/rho_im: dim x dim (dim = 2^num_qubits), row-major, the initial state (usually |0..0><0..0|).
// Gate k: codes[k] on tgts[k] with ctrl1[k], ctrl2[k] (-1 when unused); the layout is that of
// qv_sv_run_circuit. *out_purity = Tr(rho^2), *out_trace = Tr(rho) of the final state.
QV_API int32_t qv_dm_run_noisy_circuit(
    int32_t num_qubits,
    double* rho_re,
    double* rho_im,
    const int32_t* codes,
    const int32_t* tgts,
    const int32_t* ctrl1,
    const int32_t* ctrl2,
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
    if (num_qubits < 1 || num_qubits > 10 || !rho_re || !rho_im || !out_purity || !out_trace || num_ops < 0) {
        return QV_ERR_ARG;
    }
    if (num_ops > 0 && (!codes || !tgts || !ctrl1 || !ctrl2 || !p0 || !p1 || !p2)) return QV_ERR_ARG;
    if (!prob_ok(p_depol_1q) || !prob_ok(p_depol_2q) || !qv::finite(t1_us) || !qv::finite(t2_us) ||
        !qv::finite(gate_1q_ns) || !qv::finite(gate_2q_ns) || gate_1q_ns < 0.0 || gate_2q_ns < 0.0) {
        return QV_ERR_ARG;
    }
    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t rc = validate_op(num_qubits, codes[k], tgts[k], ctrl1[k], ctrl2[k], p0[k], p1[k], p2[k]);
        if (rc != QV_OK) return rc;
    }
    const int32_t dim = 1 << num_qubits;
    double g1_1q, doff_1q, g1_2q, doff_2q;
    relaxation_factors(gate_1q_ns, t1_us, t2_us, g1_1q, doff_1q);
    relaxation_factors(gate_2q_ns, t1_us, t2_us, g1_2q, doff_2q);

    GateMatrix g;
    for (int32_t op = 0; op < num_ops; ++op) {
        const int32_t code = codes[op];
        build_gate(g, code, tgts[op], ctrl1[op], ctrl2[op], p0[op], p1[op], p2[op]);
        if (!(code == G_I && g.k == 1)) {
            int row_bits[3], col_bits[3];
            for (int j = 0; j < g.k; ++j) {
                row_bits[j] = g.qs[j] + num_qubits;  // the row index occupies the high n bits of r * dim + c
                col_bits[j] = g.qs[j];
            }
            apply_matrix(rho_re, rho_im, 2 * num_qubits, row_bits, g.k, g.m, false);
            apply_matrix(rho_re, rho_im, 2 * num_qubits, col_bits, g.k, g.m, true);
        }
        if (g.k == 1) {
            if (code == G_RZ || code == G_P) continue;  // frame change: no duration, no noise
            apply_depolarizing(rho_re, rho_im, dim, g.qs, 1, p_depol_1q);
            apply_t1_tphi_1q_dm(rho_re, rho_im, dim, g.qs[0], g1_1q, doff_1q);
        } else {
            apply_depolarizing(rho_re, rho_im, dim, g.qs, g.k, p_depol_2q);
            for (int j = 0; j < g.k; ++j) apply_t1_tphi_1q_dm(rho_re, rho_im, dim, g.qs[j], g1_2q, doff_2q);
        }
    }

    double tr = 0.0;
    double pur = 0.0;
    QV_OMP(omp parallel for reduction(+:tr,pur) schedule(static) if(dim >= 64))
    for (int32_t r = 0; r < dim; ++r) {
        tr += rho_re[static_cast<size_t>(r) * dim + r];
        const double* rr = rho_re + static_cast<size_t>(r) * dim;
        const double* ri = rho_im + static_cast<size_t>(r) * dim;
        for (int32_t c = 0; c < dim; ++c) pur += rr[c] * rr[c] + ri[c] * ri[c];
    }
    if (!std::isfinite(tr) || !std::isfinite(pur)) return QV_ERR_NUMERIC;
    *out_trace = tr;
    *out_purity = pur;
    return QV_OK;
}
