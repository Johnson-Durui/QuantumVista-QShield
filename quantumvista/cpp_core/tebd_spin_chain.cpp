// Real-time evolution of an open spin-1/2 chain by time-evolving block
// decimation (TEBD) on a matrix product state.
//
//   H = sum_q [ J_xy (X_q X_{q+1} + Y_q Y_{q+1}) / 2 + J_z Z_q Z_{q+1} ] + h_x sum_q X_q
//
// One time step is the second-order Suzuki-Trotter product
// even(dt/2) odd(dt) even(dt/2) over the bonds, so the Trotter error of the
// final state falls as dt^2. Bond gates are matrix exponentials computed to
// rounding error. The state is kept in canonical form (qv_mps.h), so a bond is
// truncated to its chi_max largest Schmidt coefficients and the entropy is that
// of the state itself.
//
// Start states: 0 = one flipped spin at site n/2 in an all-up chain,
//               1 = Neel state 0101...
//
// This is time evolution only; there is no ground-state search (DMRG) here.

#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdint>
#include <vector>

#include "qv_common.h"
#include "qv_mps.h"

namespace {

using qv::cd;
using Gate4 = std::array<cd, 16>;

Gate4 mul4(const Gate4& a, const Gate4& b) {
    Gate4 out{};
    for (int r = 0; r < 4; ++r)
        for (int c = 0; c < 4; ++c) {
            cd acc(0.0, 0.0);
            for (int k = 0; k < 4; ++k) acc += a[r * 4 + k] * b[k * 4 + c];
            out[r * 4 + c] = acc;
        }
    return out;
}

// exp(-i dt H) of a 4x4 matrix: Taylor series after scaling to norm <= 1/2, then repeated squaring.
Gate4 expm_neg_i(const Gate4& H, double dt) {
    double norm = 0.0;
    for (int r = 0; r < 4; ++r) {
        double row = 0.0;
        for (int c = 0; c < 4; ++c) row += std::abs(H[r * 4 + c]) * dt;
        norm = std::max(norm, row);
    }
    int squarings = 0;
    while (norm > 0.5) { norm *= 0.5; ++squarings; }
    const double scale = dt / std::ldexp(1.0, squarings);
    Gate4 M{}, U{}, term{};
    for (int i = 0; i < 16; ++i) M[i] = cd(0.0, -scale) * H[i];
    for (int i = 0; i < 4; ++i) { U[i * 4 + i] = 1.0; term[i * 4 + i] = 1.0; }
    for (int k = 1; k <= 18; ++k) {
        term = mul4(term, M);
        for (auto& t : term) t /= static_cast<double>(k);
        for (int i = 0; i < 16; ++i) U[i] += term[i];
    }
    for (int s = 0; s < squarings; ++s) U = mul4(U, U);
    return U;
}

// Two-site term J_xy (XX + YY)/2 + J_z ZZ + hl X_left + hr X_right, basis |s_q s_{q+1}>.
Gate4 bond_hamiltonian(double j_xy, double j_z, double hl, double hr) {
    Gate4 H{};
    H[0] = j_z; H[5] = -j_z; H[10] = -j_z; H[15] = j_z;
    H[1 * 4 + 2] = j_xy;
    H[2 * 4 + 1] = j_xy;
    H[0 * 4 + 2] += hl; H[2 * 4 + 0] += hl;
    H[1 * 4 + 3] += hl; H[3 * 4 + 1] += hl;
    H[0 * 4 + 1] += hr; H[1 * 4 + 0] += hr;
    H[2 * 4 + 3] += hr; H[3 * 4 + 2] += hr;
    return H;
}

}  // namespace

// num_qubits 4..64, chi_max 2..32, dt in (0, 1], num_steps 1..1000, |J|, |h| <= 100.
QV_API int32_t qv_tebd_spin_chain_dynamics(
    int32_t num_qubits,
    int32_t chi_max,
    int32_t init_mode,           // 0: one flipped spin at n/2, 1: Neel state
    double j_xy,
    double j_z,
    double h_x,
    double dt,
    int32_t num_steps,
    double* out_z_spacetime,     // [(num_steps + 1) * num_qubits], row t: <Z_q(t dt)>
    double* out_mid_entropy,     // [num_steps + 1], entropy (bits) across the middle bond
    double* out_fidelity_bound,  // [1], lower bound on the fidelity with the untruncated Trotter state
    double* out_discarded,       // [1], sum of discarded Schmidt weights
    int32_t* out_max_bond_used   // [1]
) {
    if (!out_z_spacetime || !out_mid_entropy || !out_fidelity_bound || !out_discarded || !out_max_bond_used ||
        num_qubits < 4 || num_qubits > 64 || chi_max < 2 || chi_max > 32 || num_steps < 1 || num_steps > 1000 ||
        (init_mode != 0 && init_mode != 1) || !qv::prob_ok(dt, 0.0, 1.0) || dt <= 0.0 ||
        !qv::prob_ok(j_xy, -100.0, 100.0) || !qv::prob_ok(j_z, -100.0, 100.0) || !qv::prob_ok(h_x, -100.0, 100.0)) {
        return QV_ERR_ARG;
    }

    const int n = num_qubits;
    qv::MpsState mps(n, chi_max);
    mps.set_basis_state([&](int i) { return init_mode == 0 ? i == n / 2 : (i & 1) == 1; });
    const int mid_bond = n / 2 - 1;

    // The field of a site is shared by its two bonds; an end site has only one.
    std::vector<Gate4> gate(static_cast<size_t>(n - 1));
    for (int q = 0; q < n - 1; ++q) {
        const double hl = h_x * (q == 0 ? 1.0 : 0.5);
        const double hr = h_x * (q == n - 2 ? 1.0 : 0.5);
        gate[q] = expm_neg_i(bond_hamiltonian(j_xy, j_z, hl, hr), (q & 1) == 0 ? 0.5 * dt : dt);
    }

    int max_bond = 1;
    auto sweep = [&](int parity, bool to_right) {
        const int last = ((n - 2 - parity) / 2) * 2 + parity;
        for (int k = parity; k <= last; k += 2) {
            const int q = to_right ? k : last - (k - parity);
            mps.apply_2q_nn(q, gate[q].data(), to_right);
            max_bond = std::max(max_bond, mps.sites[q].dr);
        }
    };

    mps.local_z_expectations(out_z_spacetime);
    out_mid_entropy[0] = 0.0;
    for (int st = 1; st <= num_steps; ++st) {
        // The three layers sweep in alternating directions so that the centre never travels idle.
        const bool forward = (st & 1) == 1;
        sweep(0, forward);
        sweep(1, !forward);
        sweep(0, forward);
        mps.local_z_expectations(out_z_spacetime + static_cast<size_t>(st) * n);
        out_mid_entropy[st] = mps.bond_entropy(mid_bond);
    }

    for (int64_t i = 0; i < static_cast<int64_t>(num_steps + 1) * n; ++i) {
        if (!std::isfinite(out_z_spacetime[i])) return QV_ERR_NUMERIC;
    }
    *out_fidelity_bound = mps.fidelity_bound();
    *out_discarded = mps.discarded_weight;
    *out_max_bond_used = max_bond;
    return QV_OK;
}
