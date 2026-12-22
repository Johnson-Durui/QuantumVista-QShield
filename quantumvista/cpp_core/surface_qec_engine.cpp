// QuantumVista Cloud v4.1 — C++20 OpenMP High-Throughput Rotated Surface Code QEC Engine
// Supports arbitrary odd distances d = 3, 5, 7, 9, 11 with BOTH:
//   1. Exact Bitmask DP MWPM (k <= 16) + Fast 2-Opt Greedy Matcher (k > 16)
//   2. Near-Linear-Time Delfosse-Nickerson Union-Find Cluster Growth & Peeling Decoder
// Parallelized across all CPU cores with per-thread SplitMix64/Xoshiro256** PRNG!

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <numeric>
#include <queue>
#include <utility>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

#if defined(_WIN32)
#define QV_API extern "C" __declspec(dllexport)
#else
#define QV_API extern "C" __attribute__((visibility("default")))
#endif

namespace {

struct SplitMix64 {
    uint64_t state;
    explicit SplitMix64(uint64_t s) : state(s) {}
    inline uint64_t next_u64() {
        uint64_t z = (state += 0x9e3779b97f4a7c15ULL);
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
        return z ^ (z >> 31);
    }
    inline double next_double() {
        return static_cast<double>(next_u64() >> 11) * (1.0 / 9007199254740992.0);
    }
};

struct QecGraph {
    int num_data = 0;
    int num_stabs = 0;
    int boundary_node = 0; // = num_stabs
    int n_nodes = 0;       // = num_stabs + 1
    std::vector<std::vector<int>> stab_to_data;
    std::vector<std::vector<std::pair<int, int>>> adj; // node -> [(neighbor, data_qubit)]
    std::vector<int> dist;                             // n_nodes * n_nodes
    std::vector<int> next_hop;                         // n_nodes * n_nodes (for path reconstruction)
    std::vector<int> next_edge_q;                      // n_nodes * n_nodes (data qubit along hop)
    std::vector<uint8_t> logical_op;                   // len num_data

    void build(
        int nd,
        int ns,
        const uint8_t* h_mat,      // ns x nd row-major
        const uint8_t* log_op_in   // len nd
    ) {
        num_data = nd;
        num_stabs = ns;
        boundary_node = ns;
        n_nodes = ns + 1;
        logical_op.assign(log_op_in, log_op_in + nd);

        stab_to_data.assign(ns, {});
        adj.assign(n_nodes, {});

        for (int s = 0; s < ns; ++s) {
            for (int q = 0; q < nd; ++q) {
                if (h_mat[s * nd + q]) {
                    stab_to_data[s].push_back(q);
                }
            }
        }

        // Each data qubit connects either 2 stabilizers or 1 stabilizer + boundary
        for (int q = 0; q < nd; ++q) {
            int s0 = -1, s1 = -1;
            for (int s = 0; s < ns; ++s) {
                if (h_mat[s * nd + q]) {
                    if (s0 == -1) s0 = s;
                    else { s1 = s; break; }
                }
            }
            if (s0 != -1) {
                int u = s0;
                int v = (s1 != -1) ? s1 : boundary_node;
                adj[u].push_back({v, q});
                adj[v].push_back({u, q});
            }
        }

        // All-pairs shortest paths via BFS from every node
        const int INF = 1000000;
        dist.assign(n_nodes * n_nodes, INF);
        next_hop.assign(n_nodes * n_nodes, -1);
        next_edge_q.assign(n_nodes * n_nodes, -1);

        std::vector<int> q_buf(n_nodes);
        for (int src = 0; src < n_nodes; ++src) {
            int* d_row = &dist[src * n_nodes];
            int* nh_row = &next_hop[src * n_nodes];
            int* ne_row = &next_edge_q[src * n_nodes];
            d_row[src] = 0;
            int head = 0, tail = 0;
            q_buf[tail++] = src;
            // BFS backward from dst=src so next_hop[v][src] points one step from v toward src!
            while (head < tail) {
                int u = q_buf[head++];
                for (const auto& [v, dq] : adj[u]) {
                    if (d_row[v] > d_row[u] + 1) {
                        d_row[v] = d_row[u] + 1;
                        // To go from v -> src, first step is v -> u via dq
                        next_hop[v * n_nodes + src] = u;
                        next_edge_q[v * n_nodes + src] = dq;
                        q_buf[tail++] = v;
                    }
                }
            }
            (void)nh_row;
            (void)ne_row;
        }
    }

    inline void toggle_shortest_path(int u, int v, std::vector<uint8_t>& corr) const {
        int cur = u;
        int guard = 0;
        while (cur != v && cur >= 0 && guard++ <= n_nodes) {
            int dq = next_edge_q[cur * n_nodes + v];
            int nxt = next_hop[cur * n_nodes + v];
            if (dq < 0 || nxt < 0) break;
            corr[dq] ^= 1;
            cur = nxt;
        }
    }

    void decode_mwpm(const std::vector<int>& defects, std::vector<uint8_t>& corr) const {
        std::fill(corr.begin(), corr.end(), uint8_t{0});
        const int k = static_cast<int>(defects.size());
        if (k == 0) return;

        if (k <= 16) {
            const size_t n_states = size_t{1} << k;
            const int full = static_cast<int>(n_states - 1);
            const int INF = 10000000;
            std::vector<int> dp(n_states, INF);
            std::vector<int16_t> ch_i(n_states, -1);
            std::vector<int16_t> ch_j(n_states, -1);
            dp[0] = 0;

            int b_cost[16];
            int p_cost[16][16];
            for (int i = 0; i < k; ++i) {
                b_cost[i] = dist[defects[i] * n_nodes + boundary_node];
                for (int j = 0; j < k; ++j) {
                    p_cost[i][j] = dist[defects[i] * n_nodes + defects[j]];
                }
            }

            for (int mask = 1; mask <= full; ++mask) {
                int lsb = mask & -mask;
                int i = 0;
                int tmp = lsb;
                while (tmp > 1) { tmp >>= 1; ++i; }
                int rem = mask ^ lsb;
                int best = dp[rem] + b_cost[i];
                int best_j = -1;

                int sub = rem;
                while (sub) {
                    int bj = sub & -sub;
                    int j = 0;
                    int t2 = bj;
                    while (t2 > 1) { t2 >>= 1; ++j; }
                    sub ^= bj;
                    int cand = dp[rem ^ bj] + p_cost[i][j];
                    if (cand < best) {
                        best = cand;
                        best_j = j;
                    }
                }
                dp[mask] = best;
                ch_i[mask] = static_cast<int16_t>(i);
                ch_j[mask] = static_cast<int16_t>(best_j);
            }

            int cur = full;
            while (cur) {
                int i = ch_i[cur];
                int j = ch_j[cur];
                if (j == -1) {
                    toggle_shortest_path(defects[i], boundary_node, corr);
                    cur ^= (1 << i);
                } else {
                    toggle_shortest_path(defects[i], defects[j], corr);
                    cur ^= (1 << i) | (1 << j);
                }
            }
            return;
        }

        // Fast Greedy + 2-Opt refinement for large defect bursts (k > 16)
        struct Cand { int w; int i; int j; };
        std::vector<Cand> cands;
        cands.reserve(k * (k + 1) / 2);
        for (int i = 0; i < k; ++i) {
            cands.push_back({dist[defects[i] * n_nodes + boundary_node], i, -1});
            for (int j = i + 1; j < k; ++j) {
                cands.push_back({dist[defects[i] * n_nodes + defects[j]], i, j});
            }
        }
        std::sort(cands.begin(), cands.end(), [](const Cand& a, const Cand& b) { return a.w < b.w; });
        std::vector<int> partner(k, -2);  // -1 = boundary, >=0 = paired defect index
        for (const auto& c : cands) {
            if (partner[c.i] != -2) continue;
            if (c.j == -1) {
                partner[c.i] = -1;
            } else if (partner[c.j] == -2) {
                partner[c.i] = c.j;
                partner[c.j] = c.i;
            }
        }
        auto edge_w = [&](int u, int v) -> int {
            return (v == -1) ? dist[defects[u] * n_nodes + boundary_node]
                             : dist[defects[u] * n_nodes + defects[v]];
        };
        // 2-opt pairwise swap improvement until local minimum
        bool improved = true;
        for (int pass = 0; pass < 6 && improved; ++pass) {
            improved = false;
            for (int a = 0; a < k; ++a) {
                int b = partner[a];
                if (b != -1 && b < a) continue;
                int wab = edge_w(a, b);
                for (int c = a + 1; c < k; ++c) {
                    if (c == b) continue;
                    int d = partner[c];
                    if (d == a || (d != -1 && d < c)) continue;
                    int cur_cost = wab + edge_w(c, d);
                    // Option 1: (a, c) + (b, d)
                    int opt1 = edge_w(a, c) + ((b == -1 && d == -1) ? 0 : (b == -1 ? edge_w(d, -1) : (d == -1 ? edge_w(b, -1) : edge_w(b, d))));
                    // Option 2: (a, d) + (b, c)
                    int opt2 = ((d == -1) ? edge_w(a, -1) : edge_w(a, d)) + ((b == -1) ? edge_w(c, -1) : edge_w(b, c));
                    if (opt1 < cur_cost && opt1 <= opt2) {
                        partner[a] = c; partner[c] = a;
                        if (b != -1 && d != -1) { partner[b] = d; partner[d] = b; }
                        else if (b != -1) { partner[b] = -1; }
                        else if (d != -1) { partner[d] = -1; }
                        b = partner[a]; wab = edge_w(a, b);
                        improved = true;
                    } else if (opt2 < cur_cost) {
                        if (d != -1) { partner[a] = d; partner[d] = a; } else { partner[a] = -1; }
                        if (b != -1) { partner[b] = c; partner[c] = b; } else { partner[c] = -1; }
                        b = partner[a]; wab = edge_w(a, b);
                        improved = true;
                    }
                }
            }
        }
        for (int a = 0; a < k; ++a) {
            int b = partner[a];
            if (b == -1) {
                toggle_shortest_path(defects[a], boundary_node, corr);
            } else if (b > a) {
                toggle_shortest_path(defects[a], defects[b], corr);
            }
        }
    }

    void decode_union_find(const std::vector<int>& defects, std::vector<uint8_t>& corr) const {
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
        for (int d : defects) {
            parity[d] = 1;
            in_cluster[d] = 1;
            is_defect[d] = 1;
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

            // Exact Delfosse-Nickerson half-edge growth:
            // Two adjacent odd clusters fuse in 1 half-step (0.5 + 0.5 = 1.0),
            // whereas a single odd cluster reaches the boundary or an even neighbor in 2 half-steps!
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

        // Root boundary component first so dangling odd defects peel cleanly to boundary!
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
};

} // namespace

QV_API int32_t qv_surface_code_monte_carlo(
    int32_t num_data,
    int32_t num_z_stabs,
    const uint8_t* hz_mat,      // num_z_stabs x num_data
    const uint8_t* logical_z,   // len num_data (checks X logical error: dot(err^corr, logical_z) % 2)
    double p_error,
    int32_t num_trials,
    uint64_t seed,
    int32_t* out_mwpm_fails,
    int32_t* out_uf_fails,
    double* out_mwpm_avg_us,
    double* out_uf_avg_us
) {
    if (num_data <= 0 || num_z_stabs <= 0 || !hz_mat || !logical_z || num_trials <= 0) return -1;
    QecGraph g;
    g.build(num_data, num_z_stabs, hz_mat, logical_z);

    int32_t mwpm_fails = 0;
    int32_t uf_fails = 0;
    double mwpm_us_sum = 0.0;
    double uf_us_sum = 0.0;

    #pragma omp parallel reduction(+:mwpm_fails,uf_fails,mwpm_us_sum,uf_us_sum)
    {
        std::vector<uint8_t> x_err(num_data);
        std::vector<uint8_t> corr_m(num_data);
        std::vector<uint8_t> corr_u(num_data);
        std::vector<int> defects;
        defects.reserve(num_z_stabs);

        #pragma omp for schedule(dynamic, 32)
        for (int32_t tr = 0; tr < num_trials; ++tr) {
            SplitMix64 rng(seed ^ (0x9e3779b97f4a7c15ULL * static_cast<uint64_t>(tr + 1)));
            for (int q = 0; q < num_data; ++q) {
                x_err[q] = (rng.next_double() < p_error) ? 1 : 0;
            }
            defects.clear();
            for (int s = 0; s < num_z_stabs; ++s) {
                uint8_t parity = 0;
                for (int q : g.stab_to_data[s]) parity ^= x_err[q];
                if (parity) defects.push_back(s);
            }

            auto t0 = std::chrono::steady_clock::now();
            g.decode_mwpm(defects, corr_m);
            auto t1 = std::chrono::steady_clock::now();
            g.decode_union_find(defects, corr_u);
            auto t2 = std::chrono::steady_clock::now();

            mwpm_us_sum += std::chrono::duration<double, std::micro>(t1 - t0).count();
            uf_us_sum += std::chrono::duration<double, std::micro>(t2 - t1).count();

            uint8_t log_m = 0, log_u = 0;
            for (int q = 0; q < num_data; ++q) {
                if (g.logical_op[q]) {
                    log_m ^= (x_err[q] ^ corr_m[q]);
                    log_u ^= (x_err[q] ^ corr_u[q]);
                }
            }
            if (log_m) ++mwpm_fails;
            if (log_u) ++uf_fails;
        }
    }

    if (out_mwpm_fails) *out_mwpm_fails = mwpm_fails;
    if (out_uf_fails) *out_uf_fails = uf_fails;
    if (out_mwpm_avg_us) *out_mwpm_avg_us = mwpm_us_sum / static_cast<double>(num_trials);
    if (out_uf_avg_us) *out_uf_avg_us = uf_us_sum / static_cast<double>(num_trials);
    return 0;
}
