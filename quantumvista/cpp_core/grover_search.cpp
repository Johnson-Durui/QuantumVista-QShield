// Grover search on an exact state vector of n qubits.
//
// The marked items are the inputs x in [0, 2^n) whose toy_hash32(x, seed) starts
// with `zero_bits` zero bits: a proof-of-work puzzle in miniature. toy_hash32 is
// a small invertible 32-bit mixing function, NOT SHA-256 and not secure; it only
// provides a reproducible marked set. The oracle is applied from a table, so no
// reversible circuit for the hash is simulated or costed.
//
// One iteration = phase oracle, then the diffusion operator built from Hadamard
// gates. The success probability after k iterations is sin^2((2k + 1) theta)
// with sin^2(theta) = M / N; the largest deviation from this formula is returned.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

#include "qv_common.h"

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kInvSqrt2 = 0.70710678118654752440;

uint32_t toy_hash32(uint32_t x, uint32_t seed) {
    uint32_t v = x ^ (seed * 0x9E3779B1U + 0x85EBCA6BU);
    v ^= (v >> 16);
    v *= 0x7FEB352DU;
    v ^= (v >> 15);
    v *= 0x846CA68BU;
    v ^= (v >> 16);
    return v;
}

// Hadamard on every qubit. The amplitudes of this algorithm stay real.
void hadamard_all(std::vector<double>& a, int n) {
    const int32_t dim = 1 << n;
    for (int q = 0; q < n; ++q) {
        const int32_t half = 1 << q;
        QV_OMP(omp parallel for schedule(static) if(dim >= 16384))
        for (int32_t base = 0; base < dim; base += 2 * half) {
            double* lo = a.data() + base;
            double* hi = lo + half;
            for (int32_t i = 0; i < half; ++i) {
                const double u = lo[i], v = hi[i];
                lo[i] = (u + v) * kInvSqrt2;
                hi[i] = (u - v) * kInvSqrt2;
            }
        }
    }
}

}  // namespace

// n_qubits 4..16, zero_bits 1..24, max_iterations 1..1000.
QV_API int32_t qv_grover_pow_preimage(
    int32_t n_qubits,
    int32_t zero_bits,
    uint32_t seed,
    int32_t max_iterations,
    double* out_success_prob,     // [max_iterations + 1], probability of a marked item after k iterations
    double* out_classical_prob,   // [max_iterations + 1], same for k + 1 random guesses with replacement
    int32_t max_winners,
    int32_t* out_winner_inputs,   // [max_winners], marked inputs sorted by hash value
    uint32_t* out_winner_hashes,  // [max_winners]
    double* out_winner_probs,     // [max_winners], probability of each at the best iteration
    int32_t* out_ints,            // [4]: N, M, best iteration k*, winners written
    double* out_dbls              // [4]: M/N, success probability at k*, largest deviation from the formula, norm error
) {
    if (!out_success_prob || !out_classical_prob || !out_winner_inputs || !out_winner_hashes || !out_winner_probs ||
        !out_ints || !out_dbls || n_qubits < 4 || n_qubits > 16 || zero_bits < 1 || zero_bits > 24 ||
        max_iterations < 1 || max_iterations > 1000 || max_winners < 1) {
        return QV_ERR_ARG;
    }

    const int32_t dim = 1 << n_qubits;
    std::vector<uint8_t> marked(static_cast<size_t>(dim), uint8_t{0});
    std::vector<int32_t> winners;
    for (int32_t x = 0; x < dim; ++x) {
        if ((toy_hash32(static_cast<uint32_t>(x), seed) >> (32 - zero_bits)) == 0U) {
            marked[x] = 1;
            winners.push_back(x);
        }
    }
    const int32_t m = static_cast<int32_t>(winners.size());
    const double frac = static_cast<double>(m) / dim;
    const double theta = std::asin(std::sqrt(frac));
    // sin^2((2k+1) theta) first peaks where (2k+1) theta is closest to pi/2, i.e. at floor(pi / (4 theta)).
    // Without a marked item there is nothing to amplify and k* = 0.
    const int32_t k_best = (m > 0) ? std::min(static_cast<int32_t>(std::floor(kPi / (4.0 * theta))), max_iterations) : 0;

    std::vector<double> amp(static_cast<size_t>(dim), 0.0);
    amp[0] = 1.0;
    hadamard_all(amp, n_qubits);

    double formula_err = 0.0, norm_err = 0.0, best_prob = 0.0;
    std::vector<double> winner_prob(winners.size(), 0.0);
    for (int32_t k = 0; k <= max_iterations; ++k) {
        if (k > 0) {
            for (int32_t x : winners) amp[x] = -amp[x];  // oracle
            hadamard_all(amp, n_qubits);                 // diffusion: H (2|0><0| - 1) H
            for (int32_t x = 1; x < dim; ++x) amp[x] = -amp[x];
            hadamard_all(amp, n_qubits);
        }
        double p = 0.0, norm = 0.0;
        for (int32_t x = 0; x < dim; ++x) {
            const double w = amp[x] * amp[x];
            norm += w;
            if (marked[x]) p += w;
        }
        out_success_prob[k] = p;
        out_classical_prob[k] = 1.0 - std::pow(1.0 - frac, k + 1.0);
        const double s = std::sin((2.0 * k + 1.0) * theta);
        formula_err = std::max(formula_err, std::abs(p - s * s));
        norm_err = std::max(norm_err, std::abs(norm - 1.0));
        if (k == k_best) {
            best_prob = p;
            for (size_t i = 0; i < winners.size(); ++i) winner_prob[i] = amp[winners[i]] * amp[winners[i]];
        }
    }

    std::vector<size_t> order(winners.size());
    for (size_t i = 0; i < order.size(); ++i) order[i] = i;
    std::sort(order.begin(), order.end(), [&](size_t a, size_t b) {
        return toy_hash32(static_cast<uint32_t>(winners[a]), seed) < toy_hash32(static_cast<uint32_t>(winners[b]), seed);
    });
    const int32_t written = std::min(max_winners, m);
    for (int32_t i = 0; i < written; ++i) {
        const size_t w = order[i];
        out_winner_inputs[i] = winners[w];
        out_winner_hashes[i] = toy_hash32(static_cast<uint32_t>(winners[w]), seed);
        out_winner_probs[i] = winner_prob[w];
    }

    out_ints[0] = dim;
    out_ints[1] = m;
    out_ints[2] = k_best;
    out_ints[3] = written;
    out_dbls[0] = frac;
    out_dbls[1] = best_prob;
    out_dbls[2] = formula_err;
    out_dbls[3] = norm_err;
    return QV_OK;
}
