// Stabilizer (Clifford) simulator after Aaronson and Gottesman (CHP), with the
// tableau packed 64 qubits per machine word. Gates: H, S, S^dagger, X, Y, Z, CX,
// CZ, SWAP and single-qubit Z measurements anywhere in the circuit. Up to 2048
// qubits. Shots run independently (several threads with --openmp).

#include <algorithm>
#include <bit>
#include <cstdint>
#include <random>
#include <vector>
#include "qv_common.h"

namespace {

enum StabOp : int32_t {
    S_H = 0,
    S_S = 1,
    S_SDG = 2,
    S_X = 3,
    S_Y = 4,
    S_Z = 5,
    S_CX = 6,
    S_CZ = 7,
    S_SWAP = 8,
    S_MEASURE = 9,
};

struct BitPackedTableau {
    int32_t n;
    int32_t words;
    // Rows 0..n-1: destabilizers; rows n..2n-1: stabilizers; row 2n: scratch
    std::vector<uint64_t> x;  // (2n + 1) * words
    std::vector<uint64_t> z;  // (2n + 1) * words
    std::vector<uint8_t> r;   // (2n + 1) phase signs in {0, 1}

    explicit BitPackedTableau(int32_t num_qubits)
        : n(num_qubits),
          words((num_qubits + 63) / 64),
          x(static_cast<size_t>(2 * num_qubits + 1) * static_cast<size_t>((num_qubits + 63) / 64), 0ULL),
          z(static_cast<size_t>(2 * num_qubits + 1) * static_cast<size_t>((num_qubits + 63) / 64), 0ULL),
          r(static_cast<size_t>(2 * num_qubits + 1), 0u) {
        for (int32_t i = 0; i < n; ++i) {
            set_x(i, i, true);       // destabilizer i = X_i
            set_z(n + i, i, true);   // stabilizer i = Z_i
        }
    }

    inline bool get_x(int32_t row, int32_t q) const {
        return (x[static_cast<size_t>(row) * words + (q >> 6)] >> (q & 63)) & 1ULL;
    }
    inline bool get_z(int32_t row, int32_t q) const {
        return (z[static_cast<size_t>(row) * words + (q >> 6)] >> (q & 63)) & 1ULL;
    }
    inline void set_x(int32_t row, int32_t q, bool v) {
        uint64_t& w = x[static_cast<size_t>(row) * words + (q >> 6)];
        const uint64_t mask = 1ULL << (q & 63);
        if (v) w |= mask; else w &= ~mask;
    }
    inline void set_z(int32_t row, int32_t q, bool v) {
        uint64_t& w = z[static_cast<size_t>(row) * words + (q >> 6)];
        const uint64_t mask = 1ULL << (q & 63);
        if (v) w |= mask; else w &= ~mask;
    }

    // Word-parallel rowsum: row[h] = row[i] * row[h] (Aaronson-Gottesman 2004, 64 qubits per cycle!)
    // Exact bit-parallel Pauli phase g(x1, z1, x2, z2) using hardware POPCNT:
    //   +1 iff (x1 & z1 & (z2 ^ x2) & x2==0? ...)
    // Direct truth-table decomposition for 64 qubits simultaneously:
    //   pos1 = (x1 & ~z1 & z2 & ~x2) | (~x1 & z1 & x2 & z2) | (x1 & z1 & ~x2 & z2)  ...
    // Wait: let's verify exact CHP g(x1,z1,x2,z2):
    //   P1 = I (00): 0
    //   P1 = X (10): P2=Y(11) -> +1, P2=Z(01) -> -1
    //   P1 = Z (01): P2=X(10) -> +1, P2=Y(11) -> -1
    //   P1 = Y (11): P2=Z(01) -> +1, P2=X(10) -> -1
    // Check pos1 (g == +1): (x1 & ~z1 & x2 & z2) | (~x1 & z1 & x2 & ~z2) | (x1 & z1 & ~x2 & z2)
    // Check neg1 (g == -1): (x1 & ~z1 & ~x2 & z2) | (~x1 & z1 & x2 & z2) | (x1 & z1 & x2 & ~z2)
    void rowsum(int32_t h, int32_t i) {
        uint64_t* xh = x.data() + static_cast<size_t>(h) * words;
        uint64_t* zh = z.data() + static_cast<size_t>(h) * words;
        const uint64_t* xi = x.data() + static_cast<size_t>(i) * words;
        const uint64_t* zi = z.data() + static_cast<size_t>(i) * words;

        int32_t phase_acc = 2 * static_cast<int32_t>(r[h]) + 2 * static_cast<int32_t>(r[i]);
        for (int32_t w = 0; w < words; ++w) {
            const uint64_t x1 = xi[w], z1 = zi[w];
            const uint64_t x2 = xh[w], z2 = zh[w];
            const uint64_t pos1 = (x1 & ~z1 & x2 & z2) | (~x1 & z1 & x2 & ~z2) | (x1 & z1 & ~x2 & z2);
            const uint64_t neg1 = (x1 & ~z1 & ~x2 & z2) | (~x1 & z1 & x2 & z2) | (x1 & z1 & x2 & ~z2);
            phase_acc += std::popcount(pos1) - std::popcount(neg1);
            xh[w] = x2 ^ x1;
            zh[w] = z2 ^ z1;
        }
        const int32_t mod4 = ((phase_acc % 4) + 4) % 4;
        r[h] = (mod4 == 2) ? 1u : 0u;
    }

    void gate_h(int32_t q) {
        const int32_t w = q >> 6;
        const uint64_t mask = 1ULL << (q & 63);
        for (int32_t row = 0; row < 2 * n; ++row) {
            uint64_t& xw = x[static_cast<size_t>(row) * words + w];
            uint64_t& zw = z[static_cast<size_t>(row) * words + w];
            const bool bx = (xw & mask) != 0;
            const bool bz = (zw & mask) != 0;
            r[row] ^= static_cast<uint8_t>(bx & bz);
            if (bx != bz) {
                xw ^= mask;
                zw ^= mask;
            }
        }
    }

    void gate_s(int32_t q) {
        const int32_t w = q >> 6;
        const uint64_t mask = 1ULL << (q & 63);
        for (int32_t row = 0; row < 2 * n; ++row) {
            uint64_t& xw = x[static_cast<size_t>(row) * words + w];
            uint64_t& zw = z[static_cast<size_t>(row) * words + w];
            const bool bx = (xw & mask) != 0;
            const bool bz = (zw & mask) != 0;
            r[row] ^= static_cast<uint8_t>(bx & bz);
            if (bx) zw ^= mask;
        }
    }

    void gate_x(int32_t q) {
        const int32_t w = q >> 6;
        const uint64_t mask = 1ULL << (q & 63);
        for (int32_t row = 0; row < 2 * n; ++row) {
            if (z[static_cast<size_t>(row) * words + w] & mask) r[row] ^= 1u;
        }
    }

    void gate_z(int32_t q) {
        const int32_t w = q >> 6;
        const uint64_t mask = 1ULL << (q & 63);
        for (int32_t row = 0; row < 2 * n; ++row) {
            if (x[static_cast<size_t>(row) * words + w] & mask) r[row] ^= 1u;
        }
    }

    void gate_y(int32_t q) {
        const int32_t w = q >> 6;
        const uint64_t mask = 1ULL << (q & 63);
        for (int32_t row = 0; row < 2 * n; ++row) {
            const bool bx = (x[static_cast<size_t>(row) * words + w] & mask) != 0;
            const bool bz = (z[static_cast<size_t>(row) * words + w] & mask) != 0;
            r[row] ^= static_cast<uint8_t>(bx ^ bz);
        }
    }

    void gate_cx(int32_t a, int32_t b) {
        const int32_t wa = a >> 6, wb = b >> 6;
        const uint64_t ma = 1ULL << (a & 63), mb = 1ULL << (b & 63);
        for (int32_t row = 0; row < 2 * n; ++row) {
            const size_t base = static_cast<size_t>(row) * words;
            const bool xa = (x[base + wa] & ma) != 0;
            const bool za = (z[base + wa] & ma) != 0;
            const bool xb = (x[base + wb] & mb) != 0;
            const bool zb = (z[base + wb] & mb) != 0;
            if (xa & zb & (xb == za)) {
                r[row] ^= 1u;
            }
            if (xa) x[base + wb] ^= mb;
            if (zb) z[base + wa] ^= ma;
        }
    }

    int32_t measure(int32_t a, std::mt19937_64& rng) {
        int32_t p = -1;
        for (int32_t row = n; row < 2 * n; ++row) {
            if (get_x(row, a)) {
                p = row;
                break;
            }
        }
        if (p != -1) {
            for (int32_t row = 0; row < 2 * n; ++row) {
                if (row != p && get_x(row, a)) {
                    rowsum(row, p);
                }
            }
            // Copy row p -> row (p - n)
            const int32_t dst = p - n;
            std::copy_n(x.data() + static_cast<size_t>(p) * words, words, x.data() + static_cast<size_t>(dst) * words);
            std::copy_n(z.data() + static_cast<size_t>(p) * words, words, z.data() + static_cast<size_t>(dst) * words);
            r[dst] = r[p];

            // Clear row p and set Z_a with random outcome
            std::fill_n(x.data() + static_cast<size_t>(p) * words, words, 0ULL);
            std::fill_n(z.data() + static_cast<size_t>(p) * words, words, 0ULL);
            set_z(p, a, true);
            const uint8_t bit = static_cast<uint8_t>(rng() & 1ULL);
            r[p] = bit;
            return static_cast<int32_t>(bit);
        }

        // Deterministic outcome via scratch row 2n
        const int32_t scratch = 2 * n;
        std::fill_n(x.data() + static_cast<size_t>(scratch) * words, words, 0ULL);
        std::fill_n(z.data() + static_cast<size_t>(scratch) * words, words, 0ULL);
        r[scratch] = 0u;
        for (int32_t row = 0; row < n; ++row) {
            if (get_x(row, a)) {
                rowsum(scratch, row + n);
            }
        }
        return static_cast<int32_t>(r[scratch]);
    }
};

}  // namespace

// Runs a Clifford + measurement circuit `shots` times. Measurement j of shot s lands in
// out_meas[s * out_meas_cap + j]; out_meas holds shots * out_meas_cap bytes and out_meas_cap
// must be at least the number of measurements in the circuit (returned in *out_num_meas).
QV_API int32_t qv_stab_run_shots(
    int32_t num_qubits,
    const int32_t* op_codes,   // [num_ops]
    const int32_t* q0,         // [num_ops]
    const int32_t* q1,         // [num_ops], -1 for one-qubit gates and measurements
    int32_t num_ops,
    int32_t shots,
    uint32_t seed,
    uint8_t* out_meas,         // [shots * out_meas_cap]
    int32_t out_meas_cap,
    int32_t* out_num_meas      // [1]
) {
    if (!out_meas || !out_num_meas || num_qubits <= 0 || num_qubits > 2048 || shots <= 0 || num_ops < 0 ||
        out_meas_cap < 0) {
        return QV_ERR_ARG;
    }
    if (num_ops > 0 && (!op_codes || !q0 || !q1)) return QV_ERR_ARG;

    int32_t n_meas = 0;
    for (int32_t k = 0; k < num_ops; ++k) {
        const int32_t code = op_codes[k];
        if (code < S_H || code > S_MEASURE) return QV_ERR_GATE;
        if (!qv::in_range(q0[k], num_qubits)) return QV_ERR_QUBIT;
        const bool two = (code == S_CX || code == S_CZ || code == S_SWAP);
        if (two && (!qv::in_range(q1[k], num_qubits) || q1[k] == q0[k])) return QV_ERR_QUBIT;
        if (!two && q1[k] != -1) return QV_ERR_QUBIT;
        if (code == S_MEASURE) ++n_meas;
    }
    *out_num_meas = n_meas;
    if (n_meas > out_meas_cap) return QV_ERR_ARG;

    // Optimization: if all measurements happen at the end (no mid-circuit measurement before gates),
    // evolve the tableau ONCE and copy it per shot!
    int32_t first_meas = num_ops;
    for (int32_t k = 0; k < num_ops; ++k) {
        if (op_codes[k] == S_MEASURE) {
            first_meas = k;
            break;
        }
    }

    BitPackedTableau base_tab(num_qubits);
    for (int32_t k = 0; k < first_meas; ++k) {
        switch (op_codes[k]) {
            case S_H:    base_tab.gate_h(q0[k]); break;
            case S_S:    base_tab.gate_s(q0[k]); break;
            case S_SDG:  base_tab.gate_s(q0[k]); base_tab.gate_s(q0[k]); base_tab.gate_s(q0[k]); break;
            case S_X:    base_tab.gate_x(q0[k]); break;
            case S_Y:    base_tab.gate_y(q0[k]); break;
            case S_Z:    base_tab.gate_z(q0[k]); break;
            case S_CX:   base_tab.gate_cx(q0[k], q1[k]); break;
            case S_CZ:   base_tab.gate_h(q1[k]); base_tab.gate_cx(q0[k], q1[k]); base_tab.gate_h(q1[k]); break;
            case S_SWAP: base_tab.gate_cx(q0[k], q1[k]); base_tab.gate_cx(q1[k], q0[k]); base_tab.gate_cx(q0[k], q1[k]); break;
            default: break;
        }
    }

    QV_OMP(omp parallel for schedule(static) if(shots >= 16))
    for (int32_t s = 0; s < shots; ++s) {
        BitPackedTableau tab = base_tab;
        std::mt19937_64 rng(static_cast<uint64_t>(seed) + static_cast<uint64_t>(s) * 0x9E3779B97F4A7C15ULL);
        int32_t m_idx = 0;
        for (int32_t k = first_meas; k < num_ops; ++k) {
            switch (op_codes[k]) {
                case S_H:       tab.gate_h(q0[k]); break;
                case S_S:       tab.gate_s(q0[k]); break;
                case S_SDG:     tab.gate_s(q0[k]); tab.gate_s(q0[k]); tab.gate_s(q0[k]); break;
                case S_X:       tab.gate_x(q0[k]); break;
                case S_Y:       tab.gate_y(q0[k]); break;
                case S_Z:       tab.gate_z(q0[k]); break;
                case S_CX:      tab.gate_cx(q0[k], q1[k]); break;
                case S_CZ:      tab.gate_h(q1[k]); tab.gate_cx(q0[k], q1[k]); tab.gate_h(q1[k]); break;
                case S_SWAP:    tab.gate_cx(q0[k], q1[k]); tab.gate_cx(q1[k], q0[k]); tab.gate_cx(q0[k], q1[k]); break;
                case S_MEASURE:
                    out_meas[static_cast<size_t>(s) * static_cast<size_t>(out_meas_cap) + static_cast<size_t>(m_idx)] =
                        static_cast<uint8_t>(tab.measure(q0[k], rng));
                    ++m_idx;
                    break;
                default: break;
            }
        }
    }
    return QV_OK;
}
