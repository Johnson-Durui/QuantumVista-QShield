// Exact minimum-weight perfect matching and the decoding graph of a code whose
// qubits each touch at most two checks (surface codes under X or Z errors).
//
// * MatchingGraph: checks are nodes, qubits are edges; a qubit in only one check
//   is an edge to the boundary node. Distances count qubits.
// * Blossom: Edmonds' blossom algorithm with dual variables, O(n^3), integer
//   weights. It is exact for every number of defects.
// * match_defects: pairs defects (or sends them to the boundary) at least total
//   weight and returns the parity of the chosen correction on the logical operator.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <deque>
#include <limits>
#include <utility>
#include <vector>

#include "qv_common.h"

namespace qv {

struct MatchingGraph {
    int num_data = 0;
    int num_stabs = 0;
    int boundary_node = 0;  // = num_stabs
    int n_nodes = 0;        // = num_stabs + 1
    std::vector<std::vector<int>> stab_to_data;
    std::vector<std::vector<std::pair<int, int>>> adj;  // node -> (neighbour, qubit)
    std::vector<int> dist;                              // [n_nodes * n_nodes], in qubits
    std::vector<uint8_t> path_parity;                   // [n_nodes * n_nodes], logical parity of a shortest path
    std::vector<uint8_t> logical_op;                    // [num_data]

    size_t at(int u, int v) const { return static_cast<size_t>(u) * n_nodes + v; }

    // False when a qubit is in more than two checks: such errors are not edges of a graph.
    bool build(int nd, int ns, const uint8_t* h_mat, const uint8_t* log_op) {
        num_data = nd;
        num_stabs = ns;
        boundary_node = ns;
        n_nodes = ns + 1;
        logical_op.resize(nd);
        for (int q = 0; q < nd; ++q) logical_op[q] = log_op[q] ? uint8_t{1} : uint8_t{0};
        stab_to_data.assign(ns, {});
        adj.assign(n_nodes, {});
        for (int q = 0; q < nd; ++q) {
            int ends[2] = {boundary_node, boundary_node};
            int count = 0;
            for (int s = 0; s < ns; ++s) {
                if (!h_mat[static_cast<size_t>(s) * nd + q]) continue;
                if (count == 2) return false;
                ends[count++] = s;
                stab_to_data[s].push_back(q);
            }
            if (count > 0) {
                adj[ends[0]].push_back({ends[1], q});
                adj[ends[1]].push_back({ends[0], q});
            }
        }
        // Breadth-first search from every node; the parity is carried along the search tree.
        constexpr int kUnreachable = 1000000;
        dist.assign(at(n_nodes, 0), kUnreachable);
        path_parity.assign(at(n_nodes, 0), uint8_t{0});
        std::vector<int> queue(n_nodes);
        for (int src = 0; src < n_nodes; ++src) {
            int head = 0, tail = 0;
            dist[at(src, src)] = 0;
            queue[tail++] = src;
            while (head < tail) {
                const int u = queue[head++];
                for (const auto& [v, dq] : adj[u]) {
                    if (dist[at(src, v)] != kUnreachable) continue;
                    dist[at(src, v)] = dist[at(src, u)] + 1;
                    path_parity[at(src, v)] = static_cast<uint8_t>(path_parity[at(src, u)] ^ logical_op[dq]);
                    queue[tail++] = v;
                }
            }
        }
        return true;
    }
};

// Maximum-weight matching in a general graph (Edmonds; Galil's primal-dual O(n^3) form).
// Vertices are 1..n; ids above n are contracted odd cycles ("blossoms"); 0 means "none".
class Blossom {
public:
    // Minimum-cost perfect matching of n (even) vertices; cost is a symmetric n x n matrix
    // of non-negative integers. partner[i] is the vertex matched with i (0-based).
    // Returns the total cost, or -1 if no perfect matching was found (cannot happen on a complete graph).
    int64_t min_cost_perfect(int n_in, const std::vector<int64_t>& cost, std::vector<int>& partner) {
        n = n_in;
        partner.assign(n, -1);
        if (n == 0) return 0;
        cap = 2 * n + 1;
        g.assign(static_cast<size_t>(cap) * cap, Edge{});
        flower_from.assign(static_cast<size_t>(cap) * cap, 0);
        lab.assign(cap, 0);
        match.assign(cap, 0);
        slack.assign(cap, 0);
        st.assign(cap, 0);
        pa.assign(cap, 0);
        S.assign(cap, 0);
        vis.assign(cap, 0);
        flower.assign(cap, {});
        stamp = 0;

        int64_t cmax = 0;
        for (int64_t c : cost) cmax = std::max(cmax, c);
        // With weight big - cost and big > (n / 2) * cmax every maximum-weight matching is perfect.
        const int64_t big = cmax * n + 1;
        int64_t w_max = 0;
        for (int u = 1; u <= n; ++u)
            for (int v = 1; v <= n; ++v) {
                const int64_t w = (u == v) ? 0 : big - cost[static_cast<size_t>(u - 1) * n + (v - 1)];
                E(u, v) = Edge{u, v, w};
                w_max = std::max(w_max, w);
            }
        n_x = n;
        for (int u = 1; u <= n; ++u) {
            st[u] = u;
            lab[u] = w_max;
            FF(u, u) = u;
        }
        while (augment_once()) {}

        int64_t total = 0;
        for (int u = 1; u <= n; ++u) {
            if (match[u] == 0) return -1;
            partner[u - 1] = match[u] - 1;
            if (match[u] < u) total += cost[static_cast<size_t>(u - 1) * n + (match[u] - 1)];
        }
        return total;
    }

private:
    struct Edge { int u = 0, v = 0; int64_t w = 0; };
    int n = 0, n_x = 0, cap = 0, stamp = 0;
    std::vector<Edge> g;
    std::vector<int> flower_from, match, slack, st, pa, S, vis;
    std::vector<int64_t> lab;
    std::vector<std::vector<int>> flower;
    std::deque<int> queue;

    Edge& E(int u, int v) { return g[static_cast<size_t>(u) * cap + v]; }
    int& FF(int b, int x) { return flower_from[static_cast<size_t>(b) * cap + x]; }

    // Reduced cost of an edge between original vertices (zero on tight edges).
    int64_t delta(const Edge& e) { return lab[e.u] + lab[e.v] - E(e.u, e.v).w * 2; }

    void update_slack(int u, int x) {
        if (!slack[x] || delta(E(u, x)) < delta(E(slack[x], x))) slack[x] = u;
    }
    void set_slack(int x) {
        slack[x] = 0;
        for (int u = 1; u <= n; ++u)
            if (E(u, x).w > 0 && st[u] != x && S[st[u]] == 0) update_slack(u, x);
    }
    void push(int x) {
        if (x <= n) { queue.push_back(x); return; }
        for (int y : flower[x]) push(y);
    }
    void set_st(int x, int b) {
        st[x] = b;
        if (x > n) for (int y : flower[x]) set_st(y, b);
    }
    // Position of sub-blossom xr in b, with b's cycle turned so that the position is even.
    int position(int b, int xr) {
        auto& f = flower[b];
        const int pr = static_cast<int>(std::find(f.begin(), f.end(), xr) - f.begin());
        if (pr % 2 == 0) return pr;
        std::reverse(f.begin() + 1, f.end());
        return static_cast<int>(f.size()) - pr;
    }
    void set_match(int u, int v) {
        match[u] = E(u, v).v;
        if (u <= n) return;
        const Edge e = E(u, v);
        const int xr = FF(u, e.u);
        const int pr = position(u, xr);
        for (int i = 0; i < pr; ++i) set_match(flower[u][i], flower[u][i ^ 1]);
        set_match(xr, v);
        std::rotate(flower[u].begin(), flower[u].begin() + pr, flower[u].end());
    }
    void augment(int u, int v) {
        for (;;) {
            const int xnv = st[match[u]];
            set_match(u, v);
            if (!xnv) return;
            set_match(xnv, st[pa[xnv]]);
            u = st[pa[xnv]];
            v = xnv;
        }
    }
    int lowest_common_ancestor(int u, int v) {
        for (++stamp; u || v; std::swap(u, v)) {
            if (u == 0) continue;
            if (vis[u] == stamp) return u;
            vis[u] = stamp;
            u = st[match[u]];
            if (u) u = st[pa[u]];
        }
        return 0;
    }
    void add_blossom(int u, int lca, int v) {
        int b = n + 1;
        while (b <= n_x && st[b]) ++b;
        if (b > n_x) ++n_x;
        lab[b] = 0;
        S[b] = 0;
        match[b] = match[lca];
        auto& f = flower[b];
        f.assign(1, lca);
        for (int x = u; x != lca;) {
            const int y = st[match[x]];
            f.push_back(x);
            f.push_back(y);
            push(y);
            x = st[pa[y]];
        }
        std::reverse(f.begin() + 1, f.end());
        for (int x = v; x != lca;) {
            const int y = st[match[x]];
            f.push_back(x);
            f.push_back(y);
            push(y);
            x = st[pa[y]];
        }
        set_st(b, b);
        for (int x = 1; x <= n_x; ++x) { E(b, x).w = 0; E(x, b).w = 0; }
        for (int x = 1; x <= n; ++x) FF(b, x) = 0;
        for (int xs : f) {
            for (int x = 1; x <= n_x; ++x)
                if (E(b, x).w == 0 || delta(E(xs, x)) < delta(E(b, x))) {
                    E(b, x) = E(xs, x);
                    E(x, b) = E(x, xs);
                }
            for (int x = 1; x <= n; ++x)
                if (FF(xs, x)) FF(b, x) = xs;
        }
        set_slack(b);
    }
    void expand_blossom(int b) {
        for (int x : flower[b]) set_st(x, x);
        const int xr = FF(b, E(b, pa[b]).u);
        const int pr = position(b, xr);
        for (int i = 0; i < pr; i += 2) {
            const int xs = flower[b][i], xns = flower[b][i + 1];
            pa[xs] = E(xns, xs).u;
            S[xs] = 1;
            S[xns] = 0;
            slack[xs] = 0;
            set_slack(xns);
            push(xns);
        }
        S[xr] = 1;
        pa[xr] = pa[b];
        for (size_t i = static_cast<size_t>(pr) + 1; i < flower[b].size(); ++i) {
            const int xs = flower[b][i];
            S[xs] = -1;
            set_slack(xs);
        }
        st[b] = 0;
    }
    // Handle a tight edge; true when it completes an augmenting path.
    bool found_edge(const Edge e) {
        const int u = st[e.u], v = st[e.v];
        if (S[v] == -1) {
            pa[v] = e.u;
            S[v] = 1;
            const int nu = st[match[v]];
            slack[v] = 0;
            slack[nu] = 0;
            S[nu] = 0;
            push(nu);
        } else if (S[v] == 0) {
            const int lca = lowest_common_ancestor(u, v);
            if (!lca) {
                augment(u, v);
                augment(v, u);
                return true;
            }
            add_blossom(u, lca, v);
        }
        return false;
    }
    bool augment_once() {
        std::fill(S.begin(), S.begin() + n_x + 1, -1);
        std::fill(slack.begin(), slack.begin() + n_x + 1, 0);
        queue.clear();
        for (int x = 1; x <= n_x; ++x)
            if (st[x] == x && !match[x]) { pa[x] = 0; S[x] = 0; push(x); }
        if (queue.empty()) return false;
        for (;;) {
            while (!queue.empty()) {
                const int u = queue.front();
                queue.pop_front();
                if (S[st[u]] == 1) continue;
                for (int v = 1; v <= n; ++v) {
                    if (E(u, v).w <= 0 || st[u] == st[v]) continue;
                    if (delta(E(u, v)) == 0) {
                        if (found_edge(E(u, v))) return true;
                    } else {
                        update_slack(u, st[v]);
                    }
                }
            }
            int64_t d = std::numeric_limits<int64_t>::max();
            for (int b = n + 1; b <= n_x; ++b)
                if (st[b] == b && S[b] == 1) d = std::min(d, lab[b] / 2);
            for (int x = 1; x <= n_x; ++x)
                if (st[x] == x && slack[x]) {
                    if (S[x] == -1) d = std::min(d, delta(E(slack[x], x)));
                    else if (S[x] == 0) d = std::min(d, delta(E(slack[x], x)) / 2);
                }
            for (int u = 1; u <= n; ++u) {
                if (S[st[u]] == 0) {
                    if (lab[u] <= d) return false;
                    lab[u] -= d;
                } else if (S[st[u]] == 1) {
                    lab[u] += d;
                }
            }
            for (int b = n + 1; b <= n_x; ++b)
                if (st[b] == b) {
                    if (S[b] == 0) lab[b] += d * 2;
                    else if (S[b] == 1) lab[b] -= d * 2;
                }
            queue.clear();
            for (int x = 1; x <= n_x; ++x)
                if (st[x] == x && slack[x] && st[slack[x]] != x && delta(E(slack[x], x)) == 0)
                    if (found_edge(E(slack[x], x))) return true;
            for (int b = n + 1; b <= n_x; ++b)
                if (st[b] == b && S[b] == 1 && lab[b] == 0) expand_blossom(b);
        }
    }
};

struct Defect {
    int t;  // round (0 when there is only one)
    int s;  // check
};

struct MatchResult {
    uint8_t parity = 0;   // logical parity of the correction
    double weight = 0.0;  // total weight of the correction
};

// Scratch space reused between shots.
struct Matcher {
    Blossom blossom;
    std::vector<double> cost_b, cost;
    std::vector<uint8_t> par_b, par;
    std::vector<int64_t> icost;
    std::vector<int> partner;

    // Cheapest correction for the defects. A chain of x qubits and y repeated wrong measurements
    // weighs w_space * x + w_time * y (both weights >= 0). Weights are matched as integers in
    // units of 2^-20, so the matching is exact up to that resolution.
    MatchResult match(const MatchingGraph& g, const std::vector<Defect>& defects, double w_space, double w_time) {
        MatchResult out;
        const int k = static_cast<int>(defects.size());
        if (k == 0) return out;
        cost_b.resize(k);
        par_b.resize(k);
        for (int i = 0; i < k; ++i) {
            const size_t e = g.at(defects[i].s, g.boundary_node);
            cost_b[i] = w_space * g.dist[e];
            par_b[i] = g.path_parity[e];
        }
        // An odd defect count gets one extra vertex that stands for the boundary. Two defects
        // that both go to the boundary are a pair at the sum of their boundary costs.
        const int n = k + (k & 1);
        const size_t nn = static_cast<size_t>(n);
        cost.assign(nn * nn, 0.0);
        par.assign(nn * nn, uint8_t{0});
        for (int i = 0; i < k; ++i) {
            for (int j = i + 1; j < n; ++j) {
                double c = cost_b[i];
                uint8_t p = par_b[i];
                if (j < k) {
                    const size_t e = g.at(defects[i].s, defects[j].s);
                    const double direct = w_space * g.dist[e] + w_time * std::abs(defects[i].t - defects[j].t);
                    if (direct <= cost_b[i] + cost_b[j]) {
                        c = direct;
                        p = g.path_parity[e];
                    } else {
                        c = cost_b[i] + cost_b[j];
                        p = static_cast<uint8_t>(par_b[i] ^ par_b[j]);
                    }
                }
                cost[i * nn + j] = cost[j * nn + i] = c;
                par[i * nn + j] = par[j * nn + i] = p;
            }
        }
        if (n == 2) {
            out.parity = par[1];
            out.weight = cost[1];
            return out;
        }
        icost.resize(nn * nn);
        for (size_t e = 0; e < nn * nn; ++e) icost[e] = std::llround(cost[e] * 1048576.0);
        blossom.min_cost_perfect(n, icost, partner);
        for (int i = 0; i < n; ++i) {
            const int j = partner[i];
            if (j < i) continue;
            out.parity ^= par[i * nn + j];
            out.weight += cost[i * nn + j];
        }
        return out;
    }
};

}  // namespace qv
