// Quantum LDPC codes under independent X errors with perfect syndrome
// measurement ("code capacity"), decoded by belief propagation and ordered
// statistics decoding (BP+OSD; Panteleev and Kalachev 2021, Roffe et al. 2020).
//
//   1. Normalised min-sum belief propagation (scaling 0.80).
//   2. If its answer does not reproduce the syndrome: Gaussian elimination over
//      GF(2) on the columns sorted by reliability (OSD-0), then a combination
//      sweep over the free columns: the 28 least reliable one at a time and all
//      pairs of the 12 least reliable. The lightest solution wins; ties go to the
//      one belief propagation finds more likely.
//
// A trial fails when any of the k logical operators is flipped after correction.
// Used with the bivariate bicycle codes of Bravyi et al. (Nature 627, 778, 2024).

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <numeric>
#include <vector>
#include "qv_common.h"

namespace {

struct SparseParityCode {
    int m = 0; // number of checks (rows of H)
    int n = 0; // number of data qubits (cols of H)
    int k = 0; // number of logical operators (rows of L)
    std::vector<std::vector<int>> check_adj; // c -> list of variable indices
    std::vector<std::vector<int>> var_adj;   // v -> list of check indices
    // Flat edge indexing: each (c, pos) has edge_id in [0..E-1]
    int num_edges = 0;
    std::vector<std::vector<int>> check_edge_ids;
    std::vector<std::vector<int>> var_edge_ids;
    std::vector<uint8_t> h_dense; // m * n
    std::vector<uint8_t> l_dense; // k * n

    void build(int num_checks, int num_vars, int num_logical, const uint8_t* h_mat, const uint8_t* l_mat) {
        m = num_checks;
        n = num_vars;
        k = num_logical;
        h_dense.assign(h_mat, h_mat + static_cast<size_t>(m) * n);
        l_dense.assign(l_mat, l_mat + static_cast<size_t>(k) * n);

        check_adj.assign(m, {});
        var_adj.assign(n, {});
        check_edge_ids.assign(m, {});
        var_edge_ids.assign(n, {});
        num_edges = 0;

        for (int c = 0; c < m; ++c) {
            for (int v = 0; v < n; ++v) {
                if (h_dense[static_cast<size_t>(c) * n + v]) {
                    int eid = num_edges++;
                    check_adj[c].push_back(v);
                    check_edge_ids[c].push_back(eid);
                    var_adj[v].push_back(c);
                    var_edge_ids[v].push_back(eid);
                }
            }
        }
    }

    inline bool check_syndrome(const std::vector<uint8_t>& e, const std::vector<uint8_t>& syn) const {
        for (int c = 0; c < m; ++c) {
            uint8_t par = 0;
            for (int v : check_adj[c]) par ^= e[v];
            if (par != syn[c]) return false;
        }
        return true;
    }
};

// Ordered statistics decoding with a combination sweep. Rows are bit-packed in five 64-bit
// words: up to 319 columns and the syndrome column.
void solve_osd_cs(
    const SparseParityCode& code,
    const std::vector<uint8_t>& syn,
    const std::vector<double>& post_llr,
    std::vector<uint8_t>& out_corr
) {
    const int m = code.m;
    const int n = code.n;
    std::fill(out_corr.begin(), out_corr.end(), uint8_t{0});

    // post_llr = ln(P(no error) / P(error)): the smallest value is the likeliest error, so sort ascending.
    std::vector<int> order(n);
    std::iota(order.begin(), order.end(), 0);
    std::sort(order.begin(), order.end(), [&](int a, int b) {
        return post_llr[a] < post_llr[b];
    });

    // Augmented matrix [H with sorted columns | syndrome].
    constexpr int MAX_W = 5;
    const int rhs_col = n;
    const int n_words = (rhs_col + 64) / 64;
    std::vector<std::array<uint64_t, MAX_W>> mat(m);
    for (int r = 0; r < m; ++r) {
        mat[r].fill(0ULL);
        for (int col = 0; col < n; ++col) {
            int orig_v = order[col];
            if (code.h_dense[static_cast<size_t>(r) * n + orig_v]) {
                mat[r][col >> 6] |= (uint64_t{1} << (col & 63));
            }
        }
        if (syn[r]) {
            mat[r][rhs_col >> 6] |= (uint64_t{1} << (rhs_col & 63));
        }
    }

    // Gauss-Jordan elimination, pivots from the likeliest column on.
    std::vector<int> pivot_col_for_row(m, -1);
    std::vector<uint8_t> is_pivot(n, uint8_t{0});
    int rank = 0;

    for (int col = 0; col < n && rank < m; ++col) {
        int w_idx = col >> 6;
        uint64_t bit = uint64_t{1} << (col & 63);
        int piv = -1;
        for (int r = rank; r < m; ++r) {
            if (mat[r][w_idx] & bit) {
                piv = r;
                break;
            }
        }
        if (piv == -1) continue;
        if (piv != rank) std::swap(mat[piv], mat[rank]);

        // Clear the column above and below the pivot, so that later steps only read rows.
        for (int r = 0; r < m; ++r) {
            if (r != rank && (mat[r][w_idx] & bit)) {
                for (int w = 0; w < n_words; ++w) mat[r][w] ^= mat[rank][w];
            }
        }
        pivot_col_for_row[rank] = col;
        is_pivot[col] = 1;
        ++rank;
    }

    // OSD-0 base solution: set all non-pivot cols to 0 -> e_S[r] = rhs[r]
    std::vector<uint8_t> base_sol(n, uint8_t{0});
    int rhs_w = rhs_col >> 6;
    uint64_t rhs_bit = uint64_t{1} << (rhs_col & 63);
    for (int r = 0; r < rank; ++r) {
        if (mat[r][rhs_w] & rhs_bit) {
            base_sol[pivot_col_for_row[r]] = 1;
        }
    }

    auto ml_cost = [&](const std::vector<uint8_t>& sol_ord) -> double {
        // Equal error probabilities: the likeliest solution has the fewest errors. The clamped
        // reliability sum only decides between solutions of equal weight.
        double wt = 0.0;
        double tie = 0.0;
        for (int col = 0; col < n; ++col) {
            if (sol_ord[col]) {
                wt += 1.0;
                tie += post_llr[order[col]];
            }
        }
        return wt * 100.0 + std::clamp(tie, -50.0, 50.0);
    };

    std::vector<uint8_t> best_sol = base_sol;
    double best_cost = ml_cost(base_sol);

    // Combination sweep, first part: flip one of the 28 least reliable free columns.
    std::vector<int> free_cols;
    free_cols.reserve(28);
    for (int col = 0; col < n && static_cast<int>(free_cols.size()) < 28; ++col) {
        if (!is_pivot[col]) free_cols.push_back(col);
    }

    auto eval_flip1 = [&](int fcol, std::vector<uint8_t>& buf) {
        buf = base_sol;
        buf[fcol] ^= 1;
        int fw = fcol >> 6;
        uint64_t fbit = uint64_t{1} << (fcol & 63);
        for (int r = 0; r < rank; ++r) {
            if (mat[r][fw] & fbit) buf[pivot_col_for_row[r]] ^= 1;
        }
    };

    std::vector<uint8_t> cand(n, uint8_t{0});
    for (int fcol : free_cols) {
        eval_flip1(fcol, cand);
        double c_val = ml_cost(cand);
        if (c_val < best_cost) {
            best_cost = c_val;
            best_sol = cand;
        }
    }

    // Second part: flip two of the 12 least reliable free columns.
    const int n_pair = std::min(12, static_cast<int>(free_cols.size()));
    for (int i = 0; i < n_pair; ++i) {
        int fc1 = free_cols[i];
        int fw1 = fc1 >> 6;
        uint64_t fbit1 = uint64_t{1} << (fc1 & 63);
        for (int j = i + 1; j < n_pair; ++j) {
            int fc2 = free_cols[j];
            int fw2 = fc2 >> 6;
            uint64_t fbit2 = uint64_t{1} << (fc2 & 63);
            cand = base_sol;
            cand[fc1] ^= 1;
            cand[fc2] ^= 1;
            for (int r = 0; r < rank; ++r) {
                if (mat[r][fw1] & fbit1) cand[pivot_col_for_row[r]] ^= 1;
                if (mat[r][fw2] & fbit2) cand[pivot_col_for_row[r]] ^= 1;
            }
            double c_val = ml_cost(cand);
            if (c_val < best_cost) {
                best_cost = c_val;
                best_sol = cand;
            }
        }
    }

    // Map best ordered solution back to original qubit indices
    for (int col = 0; col < n; ++col) {
        out_corr[order[col]] = best_sol[col];
    }
}

}  // namespace

QV_API int32_t qv_qldpc_bposd_monte_carlo(
    int32_t num_checks,
    int32_t num_vars,
    int32_t num_logical,
    const uint8_t* h_mat,
    const uint8_t* l_mat,
    double p_error,
    int32_t max_bp_iters,
    int32_t enable_osd,
    int32_t num_trials,
    uint64_t seed,
    int32_t* out_logical_block_failures,
    int32_t* out_decoded_trials,       // trials with a non-zero syndrome; the others need no decoder
    int32_t* out_bp_converged_count,   // of those, how many belief propagation solved alone
    double* out_avg_decode_us          // per decoded trial
) {
    if (!h_mat || !l_mat || !out_logical_block_failures || !out_decoded_trials || !out_bp_converged_count ||
        !out_avg_decode_us || num_checks < 1 || num_checks > 1000 || num_vars < 1 || num_vars > 300 ||
        num_logical < 1 || num_logical > num_vars || max_bp_iters < 1 || max_bp_iters > 10000 || num_trials < 1 ||
        !qv::prob_ok(p_error)) {
        return QV_ERR_ARG;
    }

    SparseParityCode code;
    code.build(num_checks, num_vars, num_logical, h_mat, l_mat);

    const double p_cl = std::clamp(p_error, 1e-6, 0.45);
    const double chan_llr = std::log((1.0 - p_cl) / p_cl);
    const double alpha = 0.80;  // min-sum scaling factor

    int32_t block_fails = 0;
    int32_t decoded = 0;
    int32_t bp_ok_cnt = 0;
    double total_decode_us = 0.0;

    QV_OMP(omp parallel reduction(+:block_fails,decoded,bp_ok_cnt,total_decode_us))
    {
        std::vector<uint8_t> err(num_vars, uint8_t{0});
        std::vector<uint8_t> syn(num_checks, uint8_t{0});
        std::vector<uint8_t> corr(num_vars, uint8_t{0});
        std::vector<double> q_v2c(code.num_edges, 0.0);
        std::vector<double> r_c2v(code.num_edges, 0.0);
        std::vector<double> post_llr(num_vars, 0.0);

        QV_OMP(omp for schedule(dynamic, 32))
        for (int trial = 0; trial < num_trials; ++trial) {
            auto rng = qv::SplitMix64::for_trial(seed, static_cast<uint64_t>(trial));

            bool any_err = false;
            for (int v = 0; v < num_vars; ++v) {
                uint8_t bit = (rng.next_double() < p_error) ? uint8_t{1} : uint8_t{0};
                err[v] = bit;
                if (bit) any_err = true;
            }
            if (!any_err) continue;

            bool any_syn = false;
            for (int c = 0; c < num_checks; ++c) {
                uint8_t par = 0;
                for (int v : code.check_adj[c]) par ^= err[v];
                syn[c] = par;
                if (par) any_syn = true;
            }

            const auto t0 = std::chrono::steady_clock::now();
            if (!any_syn) {
                std::fill(corr.begin(), corr.end(), uint8_t{0});
            } else {
                ++decoded;
                std::fill(q_v2c.begin(), q_v2c.end(), chan_llr);
                std::fill(r_c2v.begin(), r_c2v.end(), 0.0);

                bool converged = false;
                for (int it = 0; it < max_bp_iters; ++it) {
                    // Check-to-variable messages: product of signs, minimum of magnitudes.
                    for (int c = 0; c < num_checks; ++c) {
                        const auto& eids = code.check_edge_ids[c];
                        const int deg = static_cast<int>(eids.size());
                        int prod_sign = syn[c] ? -1 : 1;
                        double min1 = 1e18, min2 = 1e18;
                        int min1_idx = -1;

                        for (int idx = 0; idx < deg; ++idx) {
                            double val = q_v2c[eids[idx]];
                            if (val < 0.0) prod_sign = -prod_sign;
                            double mag = std::abs(val);
                            if (mag < min1) {
                                min2 = min1;
                                min1 = mag;
                                min1_idx = idx;
                            } else if (mag < min2) {
                                min2 = mag;
                            }
                        }

                        for (int idx = 0; idx < deg; ++idx) {
                            double val = q_v2c[eids[idx]];
                            int sgn = prod_sign * (val < 0.0 ? -1 : 1);
                            double mval = (idx == min1_idx) ? min2 : min1;
                            r_c2v[eids[idx]] = alpha * static_cast<double>(sgn) * mval;
                        }
                    }

                    // Variable-to-check messages and the hard decision.
                    for (int v = 0; v < num_vars; ++v) {
                        const auto& eids = code.var_edge_ids[v];
                        double total = chan_llr;
                        for (int eid : eids) total += r_c2v[eid];
                        post_llr[v] = total;
                        corr[v] = (total < 0.0) ? uint8_t{1} : uint8_t{0};
                        for (int eid : eids) {
                            q_v2c[eid] = std::clamp(total - r_c2v[eid], -40.0, 40.0);
                        }
                    }

                    if (code.check_syndrome(corr, syn)) {
                        converged = true;
                        break;
                    }
                }

                if (converged) {
                    ++bp_ok_cnt;
                } else if (enable_osd) {
                    solve_osd_cs(code, syn, post_llr, corr);
                }
            }
            const auto t1 = std::chrono::steady_clock::now();
            total_decode_us += std::chrono::duration<double, std::micro>(t1 - t0).count();

            // A correction that misses the syndrome (BP alone may do that) is a failure of its own.
            bool log_err = !code.check_syndrome(corr, syn);
            for (int l = 0; l < num_logical; ++l) {
                uint8_t par = 0;
                const uint8_t* l_row = &code.l_dense[static_cast<size_t>(l) * num_vars];
                for (int v = 0; v < num_vars; ++v) {
                    if (l_row[v]) par ^= static_cast<uint8_t>(err[v] ^ corr[v]);
                }
                if (par) {
                    log_err = true;
                    break;
                }
            }
            if (log_err) ++block_fails;
        }
    }

    *out_logical_block_failures = block_fails;
    *out_decoded_trials = decoded;
    *out_bp_converged_count = bp_ok_cnt;
    *out_avg_decode_us = decoded > 0 ? total_decode_us / decoded : 0.0;
    return QV_OK;
}
