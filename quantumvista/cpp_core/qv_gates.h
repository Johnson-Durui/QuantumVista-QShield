// Gate codes and matrices shared by the state-vector, density-matrix, MPS and
// MPO engines. The Python binding (quantumvista/simulators/cpp_engine.py,
// GATE_CODE_MAP) uses the same numbers.

#pragma once

#include <cmath>
#include <cstdint>

#include "qv_common.h"

namespace qv {

constexpr double kInvSqrt2 = 0.70710678118654752440084436210485;
constexpr double kPi = 3.14159265358979323846;

// Gate codes (the Python binding uses the same table).
enum GateCode : int32_t {
    G_I = 0,
    G_X = 1,
    G_Y = 2,
    G_Z = 3,
    G_H = 4,
    G_S = 5,
    G_SDG = 6,
    G_T = 7,
    G_TDG = 8,
    G_SX = 9,
    G_RX = 10,
    G_RY = 11,
    G_RZ = 12,
    G_U3 = 13,     // U3(theta, phi, lambda), OpenQASM 2 convention
    G_P = 14,      // phase gate diag(1, e^{i lambda}); OpenQASM u1
    G_U2 = 15,     // U2(phi, lambda) = U3(pi/2, phi, lambda)
    G_SXDG = 16,   // inverse of SX
    G_CX = 20,
    G_CZ = 21,
    G_SWAP = 22,
    G_ISWAP = 23,
    G_RZZ = 24,    // exp(-i theta/2 Z Z)
    G_CRX = 25,
    G_CRY = 26,
    G_CRZ = 27,
    G_RXX = 28,    // exp(-i theta/2 X X)
    G_RYY = 29,    // exp(-i theta/2 Y Y)
    G_CCX = 30,
    G_CSWAP = 31,  // Fredkin: control in controls1, swapped pair in (controls2, target)
};

inline bool is_one_qubit(int32_t code) { return code >= G_I && code <= G_SXDG; }

struct U2 {
    double u00r, u00i, u01r, u01i;
    double u10r, u10i, u11r, u11i;
};

inline U2 make_u3(double theta, double phi, double lam) {
    const double ct = std::cos(0.5 * theta);
    const double st = std::sin(0.5 * theta);
    return {ct, 0, -std::cos(lam) * st, -std::sin(lam) * st,
            std::cos(phi) * st, std::sin(phi) * st, std::cos(phi + lam) * ct, std::sin(phi + lam) * ct};
}

inline U2 make_u2(int32_t code, double p0, double p1, double p2) {
    switch (code) {
        case G_X:   return {0, 0, 1, 0, 1, 0, 0, 0};
        case G_Y:   return {0, 0, 0, -1, 0, 1, 0, 0};
        case G_Z:   return {1, 0, 0, 0, 0, 0, -1, 0};
        case G_H:   return {kInvSqrt2, 0, kInvSqrt2, 0, kInvSqrt2, 0, -kInvSqrt2, 0};
        case G_S:   return {1, 0, 0, 0, 0, 0, 0, 1};
        case G_SDG: return {1, 0, 0, 0, 0, 0, 0, -1};
        case G_T:   return {1, 0, 0, 0, 0, 0, kInvSqrt2, kInvSqrt2};
        case G_TDG: return {1, 0, 0, 0, 0, 0, kInvSqrt2, -kInvSqrt2};
        case G_SX:  return {0.5, 0.5, 0.5, -0.5, 0.5, -0.5, 0.5, 0.5};
        case G_SXDG: return {0.5, -0.5, 0.5, 0.5, 0.5, 0.5, 0.5, -0.5};
        case G_RX: {
            const double c = std::cos(0.5 * p0), s = std::sin(0.5 * p0);
            return {c, 0, 0, -s, 0, -s, c, 0};
        }
        case G_RY: {
            const double c = std::cos(0.5 * p0), s = std::sin(0.5 * p0);
            return {c, 0, -s, 0, s, 0, c, 0};
        }
        case G_RZ: {
            const double c = std::cos(0.5 * p0), s = std::sin(0.5 * p0);
            return {c, -s, 0, 0, 0, 0, c, s};
        }
        case G_P:   return {1, 0, 0, 0, 0, 0, std::cos(p0), std::sin(p0)};
        case G_U2:  return make_u3(0.5 * kPi, p0, p1);
        case G_U3:  return make_u3(p0, p1, p2);
        default:    return {1, 0, 0, 0, 0, 0, 1, 0};  // G_I
    }
}

// Check one gate; returns QV_OK or a negative code. No state is touched.
inline int32_t validate_op(int32_t n, int32_t code, int32_t t, int32_t c1, int32_t c2, double p0, double p1, double p2) {
    if (!qv::finite(p0) || !qv::finite(p1) || !qv::finite(p2)) return QV_ERR_ARG;
    if (!is_one_qubit(code) && !(code >= G_CX && code <= G_RYY) && code != G_CCX && code != G_CSWAP) return QV_ERR_GATE;
    if (!qv::in_range(t, n)) return QV_ERR_QUBIT;
    if (is_one_qubit(code)) {
        if (c1 == -1 && c2 == -1) return QV_OK;
        if (!qv::in_range(c1, n) || c1 == t) return QV_ERR_QUBIT;
        if (c2 == -1) return QV_OK;
        if (!qv::in_range(c2, n) || c2 == t || c2 == c1) return QV_ERR_QUBIT;
        return QV_OK;
    }
    if (code == G_CCX || code == G_CSWAP) {
        if (!qv::in_range(c1, n) || !qv::in_range(c2, n)) return QV_ERR_QUBIT;
        if (c1 == t || c2 == t || c1 == c2) return QV_ERR_QUBIT;
        return QV_OK;
    }
    if (!qv::in_range(c1, n) || c1 == t || c2 != -1) return QV_ERR_QUBIT;  // the two-qubit gates
    return QV_OK;
}

// Relaxation during an operation of duration dt_ns (T1, T2 in microseconds): amplitude-damping
// probability gamma = 1 - exp(-dt/T1) and off-diagonal dephasing factor exp(-dt (1/T2 - 1/(2 T1))).
// T1 <= 0 means no amplitude damping; T2 <= 0 means no dephasing beyond the one T1 causes.
inline void relaxation_factors(double dt_ns, double t1_us, double t2_us, double& gamma, double& d_off) {
    gamma = 0.0;
    d_off = 1.0;
    if (!(dt_ns > 0.0)) return;
    const double dt_us = dt_ns * 1e-3;
    double r_phi = 0.0;
    if (t1_us > 0.0) gamma = 1.0 - std::exp(-dt_us / t1_us);
    if (t2_us > 0.0) {
        r_phi = 1.0 / t2_us - (t1_us > 0.0 ? 0.5 / t1_us : 0.0);
        if (r_phi < 0.0) r_phi = 0.0;
    }
    d_off = std::exp(-dt_us * r_phi);
}

}  // namespace qv
