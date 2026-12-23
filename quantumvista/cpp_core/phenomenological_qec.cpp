// Rotated surface code with repeated, imperfect syndrome measurement:
// the phenomenological noise model.
//
// In each of `rounds` rounds every qubit gets an X error with probability p_data
// and every check outcome is reported wrong with probability p_meas. A last
// round without measurement errors closes the history, as when the data qubits
// themselves are read out. There are no gates in this model, hence no errors
// spread by two-qubit gates: it is NOT circuit-level noise, whose thresholds
// are several times lower.
//
// Decoder: exact minimum-weight perfect matching in space and time
// (qv_matching.h) with the log-likelihood weights ln((1-p)/p).

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <vector>

#include "qv_common.h"
#include "qv_matching.h"

QV_API int32_t qv_phenomenological_qec_monte_carlo(
    int32_t num_data,
    int32_t num_z_stabs,
    const uint8_t* hz_mat,      // [num_z_stabs * num_data], at most two ones per column
    const uint8_t* logical_z,   // [num_data]
    int32_t rounds,
    double p_data,
    double p_meas,
    int32_t num_trials,
    uint64_t seed,
    int32_t* out_logical_failures,
    double* out_avg_defects,
    double* out_avg_decode_us
) {
    if (!hz_mat || !logical_z || !out_logical_failures || !out_avg_defects || !out_avg_decode_us ||
        num_data < 1 || num_data > 2000 || num_z_stabs < 1 || num_z_stabs > 1000 ||
        rounds < 1 || rounds > 1000 || num_trials < 1 || !qv::prob_ok(p_data) || !qv::prob_ok(p_meas)) {
        return QV_ERR_ARG;
    }
    qv::MatchingGraph g;
    if (!g.build(num_data, num_z_stabs, hz_mat, logical_z)) return QV_ERR_ARG;

    // Weights need 0 < p < 1/2; the errors themselves are drawn with the given values.
    const double pd = std::clamp(p_data, 1e-6, 0.45);
    const double pm = std::clamp(p_meas, 1e-6, 0.45);
    const double w_space = std::log((1.0 - pd) / pd);
    const double w_time = std::log((1.0 - pm) / pm);

    int32_t total_fails = 0;
    int64_t total_defects = 0;
    double total_decode_us = 0.0;

    QV_OMP(omp parallel reduction(+:total_fails,total_defects,total_decode_us))
    {
        std::vector<uint8_t> cum_x(num_data);
        std::vector<uint8_t> prev_syn(num_z_stabs);
        std::vector<qv::Defect> defects;
        qv::Matcher matcher;

        QV_OMP(omp for schedule(dynamic, 64))
        for (int32_t trial = 0; trial < num_trials; ++trial) {
            auto rng = qv::SplitMix64::for_trial(seed, static_cast<uint64_t>(trial));
            std::fill(cum_x.begin(), cum_x.end(), uint8_t{0});
            std::fill(prev_syn.begin(), prev_syn.end(), uint8_t{0});
            defects.clear();

            for (int r = 0; r <= rounds; ++r) {
                const bool last = (r == rounds);  // perfect readout: no new errors, no wrong outcomes
                if (!last) {
                    for (int q = 0; q < num_data; ++q)
                        if (rng.next_double() < p_data) cum_x[q] ^= 1;
                }
                for (int s = 0; s < num_z_stabs; ++s) {
                    uint8_t syn = 0;
                    for (int q : g.stab_to_data[s]) syn ^= cum_x[q];
                    if (!last && rng.next_double() < p_meas) syn ^= 1;
                    if (syn ^ prev_syn[s]) defects.push_back({r, s});
                    prev_syn[s] = syn;
                }
            }

            total_defects += static_cast<int64_t>(defects.size());
            const auto t0 = std::chrono::steady_clock::now();
            const uint8_t corr_par = matcher.match(g, defects, w_space, w_time).parity;
            const auto t1 = std::chrono::steady_clock::now();
            total_decode_us += std::chrono::duration<double, std::micro>(t1 - t0).count();

            uint8_t err_par = 0;
            for (int q = 0; q < num_data; ++q) err_par ^= static_cast<uint8_t>(cum_x[q] & g.logical_op[q]);
            if (err_par ^ corr_par) ++total_fails;
        }
    }

    *out_logical_failures = total_fails;
    *out_avg_defects = static_cast<double>(total_defects) / num_trials;
    *out_avg_decode_us = total_decode_us / num_trials;
    return QV_OK;
}
