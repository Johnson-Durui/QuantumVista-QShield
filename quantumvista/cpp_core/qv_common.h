// Shared definitions for every QuantumVista engine.
//
// * QV_API marks a function exported from the library with C linkage.
// * QV_OMP(...) is an OpenMP pragma when the library is built with OpenMP
//   (build_native.py --openmp) and nothing otherwise, so a build without
//   OpenMP compiles without "unknown pragma" warnings.
// * Every exported function returns QV_OK (0) or one of the negative codes
//   below. The Python binding turns a negative code into an exception; it
//   never substitutes a result.

#pragma once

#include <cmath>
#include <cstddef>
#include <cstdint>

#if defined(_WIN32)
  #define QV_API extern "C" __declspec(dllexport)
#else
  #define QV_API extern "C" __attribute__((visibility("default")))
#endif

#if defined(_OPENMP)
  #include <omp.h>
  #if defined(_MSC_VER) && !defined(__clang__)
    #define QV_OMP(...) __pragma(__VA_ARGS__)
  #else
    #define QV_OMP(...) _Pragma(#__VA_ARGS__)
  #endif
#else
  #define QV_OMP(...)
#endif

constexpr int32_t QV_OK = 0;
constexpr int32_t QV_ERR_ARG = -1;      // null pointer, count, size or value out of range
// -2 and -3 are used by shor_ecdlp.cpp (curve not usable, point not on the curve)
constexpr int32_t QV_ERR_QUBIT = -4;    // qubit index outside [0, n) or repeated within one gate
constexpr int32_t QV_ERR_GATE = -5;     // gate code this engine does not implement
constexpr int32_t QV_ERR_NUMERIC = -6;  // a numerical step failed (non-finite value, no convergence)

namespace qv {

inline int thread_id() {
#if defined(_OPENMP)
    return omp_get_thread_num();
#else
    return 0;
#endif
}

inline int max_threads() {
#if defined(_OPENMP)
    return omp_get_max_threads();
#else
    return 1;
#endif
}

inline bool in_range(int32_t q, int32_t n) { return q >= 0 && q < n; }

inline bool finite(double x) { return std::isfinite(x); }

// Probability-like parameter in [lo, hi] and finite.
inline bool prob_ok(double p, double lo = 0.0, double hi = 1.0) { return std::isfinite(p) && p >= lo && p <= hi; }

}  // namespace qv
