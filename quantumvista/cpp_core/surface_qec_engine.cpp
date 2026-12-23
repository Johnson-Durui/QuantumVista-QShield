// Rotated surface code under independent X errors with perfect syndrome
// measurement ("code capacity"): Monte Carlo of two decoders on the same errors.
//
//   1. Minimum-weight perfect matching, exact (qv_matching.h).
//   2. Union-Find (Delfosse and Nickerson, 2021): half-edge cluster growth, then peeling.
//
// A trial fails when the error times the correction flips the logical operator.
// The file also exports the matching decoder itself, for given detection events.

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <numeric>
#include <tuple>
#include <vector>

#include "qv_common.h"
#include "qv_matching.h"

namespace {

void decode_union_find(const qv::MatchingGraph& g, const std::vector<qv::Defect>& defects, std::vector<uint8_t>& corr) {
    const int n_nodes = g.n_nodes, num_stabs = g.num_stabs, num_data = g.num_data, boundary_node = g.boundary_node;
    const auto& adj = g.adj;
    std::fill(corr.begin(), corr.end(), uint8_t{0});
    if (defects.empty()) return;

    // Disjoint-set union over nodes 0..n_nodes-1
    std::vector<int> parent(n_nodes);
    std::vector<uint8_t> parity(n_nodes, 0);
    std::vector<uint8_t> touches_b(n_nodes, 0);
    std::vector<uint8_t> in_cluster(n_nodes, 0);
    std::vector<uint8_t> erased_edge(num_data, 0);
    std::iota(parent.begin(), parent.end(), 0);
    touches_b[boundary_node] = 1;

    auto find_root = [&](int x) {
        int r = x;
        while (parent[r] != r) r = parent[r];
        while (parent[x] != r) {
            int p = parent[x];
            parent[x] = r;
            x = p;
        }
        return r;
    };

    auto unite = [&](int a, int b) {
        int ra = find_root(a);
        int rb = find_root(b);
        if (ra == rb) return;
        parent[rb] = ra;
        parity[ra] ^= parity[rb];
        touches_b[ra] |= touches_b[rb];
    };

    std::vector<uint8_t> is_defect(n_nodes, 0);
    for (const auto& df : defects) {
        parity[df.s] = 1;
        in_cluster[df.s] = 1;
        is_defect[df.s] = 1;
    }

    // Half-edge growth array: 0 = untouched, 1 = half-grown, 2 = full edge fused
    std::vector<uint8_t> edge_state(num_data, 0);
    std::vector<int> frontier;
    frontier.reserve(n_nodes);

    for (int round = 0; round < n_nodes * 2; ++round) {
        frontier.clear();
        bool any_odd = false;
        for (int u = 0; u < num_stabs; ++u) {
            if (in_cluster[u]) {
                int r = find_root(u);
                if (parity[r] == 1 && !touches_b[r]) {
                    any_odd = true;
                    frontier.push_back(u);
                }
            }
        }
        if (!any_odd) break;

        // Every odd cluster grows its edges by half an edge per step, so two neighbouring
        // odd clusters meet after one step and one alone needs two.
        std::vector<std::tuple<int, int, int>> newly_fused;
        for (int u : frontier) {
            for (const auto& [v, dq] : adj[u]) {
                if (edge_state[dq] < 2) {
                    edge_state[dq] += 1;
                    if (edge_state[dq] == 2) {
                        newly_fused.push_back({u, v, dq});
                    }
                }
            }
        }
        for (const auto& [u, v, dq] : newly_fused) {
            erased_edge[dq] = 1;
            in_cluster[u] = 1;
            in_cluster[v] = 1;
            unite(u, v);
        }
    }

    // Spanning-forest peeling on erased edges (BFS tree rooted at boundary or arbitrary node)
    std::vector<uint8_t> visited(n_nodes, 0);
    std::vector<int> tree_parent(n_nodes, -1);
    std::vector<int> parent_dq(n_nodes, -1);
    std::vector<int> order;
    order.reserve(n_nodes);

    // Root the boundary's component at the boundary, so leftover parity ends there.
    std::vector<int> roots_try;
    roots_try.push_back(boundary_node);
    for (int u = 0; u < num_stabs; ++u) {
        if (in_cluster[u]) roots_try.push_back(u);
    }

    std::vector<int> bfs_q;
    bfs_q.reserve(n_nodes);
    for (int root : roots_try) {
        if (visited[root]) continue;
        // Check if root has any erased edge
        bool has_e = false;
        for (const auto& [v, dq] : adj[root]) {
            if (erased_edge[dq]) { has_e = true; break; }
        }
        if (!has_e) continue;

        order.clear();
        bfs_q.clear();
        visited[root] = 1;
        bfs_q.push_back(root);
        for (size_t head = 0; head < bfs_q.size(); ++head) {
            int u = bfs_q[head];
            order.push_back(u);
            for (const auto& [v, dq] : adj[u]) {
                if (erased_edge[dq] && !visited[v]) {
                    visited[v] = 1;
                    tree_parent[v] = u;
                    parent_dq[v] = dq;
                    bfs_q.push_back(v);
                }
            }
        }
        // Peel leaves bottom-up
        std::vector<uint8_t> syn_local = is_defect;
        for (int idx = static_cast<int>(order.size()) - 1; idx >= 1; --idx) {
            int u = order[idx];
            if (syn_local[u]) {
                int p = tree_parent[u];
                int dq = parent_dq[u];
                corr[dq] ^= 1;
                syn_local[u] = 0;
                if (p != boundary_node) syn_local[p] ^= 1;
            }
        }
    }
}

}  // namespace

// hz_mat: num_z_stabs x num_data parity-check matrix, at most two ones per column.
// logical_z: the logical operator whose parity X errors flip, [num_data].
// p_error: probability of an X error on each qubit.
QV_API int32_t qv_surface_code_monte_carlo(
    int32_t num_data,
    int32_t num_z_stabs,
    const uint8_t* hz_mat,
    const uint8_t* logical_z,
    double p_error,
    int32_t num_trials,
    uint64_t seed,
    int32_t* out_mwpm_fails,
    int32_t* out_uf_fails,
    double* out_mwpm_avg_us,
    double* out_uf_avg_us
) {
    if (!hz_mat || !logical_z || !out_mwpm_fails || !out_uf_fails || !out_mwpm_avg_us || !out_uf_avg_us ||
        num_data < 1 || num_data > 2000 || num_z_stabs < 1 || num_z_stabs > 1000 || num_trials < 1 ||
        !qv::prob_ok(p_error)) {
        return QV_ERR_ARG;
    }
    qv::MatchingGraph g;
    if (!g.build(num_data, num_z_stabs, hz_mat, logical_z)) return QV_ERR_ARG;

    int32_t mwpm_fails = 0;
    int32_t uf_fails = 0;
    double mwpm_us_sum = 0.0;
    double uf_us_sum = 0.0;

    QV_OMP(omp parallel reduction(+:mwpm_fails,uf_fails,mwpm_us_sum,uf_us_sum))
    {
        std::vector<uint8_t> x_err(num_data);
        std::vector<uint8_t> corr_u(num_data);
        std::vector<qv::Defect> defects;
        defects.reserve(num_z_stabs);
        qv::Matcher matcher;

        QV_OMP(omp for schedule(dynamic, 32))
        for (int32_t tr = 0; tr < num_trials; ++tr) {
            auto rng = qv::SplitMix64::for_trial(seed, static_cast<uint64_t>(tr));
            uint8_t err_par = 0;
            for (int q = 0; q < num_data; ++q) {
                x_err[q] = (rng.next_double() < p_error) ? uint8_t{1} : uint8_t{0};
                err_par ^= static_cast<uint8_t>(x_err[q] & g.logical_op[q]);
            }
            defects.clear();
            for (int s = 0; s < num_z_stabs; ++s) {
                uint8_t parity = 0;
                for (int q : g.stab_to_data[s]) parity ^= x_err[q];
                if (parity) defects.push_back({0, s});
            }

            const auto t0 = std::chrono::steady_clock::now();
            const uint8_t par_m = matcher.match(g, defects, 1.0, 1.0).parity;
            const auto t1 = std::chrono::steady_clock::now();
            decode_union_find(g, defects, corr_u);
            const auto t2 = std::chrono::steady_clock::now();
            mwpm_us_sum += std::chrono::duration<double, std::micro>(t1 - t0).count();
            uf_us_sum += std::chrono::duration<double, std::micro>(t2 - t1).count();

            uint8_t par_u = 0;
            for (int q = 0; q < num_data; ++q) par_u ^= static_cast<uint8_t>(corr_u[q] & g.logical_op[q]);
            if (err_par ^ par_m) ++mwpm_fails;
            if (err_par ^ par_u) ++uf_fails;
        }
    }

    *out_mwpm_fails = mwpm_fails;
    *out_uf_fails = uf_fails;
    *out_mwpm_avg_us = mwpm_us_sum / static_cast<double>(num_trials);
    *out_uf_avg_us = uf_us_sum / static_cast<double>(num_trials);
    return QV_OK;
}

// Decode given detection events. events[shot][layer][check] is 1 where the outcome of a check
// changed between two rounds; `layers` = 1 is a single perfect round. A chain of x qubits and
// y repeated wrong measurements weighs w_space * x + w_time * y.
// For each shot: the weight of the best correction and whether it flips the logical operator.
QV_API int32_t qv_mwpm_decode(
    int32_t num_data,
    int32_t num_z_stabs,
    const uint8_t* hz_mat,
    const uint8_t* logical_z,
    int32_t layers,
    double w_space,
    double w_time,
    const uint8_t* events,       // [num_shots * layers * num_z_stabs]
    int32_t num_shots,
    double* out_weight,          // [num_shots]
    uint8_t* out_logical_flip    // [num_shots]
) {
    if (!hz_mat || !logical_z || !events || !out_weight || !out_logical_flip ||
        num_data < 1 || num_data > 2000 || num_z_stabs < 1 || num_z_stabs > 1000 ||
        layers < 1 || layers > 1000 || num_shots < 1 ||
        !qv::prob_ok(w_space, 0.0, 1000.0) || !qv::prob_ok(w_time, 0.0, 1000.0)) {
        return QV_ERR_ARG;
    }
    qv::MatchingGraph g;
    if (!g.build(num_data, num_z_stabs, hz_mat, logical_z)) return QV_ERR_ARG;
    const size_t per_shot = static_cast<size_t>(layers) * num_z_stabs;

    QV_OMP(omp parallel)
    {
        std::vector<qv::Defect> defects;
        qv::Matcher matcher;
        QV_OMP(omp for schedule(dynamic, 32))
        for (int32_t shot = 0; shot < num_shots; ++shot) {
            const uint8_t* ev = events + per_shot * shot;
            defects.clear();
            for (int t = 0; t < layers; ++t)
                for (int s = 0; s < num_z_stabs; ++s)
                    if (ev[static_cast<size_t>(t) * num_z_stabs + s]) defects.push_back({t, s});
            const qv::MatchResult r = matcher.match(g, defects, w_space, w_time);
            out_weight[shot] = r.weight;
            out_logical_flip[shot] = r.parity;
        }
    }
    return QV_OK;
}

// Minimum-cost perfect matching of a complete graph on n (even, 2..512) vertices with
// non-negative integer costs up to 2^40. out_partner[i] is the vertex paired with i.
QV_API int32_t qv_min_cost_perfect_matching(
    int32_t n,
    const int64_t* cost,      // [n * n], symmetric; the diagonal is ignored
    int32_t* out_partner,     // [n]
    int64_t* out_total_cost   // [1]
) {
    if (!cost || !out_partner || !out_total_cost || n < 2 || n > 512 || (n & 1)) return QV_ERR_ARG;
    const size_t nn = static_cast<size_t>(n);
    std::vector<int64_t> c(nn * nn, 0);
    for (size_t i = 0; i < nn; ++i)
        for (size_t j = 0; j < nn; ++j) {
            if (i == j) continue;
            const int64_t v = cost[i * nn + j];
            if (v < 0 || v > (int64_t{1} << 40) || v != cost[j * nn + i]) return QV_ERR_ARG;
            c[i * nn + j] = v;
        }
    qv::Blossom solver;
    std::vector<int> partner;
    const int64_t total = solver.min_cost_perfect(n, c, partner);
    if (total < 0) return QV_ERR_NUMERIC;
    for (int i = 0; i < n; ++i) out_partner[i] = partner[i];
    *out_total_cost = total;
    return QV_OK;
}
