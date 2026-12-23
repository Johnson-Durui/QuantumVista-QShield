// Shor's algorithm for elliptic-curve discrete logarithms on small curves,
// simulated exactly. Used by the Python backend and, compiled to WebAssembly,
// by the web page, so both give the same numbers.
//
// The circuit: two registers of m qubits each start in uniform superposition;
// controlled point additions of 2^i G and 2^i (-Q) write x2*G - x1*Q into a
// point register; an inverse quantum Fourier transform acts on each m-qubit
// register; the two registers are measured.
//
// The simulator builds exactly the state that circuit produces. For every value
// (x1, x2) of the input registers the point register holds x2*G - x1*Q, found
// with the curve's addition table (the classical action of the controlled
// additions on basis states). For every value of the point register the
// amplitudes form an M x M array (M = 2^m); a 2D inverse FFT of that array is
// the inverse QFT on both registers, and the measurement probabilities are the
// squared magnitudes summed over the point register. Nothing is sampled or
// rounded; only the public key Q enters, never the secret.
//
// Optional illustration (not part of Shor's algorithm): with noise_k > 0 each
// written point is moved by e*G, e drawn uniformly from [-noise_k, noise_k] by a
// seeded generator. This mimics "learning with errors", where every equation
// carries a small random error, and shows the sharp pattern dissolving.

#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

#if defined(_WIN32)
#define QV_API extern "C" __declspec(dllexport)
#else
#define QV_API extern "C" __attribute__((visibility("default")))
#endif

namespace {

constexpr int32_t QV_OK = 0;
constexpr int32_t QV_ERR_ARG = -1;
constexpr int32_t QV_ERR_CURVE = -2;
constexpr int32_t QV_ERR_POINT = -3;
constexpr int32_t QV_MAX_P = 1021;
constexpr int32_t QV_MAX_M = 9;

inline int64_t mod(int64_t a, int64_t m) {
    a %= m;
    return a < 0 ? a + m : a;
}

int64_t inv_mod(int64_t a, int64_t m) {
    int64_t t = 0, nt = 1, r = m, nr = mod(a, m);
    while (nr != 0) {
        const int64_t q = r / nr;
        int64_t tmp = t - q * nt; t = nt; nt = tmp;
        tmp = r - q * nr; r = nr; nr = tmp;
    }
    if (r != 1) return -1;
    return mod(t, m);
}

bool is_prime(int32_t n) {
    if (n < 2) return false;
    for (int32_t d = 2; d * d <= n; ++d) {
        if (n % d == 0) return false;
    }
    return true;
}

struct Pt {
    int32_t x, y;
    bool inf;
};

struct Curve {
    int32_t p, a, b;

    bool valid() const {
        if (p < 5 || p > QV_MAX_P || !is_prime(p)) return false;
        return mod(4LL * a * a * a + 27LL * b * b, p) != 0;  // non-singular
    }
    bool on_curve(const Pt& P) const {
        if (P.inf) return true;
        if (P.x < 0 || P.x >= p || P.y < 0 || P.y >= p) return false;
        return mod(1LL * P.y * P.y - (1LL * P.x * P.x % p * P.x + 1LL * a * P.x + b), p) == 0;
    }
    Pt neg(const Pt& P) const { return P.inf ? P : Pt{P.x, static_cast<int32_t>(mod(-P.y, p)), false}; }
    Pt add(const Pt& P, const Pt& Q) const {
        if (P.inf) return Q;
        if (Q.inf) return P;
        int64_t lam;
        if (P.x == Q.x) {
            if (mod(P.y + Q.y, p) == 0) return {0, 0, true};
            lam = mod((3LL * P.x * P.x + a) % p * inv_mod(2LL * P.y, p), p);
        } else {
            lam = mod(mod(Q.y - P.y, p) * inv_mod(Q.x - P.x, p), p);
        }
        const int64_t x = mod(lam * lam - P.x - Q.x, p);
        const int64_t y = mod(lam * (P.x - x) - P.y, p);
        return {static_cast<int32_t>(x), static_cast<int32_t>(y), false};
    }
    Pt mul(int64_t k, Pt P) const {
        Pt acc{0, 0, true};
        if (k < 0) { k = -k; P = neg(P); }
        while (k > 0) {
            if (k & 1) acc = add(acc, P);
            P = add(P, P);
            k >>= 1;
        }
        return acc;
    }
};

// Group of points: index 0 is the point at infinity.
struct Group {
    Curve c;
    std::vector<Pt> pts;
    std::vector<int32_t> index;  // x * p + y -> index
    int32_t idx(const Pt& P) const { return P.inf ? 0 : index[static_cast<size_t>(P.x) * c.p + P.y]; }

    explicit Group(const Curve& curve) : c(curve) {
        pts.push_back({0, 0, true});
        index.assign(static_cast<size_t>(c.p) * c.p, -1);
        for (int32_t x = 0; x < c.p; ++x) {
            const int64_t rhs = mod(1LL * x * x % c.p * x + 1LL * c.a * x + c.b, c.p);
            for (int32_t y = 0; y < c.p; ++y) {
                if (mod(1LL * y * y, c.p) == rhs) {
                    index[static_cast<size_t>(x) * c.p + y] = static_cast<int32_t>(pts.size());
                    pts.push_back({x, y, false});
                }
            }
        }
    }
};

int32_t point_order(const Curve& c, const Pt& G) {
    if (G.inf) return 1;
    Pt P = G;
    int32_t r = 1;
    while (!P.inf) {
        P = c.add(P, G);
        ++r;
        if (r > 4 * c.p + 8) return -1;
    }
    return r;
}

Pt make_point(int32_t x, int32_t y) {
    return (x < 0 && y < 0) ? Pt{0, 0, true} : Pt{x, y, false};
}

// In-place radix-2 FFT of length n (power of two) with sign -1 and 1/sqrt(n) scaling.
void fft_unitary(double* re, double* im, int32_t n, const std::vector<double>& cs, const std::vector<double>& sn) {
    for (int32_t i = 1, j = 0; i < n; ++i) {
        int32_t bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) {
            std::swap(re[i], re[j]);
            std::swap(im[i], im[j]);
        }
    }
    for (int32_t len = 2; len <= n; len <<= 1) {
        const int32_t half = len >> 1, step = n / len;
        for (int32_t s = 0; s < n; s += len) {
            for (int32_t k = 0; k < half; ++k) {
                const double wr = cs[static_cast<size_t>(k * step)], wi = -sn[static_cast<size_t>(k * step)];
                const int32_t u = s + k, v = u + half;
                const double tr = re[v] * wr - im[v] * wi, ti = re[v] * wi + im[v] * wr;
                re[v] = re[u] - tr; im[v] = im[u] - ti;
                re[u] += tr; im[u] += ti;
            }
        }
    }
    const double scale = 1.0 / std::sqrt(static_cast<double>(n));
    for (int32_t i = 0; i < n; ++i) { re[i] *= scale; im[i] *= scale; }
}

uint64_t splitmix64(uint64_t& s) {
    uint64_t z = (s += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

uint64_t noise_state(uint32_t seed) { return 0x5EEDULL ^ (static_cast<uint64_t>(seed) << 1); }

// The error of one input pair, uniform in [-noise_k, noise_k]. The random number does not
// depend on noise_k: a larger setting moves the same point further in the same direction.
int32_t draw_error(uint64_t& state, int32_t noise_k) {
    const uint64_t u = splitmix64(state) >> 32;
    return static_cast<int32_t>((u * static_cast<uint64_t>(2 * noise_k + 1)) >> 32) - noise_k;
}

int64_t gcd64(int64_t a, int64_t b) {
    a = a < 0 ? -a : a;
    b = b < 0 ? -b : b;
    while (b) { const int64_t t = a % b; a = b; b = t; }
    return a;
}

// Candidate k values for a measured j: nearest rounding (mode 0) or floor, nearest, ceil (mode 1).
int32_t k_candidates(int64_t j, int64_t r, int64_t M, int32_t mode, int64_t out[3]) {
    const int64_t nearest = mod((j * r + M / 2) / M, r);
    out[0] = nearest;
    if (mode == 0) return 1;
    int32_t n = 1;
    const int64_t lo = mod((j * r) / M, r), hi = mod((j * r + M - 1) / M, r);
    if (lo != nearest) out[n++] = lo;
    if (hi != nearest && hi != lo) out[n++] = hi;
    return n;
}

}  // namespace

QV_API int32_t qv_ec_points(int32_t p, int32_t a, int32_t b, int32_t* out_xy, int32_t cap) {
    const Curve c{p, static_cast<int32_t>(mod(a, p > 0 ? p : 1)), static_cast<int32_t>(mod(b, p > 0 ? p : 1))};
    if (!c.valid() || (cap > 0 && !out_xy)) return QV_ERR_CURVE;
    const Group g(c);
    const int32_t n = static_cast<int32_t>(g.pts.size()) - 1;
    for (int32_t i = 0; i < n && i < cap; ++i) {
        out_xy[2 * i] = g.pts[static_cast<size_t>(i) + 1].x;
        out_xy[2 * i + 1] = g.pts[static_cast<size_t>(i) + 1].y;
    }
    return n;  // number of affine points; the group has n + 1 elements
}

QV_API int32_t qv_ec_mul(int32_t p, int32_t a, int32_t b, int32_t px, int32_t py, int32_t k, int32_t* out_x, int32_t* out_y) {
    const Curve c{p, static_cast<int32_t>(mod(a, p > 0 ? p : 1)), static_cast<int32_t>(mod(b, p > 0 ? p : 1))};
    if (!c.valid() || !out_x || !out_y) return QV_ERR_CURVE;
    const Pt P = make_point(px, py);
    if (!c.on_curve(P)) return QV_ERR_POINT;
    const Pt Q = c.mul(k, P);
    *out_x = Q.inf ? -1 : Q.x;
    *out_y = Q.inf ? -1 : Q.y;
    return QV_OK;
}

QV_API int32_t qv_ec_order(int32_t p, int32_t a, int32_t b, int32_t px, int32_t py) {
    const Curve c{p, static_cast<int32_t>(mod(a, p > 0 ? p : 1)), static_cast<int32_t>(mod(b, p > 0 ? p : 1))};
    if (!c.valid()) return QV_ERR_CURVE;
    const Pt P = make_point(px, py);
    if (!c.on_curve(P)) return QV_ERR_POINT;
    return point_order(c, P);
}

QV_API int32_t qv_shor_distribution(int32_t p, int32_t a, int32_t b, int32_t gx, int32_t gy, int32_t qx, int32_t qy,
                                    int32_t m_bits, int32_t noise_k, uint32_t noise_seed,
                                    double* out_prob, int32_t* out_info) {
    if (!out_prob || !out_info || m_bits < 1 || m_bits > QV_MAX_M || noise_k < 0 || noise_k > 64) return QV_ERR_ARG;
    const Curve c{p, static_cast<int32_t>(mod(a, p > 0 ? p : 1)), static_cast<int32_t>(mod(b, p > 0 ? p : 1))};
    if (!c.valid()) return QV_ERR_CURVE;
    const Pt G = make_point(gx, gy), Q = make_point(qx, qy);
    if (G.inf || !c.on_curve(G) || !c.on_curve(Q)) return QV_ERR_POINT;
    const Group g(c);
    const int32_t n_pts = static_cast<int32_t>(g.pts.size());
    const int32_t r = point_order(c, G);
    if (r < 2) return QV_ERR_POINT;

    // Addition table of the group, then the multiples x*G and x*(-Q) the controlled additions produce.
    std::vector<int32_t> table(static_cast<size_t>(n_pts) * n_pts);
    for (int32_t i = 0; i < n_pts; ++i) {
        for (int32_t j = i; j < n_pts; ++j) {
            const int32_t s = g.idx(c.add(g.pts[static_cast<size_t>(i)], g.pts[static_cast<size_t>(j)]));
            table[static_cast<size_t>(i) * n_pts + j] = s;
            table[static_cast<size_t>(j) * n_pts + i] = s;
        }
    }
    const int32_t M = 1 << m_bits;
    std::vector<int32_t> xg(static_cast<size_t>(M)), xq(static_cast<size_t>(M));
    const int32_t ig = g.idx(G), inq = g.idx(c.neg(Q));
    xg[0] = 0;
    xq[0] = 0;
    for (int32_t x = 1; x < M; ++x) {
        xg[static_cast<size_t>(x)] = table[static_cast<size_t>(xg[static_cast<size_t>(x - 1)]) * n_pts + ig];
        xq[static_cast<size_t>(x)] = table[static_cast<size_t>(xq[static_cast<size_t>(x - 1)]) * n_pts + inq];
    }
    // Point register value for every (x1, x2), optionally nudged by e*G.
    std::vector<int32_t> eg;
    if (noise_k > 0) {
        for (int32_t e = -noise_k; e <= noise_k; ++e) eg.push_back(g.idx(c.mul(e, G)));
    }
    uint64_t state = noise_state(noise_seed);
    std::vector<int32_t> f(static_cast<size_t>(M) * M);
    for (int32_t x1 = 0; x1 < M; ++x1) {
        for (int32_t x2 = 0; x2 < M; ++x2) {
            int32_t v = table[static_cast<size_t>(xg[static_cast<size_t>(x2)]) * n_pts + xq[static_cast<size_t>(x1)]];
            if (noise_k > 0) {
                const int32_t e = draw_error(state, noise_k);
                v = table[static_cast<size_t>(v) * n_pts + eg[static_cast<size_t>(e + noise_k)]];
            }
            f[static_cast<size_t>(x1) * M + x2] = v;
        }
    }
    // Bucket the cells by point value.
    std::vector<int32_t> count(static_cast<size_t>(n_pts), 0);
    for (const int32_t v : f) ++count[static_cast<size_t>(v)];
    std::vector<int32_t> start(static_cast<size_t>(n_pts) + 1, 0);
    for (int32_t i = 0; i < n_pts; ++i) start[static_cast<size_t>(i) + 1] = start[static_cast<size_t>(i)] + count[static_cast<size_t>(i)];
    std::vector<int32_t> cells(f.size()), fill(start.begin(), start.end() - 1);
    for (int32_t cell = 0; cell < M * M; ++cell) {
        cells[static_cast<size_t>(fill[static_cast<size_t>(f[static_cast<size_t>(cell)])]++)] = cell;
    }

    std::vector<double> cs(static_cast<size_t>(M)), sn(static_cast<size_t>(M));
    for (int32_t k = 0; k < M; ++k) {
        cs[static_cast<size_t>(k)] = std::cos(2.0 * 3.14159265358979323846 * k / M);
        sn[static_cast<size_t>(k)] = std::sin(2.0 * 3.14159265358979323846 * k / M);
    }
    std::memset(out_prob, 0, sizeof(double) * static_cast<size_t>(M) * M);
    std::vector<double> re(static_cast<size_t>(M) * M), im(static_cast<size_t>(M) * M);
    std::vector<double> col_re(static_cast<size_t>(M)), col_im(static_cast<size_t>(M));
    std::vector<uint8_t> row_used(static_cast<size_t>(M));
    const double amp = 1.0 / M;  // uniform superposition over M^2 basis states
    for (int32_t v = 0; v < n_pts; ++v) {
        const int32_t s0 = start[static_cast<size_t>(v)], s1 = start[static_cast<size_t>(v) + 1];
        if (s0 == s1) continue;
        std::fill(re.begin(), re.end(), 0.0);
        std::fill(im.begin(), im.end(), 0.0);
        std::fill(row_used.begin(), row_used.end(), uint8_t{0});
        for (int32_t i = s0; i < s1; ++i) {
            const int32_t cell = cells[static_cast<size_t>(i)];
            re[static_cast<size_t>(cell)] = amp;
            row_used[static_cast<size_t>(cell / M)] = 1;
        }
        for (int32_t x1 = 0; x1 < M; ++x1) {  // inverse QFT on the x2 register, row by row
            if (row_used[static_cast<size_t>(x1)]) {
                fft_unitary(re.data() + static_cast<size_t>(x1) * M, im.data() + static_cast<size_t>(x1) * M, M, cs, sn);
            }
        }
        for (int32_t j2 = 0; j2 < M; ++j2) {  // inverse QFT on the x1 register, column by column
            for (int32_t x1 = 0; x1 < M; ++x1) {
                col_re[static_cast<size_t>(x1)] = re[static_cast<size_t>(x1) * M + j2];
                col_im[static_cast<size_t>(x1)] = im[static_cast<size_t>(x1) * M + j2];
            }
            fft_unitary(col_re.data(), col_im.data(), M, cs, sn);
            for (int32_t j1 = 0; j1 < M; ++j1) {
                out_prob[static_cast<size_t>(j1) * M + j2] +=
                    col_re[static_cast<size_t>(j1)] * col_re[static_cast<size_t>(j1)] +
                    col_im[static_cast<size_t>(j1)] * col_im[static_cast<size_t>(j1)];
            }
        }
    }
    int32_t point_qubits = 0;
    while ((1 << point_qubits) < n_pts) ++point_qubits;
    out_info[0] = n_pts;              // points on the curve, including the point at infinity
    out_info[1] = r;                  // order of G
    out_info[2] = 2 * m_bits + point_qubits;
    out_info[3] = M;
    return QV_OK;
}

// The first n errors that qv_shor_distribution adds for this setting, in the order (x1, x2) = (0, 0), (0, 1), ...
QV_API int32_t qv_shor_errors(int32_t noise_k, uint32_t noise_seed, int32_t n, int32_t* out) {
    if (!out || n < 0 || noise_k < 0 || noise_k > 64) return QV_ERR_ARG;
    uint64_t state = noise_state(noise_seed);
    for (int32_t i = 0; i < n; ++i) out[i] = draw_error(state, noise_k);
    return QV_OK;
}

QV_API int32_t qv_shor_recover(int32_t p, int32_t a, int32_t b, int32_t gx, int32_t gy, int32_t qx, int32_t qy,
                               int32_t m_bits, int32_t r, int32_t j1, int32_t j2, int32_t mode, int32_t* out_d) {
    if (!out_d || m_bits < 1 || m_bits > QV_MAX_M || r < 2 || (mode != 0 && mode != 1)) return QV_ERR_ARG;
    const Curve c{p, static_cast<int32_t>(mod(a, p > 0 ? p : 1)), static_cast<int32_t>(mod(b, p > 0 ? p : 1))};
    if (!c.valid()) return QV_ERR_CURVE;
    const Pt G = make_point(gx, gy), Q = make_point(qx, qy);
    if (G.inf || !c.on_curve(G) || !c.on_curve(Q)) return QV_ERR_POINT;
    const int64_t M = 1LL << m_bits;
    int64_t k1s[3], k2s[3];
    const int32_t n1 = k_candidates(j1, r, M, mode, k1s), n2 = k_candidates(j2, r, M, mode, k2s);
    for (int32_t i2 = 0; i2 < n2; ++i2) {
        if (gcd64(k2s[i2], r) != 1) continue;
        const int64_t inv = inv_mod(k2s[i2], r);
        for (int32_t i1 = 0; i1 < n1; ++i1) {
            const int64_t d = mod(-k1s[i1] * inv, r);  // k1 + d * k2 = 0 (mod r)
            const Pt check = c.mul(d, G);
            if (check.inf == Q.inf && (check.inf || (check.x == Q.x && check.y == Q.y))) {
                *out_d = static_cast<int32_t>(d);
                return 1;
            }
        }
    }
    return 0;
}

QV_API int32_t qv_shor_success(int32_t p, int32_t a, int32_t b, int32_t gx, int32_t gy, int32_t qx, int32_t qy,
                               int32_t m_bits, int32_t r, const double* prob, double* out_single, double* out_assisted) {
    if (!prob || !out_single || !out_assisted || m_bits < 1 || m_bits > QV_MAX_M || r < 2) return QV_ERR_ARG;
    const Curve c{p, static_cast<int32_t>(mod(a, p > 0 ? p : 1)), static_cast<int32_t>(mod(b, p > 0 ? p : 1))};
    if (!c.valid()) return QV_ERR_CURVE;
    const Pt G = make_point(gx, gy), Q = make_point(qx, qy);
    if (G.inf || !c.on_curve(G) || !c.on_curve(Q) || point_order(c, G) != r) return QV_ERR_POINT;
    // candidate * G for every candidate in [0, r): each candidate is checked by comparing with Q.
    std::vector<uint8_t> matches_q(static_cast<size_t>(r));
    Pt P{0, 0, true};
    for (int32_t d = 0; d < r; ++d) {
        matches_q[static_cast<size_t>(d)] = (P.inf == Q.inf && (P.inf || (P.x == Q.x && P.y == Q.y))) ? 1 : 0;
        P = c.add(P, G);
    }
    const int64_t M = 1LL << m_bits;
    auto recovers = [&](int64_t j1, int64_t j2, int32_t mode) {
        int64_t k1s[3], k2s[3];
        const int32_t n1 = k_candidates(j1, r, M, mode, k1s), n2 = k_candidates(j2, r, M, mode, k2s);
        for (int32_t i2 = 0; i2 < n2; ++i2) {
            if (gcd64(k2s[i2], r) != 1) continue;
            const int64_t inv = inv_mod(k2s[i2], r);
            for (int32_t i1 = 0; i1 < n1; ++i1) {
                if (matches_q[static_cast<size_t>(mod(-k1s[i1] * inv, r))]) return true;
            }
        }
        return false;
    };
    double single = 0.0, assisted = 0.0;
    for (int64_t j1 = 0; j1 < M; ++j1) {
        for (int64_t j2 = 0; j2 < M; ++j2) {
            const double pr = prob[static_cast<size_t>(j1 * M + j2)];
            if (pr < 1e-15) continue;
            if (recovers(j1, j2, 0)) {
                single += pr;
                assisted += pr;
            } else if (recovers(j1, j2, 1)) {
                assisted += pr;
            }
        }
    }
    *out_single = single;
    *out_assisted = assisted;
    return QV_OK;
}
