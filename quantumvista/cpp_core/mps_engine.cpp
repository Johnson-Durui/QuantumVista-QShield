// Matrix product state (MPS) simulator for one-dimensional circuits.
//
// The n-qubit state is a chain of tensors A[q] (left bond, physical bit, right
// bond). The chain is kept in mixed canonical form: every tensor left of the
// orthogonality centre is left-orthonormal and every tensor right of it is
// right-orthonormal. A two-qubit gate on neighbours (q, q+1) first moves the
// centre to q, so the singular values of the two-site block are the Schmidt
// coefficients of the state across bond q; keeping the largest chi_max of them
// is the best truncation in 2-norm, and the discarded weight eps (the sum of
// the dropped squared Schmidt coefficients) is exact.
//
// Outputs: <Z_q> for every qubit; the entanglement entropy (bits) of every bond,
// computed from the Schmidt values of the final state; the bond dimensions; the
// sum of discarded weights; and a lower bound on the fidelity with the exact
// state, cos^2(sum_i arccos sqrt(1 - eps_i)) (triangle inequality for the
// Fubini-Study angle; 1 when nothing was discarded).
//
// Gates: every one-qubit gate of qv_gates.h; CX, CZ, CRX, CRY, CRZ, SWAP,
// iSWAP, RZZ, RXX, RYY on neighbouring qubits. Anything else is refused.

#include <algorithm>
#include <cmath>
#include <complex>
#include <cstdint>
#include <vector>

#include "qv_common.h"
#include "qv_gates.h"
#include "qv_mps.h"

namespace {

using qv::cd;

// 4x4 matrix of a two-qubit gate on (left, left+1) in the basis |s_left s_right> (s_left most significant).
// `ctrl_is_left`: for controlled gates, whether the control is the left qubit.
void two_qubit_matrix(int32_t code, double theta, bool ctrl_is_left, cd G[16]) {
    for (int i = 0; i < 16; ++i) G[i] = 0.0;
    const double c = std::cos(0.5 * theta), s = std::sin(0.5 * theta);
    auto controlled = [&](const qv::U2& u) {
        for (int i = 0; i < 4; ++i) G[i * 4 + i] = 1.0;
        // indices where the control bit is 1: left control -> {2, 3} (target = right bit); right control -> {1, 3}
        const int i0 = ctrl_is_left ? 2 : 1, i1 = 3;
        G[i0 * 4 + i0] = cd(u.u00r, u.u00i);
        G[i0 * 4 + i1] = cd(u.u01r, u.u01i);
        G[i1 * 4 + i0] = cd(u.u10r, u.u10i);
        G[i1 * 4 + i1] = cd(u.u11r, u.u11i);
    };
    switch (code) {
        case qv::G_CX: controlled(qv::make_u2(qv::G_X, 0, 0, 0)); break;
        case qv::G_CZ: controlled(qv::make_u2(qv::G_Z, 0, 0, 0)); break;
        case qv::G_CRX: controlled(qv::make_u2(qv::G_RX, theta, 0, 0)); break;
        case qv::G_CRY: controlled(qv::make_u2(qv::G_RY, theta, 0, 0)); break;
        case qv::G_CRZ: controlled(qv::make_u2(qv::G_RZ, theta, 0, 0)); break;
        case qv::G_SWAP: G[0] = 1.0; G[1 * 4 + 2] = 1.0; G[2 * 4 + 1] = 1.0; G[15] = 1.0; break;
        case qv::G_ISWAP: G[0] = 1.0; G[1 * 4 + 2] = cd(0, 1); G[2 * 4 + 1] = cd(0, 1); G[15] = 1.0; break;
        case qv::G_RZZ: G[0] = cd(c, -s); G[5] = cd(c, s); G[10] = cd(c, s); G[15] = cd(c, -s); break;
        case qv::G_RXX:
        case qv::G_RYY:
            for (int l = 0; l < 4; ++l) {
                G[l * 4 + l] = c;
                const bool equal_bits = (l == 0 || l == 3);
                const double sg = (code == qv::G_RYY && equal_bits) ? -s : s;
                G[l * 4 + (l ^ 3)] = cd(0, -sg);
            }
            break;
        default: break;
    }
}

bool is_mps_pair_gate(int32_t code) {
    return code == qv::G_CX || code == qv::G_CZ || code == qv::G_CRX || code == qv::G_CRY || code == qv::G_CRZ ||
           code == qv::G_SWAP || code == qv::G_ISWAP || code == qv::G_RZZ || code == qv::G_RXX || code == qv::G_RYY;
}

}  // namespace

// MPS circuit on n qubits (2..256), bond dimension at most chi_max (1..64).
// Gate k: op_codes[k] (qv_gates.h codes); one-qubit gates on q0[k] with q1[k] = -1 and angle theta[k]
// (gates with two or three parameters are not available here); two-qubit gates on (q0[k], q1[k]) with
// |q0 - q1| = 1, where q0 is the control of controlled gates.
QV_API int32_t qv_mps_run_circuit(
    int32_t num_qubits,
    int32_t chi_max,
    const int32_t* op_codes,
    const int32_t* q0,
    const int32_t* q1,
    const double* theta,
    int32_t num_ops,
    double* out_z_exp,          // [num_qubits]
    double* out_bond_entropy,   // [num_qubits - 1], bits
    int32_t* out_bond_dims,     // [num_qubits - 1]
    double* out_fidelity_bound, // [1]
    double* out_discarded       // [1]
) {
    if (!out_z_exp || !out_bond_entropy || !out_bond_dims || !out_fidelity_bound || !out_discarded ||
        num_qubits < 2 || num_qubits > 256 || chi_max < 1 || chi_max > 64 || num_ops < 0) {
        return QV_ERR_ARG;
    }
    if (num_ops > 0 && (!op_codes || !q0 || !q1 || !theta)) return QV_ERR_ARG;
    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t op = op_codes[k];
        if (!qv::finite(theta[k])) return QV_ERR_ARG;
        if (qv::is_one_qubit(op)) {
            if (op == qv::G_U2 || op == qv::G_U3) return QV_ERR_GATE;  // need more than one angle
            if (!qv::in_range(q0[k], num_qubits) || q1[k] != -1) return QV_ERR_QUBIT;
        } else if (is_mps_pair_gate(op)) {
            if (!qv::in_range(q0[k], num_qubits) || !qv::in_range(q1[k], num_qubits)) return QV_ERR_QUBIT;
            if (std::abs(q0[k] - q1[k]) != 1) return QV_ERR_QUBIT;  // neighbours only
        } else {
            return QV_ERR_GATE;
        }
    }

    qv::MpsState mps(num_qubits, chi_max);
    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t op = op_codes[k];
        const int32_t a = q0[k];
        const int32_t b = q1[k];
        if (qv::is_one_qubit(op)) {
            mps.apply_1q(a, qv::make_u2(op, theta[k], 0.0, 0.0));
        } else {
            cd G[16];
            two_qubit_matrix(op, theta[k], a < b, G);
            mps.apply_2q_nn(std::min(a, b), G);
        }
    }

    mps.local_z_expectations(out_z_exp);
    mps.bond_entropies(out_bond_entropy);
    for (int i = 0; i < num_qubits - 1; ++i) out_bond_dims[i] = mps.sites[i].dr;
    *out_discarded = mps.discarded_weight;
    *out_fidelity_bound = mps.fidelity_bound();
    for (int i = 0; i < num_qubits; ++i) {
        if (!std::isfinite(out_z_exp[i])) return QV_ERR_NUMERIC;
    }
    return QV_OK;
}
