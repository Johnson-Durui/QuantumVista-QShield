// QShield PQC Enterprise v1.0 — Engine 6: Shor/Grover Quantum Threat Estimator
// & AVX2+OpenMP High-Throughput Multi-Pattern CBOM Byte Scanner.

#include "qshield_export.h"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#if defined(__AVX2__)
#include <immintrin.h>
#endif

#ifdef _OPENMP
#include <omp.h>
#endif

namespace {

std::string normalize_algo_key(const char* raw) {
    std::string out;
    if (!raw) return out;
    for (const unsigned char* p = reinterpret_cast<const unsigned char*>(raw); *p != 0U; ++p) {
        if (std::isalnum(*p)) {
            out.push_back(static_cast<char>(std::toupper(*p)));
        }
    }
    return out;
}

void copy_cstr(char dst[64], const char* src) {
    std::snprintf(dst, 64, "%s", src ? src : "");
}

struct ThreatProfile {
    const char* key;
    int32_t classical_bits;
    int32_t quantum_bits;
    int32_t risk_level;      // 3=CRITICAL, 2=HIGH, 1=MEDIUM, 0=SAFE
    int32_t shor_vulnerable;
    int32_t grover_impacted;
    double logical_qubits;
    double phys_2021;
    double phys_2025;
    double break_hours;
    const char* attack_model;
    const char* recommended_pqc;
};

constexpr ThreatProfile PROFILES[] = {
    {"RSA1024", 80,  0, 3, 1, 0, 2050.0, 3.5e6,  3.2e5,  1.2,  "Shor Factoring (Gidney-Ekera 2021/2025)", "ML-KEM-768 / ML-DSA-65"},
    {"RSA2048", 112, 0, 3, 1, 0, 4098.0, 2.0e7,  1.0e6,  8.0,  "Shor Factoring (Gidney-Ekera 2021/2025)", "ML-KEM-768 / ML-DSA-65"},
    {"RSA3072", 128, 0, 3, 1, 0, 6146.0, 4.8e7,  2.1e6,  24.0, "Shor Factoring (Gidney-Ekera 2021/2025)", "ML-KEM-768 / ML-DSA-65"},
    {"RSA4096", 140, 0, 3, 1, 0, 8194.0, 9.2e7,  3.8e6,  56.0, "Shor Factoring (Gidney-Ekera 2021/2025)", "ML-KEM-1024 / ML-DSA-87"},
    {"DH2048",  112, 0, 3, 1, 0, 4098.0, 2.0e7,  1.1e6,  8.5,  "Shor Discrete Log (Gidney-Ekera 2021)",   "X25519+ML-KEM-768"},
    {"DSA2048", 112, 0, 3, 1, 0, 4098.0, 2.0e7,  1.1e6,  8.5,  "Shor Discrete Log (Gidney-Ekera 2021)",   "ML-DSA-65"},
    {"ECDSAP256", 128, 0, 2, 1, 0, 2330.0, 6.9e6, 5.5e5, 2.5,  "Shor ECDLP (Roetteler / Litinski 2023)",  "ML-DSA-65"},
    {"ECP256",    128, 0, 2, 1, 0, 2330.0, 6.9e6, 5.5e5, 2.5,  "Shor ECDLP (Roetteler / Litinski 2023)",  "X25519+ML-KEM-768 / ML-DSA-65"},
    {"P256",      128, 0, 2, 1, 0, 2330.0, 6.9e6, 5.5e5, 2.5,  "Shor ECDLP (Roetteler / Litinski 2023)",  "X25519+ML-KEM-768 / ML-DSA-65"},
    {"ECDSAP384", 192, 0, 2, 1, 0, 3484.0, 1.4e7, 1.0e6, 8.5,  "Shor ECDLP (Roetteler / Litinski 2023)",  "ML-DSA-87"},
    {"ECDSAP521", 256, 0, 2, 1, 0, 4719.0, 2.4e7, 1.6e6, 20.0, "Shor ECDLP (Roetteler / Litinski 2023)",  "ML-DSA-87"},
    {"ED25519",   128, 0, 2, 1, 0, 2330.0, 6.8e6, 5.2e5, 2.4,  "Shor ECDLP Curve25519 (Litinski 2023)",   "ML-DSA-65 / SLH-DSA-128f"},
    {"X25519",    128, 0, 2, 1, 0, 2330.0, 6.8e6, 5.2e5, 2.4,  "Shor ECDLP Curve25519 (Litinski 2023)",   "HYBRID-X25519-ML-KEM-768"},
    {"MD5",       64,  0, 3, 0, 1, 512.0,  1.0e5, 5.0e4, 0.01, "Classically Broken + Grover Collision",   "SHA3-256 / SHA-256"},
    {"SHA1",      80,  0, 3, 0, 1, 800.0,  2.5e5, 1.2e5, 0.05, "Classically Broken (SHAttered) + Grover", "SHA3-256 / SHA-256"},
    {"3DES",      112, 56, 3, 0, 1, 2200.0, 5.0e6, 1.5e6, 72.0, "Sweet32 + Grover Key Search",             "AES-256-GCM"},
    {"RC4",       40,  0, 3, 0, 1, 400.0,  1.0e5, 5.0e4, 0.01, "Classically Broken Stream Cipher",        "AES-256-GCM"},
    {"AES128",    128, 64, 1, 0, 1, 2953.0, 2.0e8, 8.0e7, 1.0e9, "Grover Search (NIST MAXDEPTH Level 1)",  "AES-256-GCM (CNSA 2.0)"},
    {"AES192",    192, 96, 1, 0, 1, 4449.0, 3.5e8, 1.2e8, 1.0e18, "Grover Search (NIST Level 3)",          "AES-256-GCM"},
    {"AES256",    256, 128, 0, 0, 1, 6681.0, 6.0e8, 2.0e8, 1.0e28, "Grover-Resistant (CNSA 2.0 Compliant)", "AES-256-GCM (Compliant)"},
    {"SHA256",    256, 128, 0, 0, 1, 2400.0, 1.5e8, 5.0e7, 1.0e20, "Grover/BHT-Resistant Hash",             "SHA-256 / SHA3-256 (Compliant)"},
    {"SHA3256",   256, 128, 0, 0, 1, 3200.0, 2.0e8, 7.0e7, 1.0e20, "Keccak Sponge Quantum-Resistant",       "SHA3-256 (Compliant)"},
    {"MLKEM512",  128, 128, 0, 0, 0, 0.0,    0.0,   0.0,   0.0,    "NIST FIPS 203 MLWE (Level 1 Safe)",     "ML-KEM-768 (Upgrade Optional)"},
    {"MLKEM768",  192, 192, 0, 0, 0, 0.0,    0.0,   0.0,   0.0,    "NIST FIPS 203 MLWE (Level 3 Safe)",     "ML-KEM-768 (Compliant)"},
    {"MLKEM1024", 256, 256, 0, 0, 0, 0.0,    0.0,   0.0,   0.0,    "NIST FIPS 203 MLWE (Level 5 CNSA 2.0)", "ML-KEM-1024 (Compliant)"},
    {"MLDSA44",   128, 128, 0, 0, 0, 0.0,    0.0,   0.0,   0.0,    "NIST FIPS 204 MLWE/MSIS (Level 2 Safe)","ML-DSA-65 (Recommended)"},
    {"MLDSA65",   192, 192, 0, 0, 0, 0.0,    0.0,   0.0,   0.0,    "NIST FIPS 204 MLWE/MSIS (Level 3 Safe)","ML-DSA-65 (Compliant)"},
    {"MLDSA87",   256, 256, 0, 0, 0, 0.0,    0.0,   0.0,   0.0,    "NIST FIPS 204 MLWE/MSIS (Level 5 Safe)","ML-DSA-87 (Compliant)"},
    {"SLHDSA128F", 128, 128, 0, 0, 0, 0.0,   0.0,   0.0,   0.0,    "NIST FIPS 205 Hash-Based (Level 1)",    "SLH-DSA-SHAKE-128f (Compliant)"},
    {"SLHDSA128S", 128, 128, 0, 0, 0, 0.0,   0.0,   0.0,   0.0,    "NIST FIPS 205 Hash-Based (Level 1)",    "SLH-DSA-SHAKE-128s (Compliant)"},
    {"SLHDSA256F", 256, 256, 0, 0, 0, 0.0,   0.0,   0.0,   0.0,    "NIST FIPS 205 Hash-Based (Level 5)",    "SLH-DSA-SHAKE-256f (Compliant)"},
    {"HYBRID",     192, 192, 0, 0, 0, 0.0,   0.0,   0.0,   0.0,    "IETF Hybrid X25519+ML-KEM-768 Safe",    "HYBRID-X25519-ML-KEM-768 (Compliant)"}
};

inline uint8_t to_lower_ascii(uint8_t c) {
    return (c >= 'A' && c <= 'Z') ? static_cast<uint8_t>(c + 32U) : c;
}

inline bool match_at(const uint8_t* data, const uint8_t* pat, int32_t plen, bool ci) {
    if (!ci) {
        return std::memcmp(data, pat, static_cast<size_t>(plen)) == 0;
    }
    for (int32_t i = 0; i < plen; ++i) {
        if (to_lower_ascii(data[i]) != pat[i]) return false;
    }
    return true;
}

struct ScanHit {
    int32_t pattern_idx;
    int64_t offset;
    int32_t line;
};

} // namespace

// ============================================================================
// Public C ABI Exports (Engine 6: Threat Estimator & CBOM Multi-Pattern Scanner)
// ============================================================================

QS_API int32_t qs_estimate_quantum_threat(
    const char* algo_name,
    double data_shelf_life_years,
    double migration_years,
    double crqc_horizon_years,
    QsThreatResult* out_result
) {
    if (!algo_name || !out_result) return QS_ERR_INVALID_ARG;

    const double x = data_shelf_life_years < 0.0 ? 0.0 : data_shelf_life_years;
    const double y = migration_years < 0.0 ? 0.0 : migration_years;
    const double z = crqc_horizon_years <= 0.0 ? 10.0 : crqc_horizon_years;

    const std::string key = normalize_algo_key(algo_name);
    const ThreatProfile* matched = nullptr;

    for (const auto& prof : PROFILES) {
        if (key == prof.key) {
            matched = &prof;
            break;
        }
    }
    if (!matched) {
        // Substring fallback for composite algorithm names (e.g., "HYBRID-X25519-ML-KEM-768", "SLH-DSA-SHAKE-128f")
        if (key.find("HYBRID") != std::string::npos || (key.find("X25519") != std::string::npos && key.find("MLKEM") != std::string::npos)) {
            matched = &PROFILES[sizeof(PROFILES) / sizeof(PROFILES[0]) - 1];
        } else if (key.find("MLKEM1024") != std::string::npos) {
            matched = &PROFILES[24];
        } else if (key.find("MLKEM768") != std::string::npos) {
            matched = &PROFILES[23];
        } else if (key.find("MLKEM512") != std::string::npos) {
            matched = &PROFILES[22];
        } else if (key.find("MLDSA87") != std::string::npos) {
            matched = &PROFILES[27];
        } else if (key.find("MLDSA65") != std::string::npos) {
            matched = &PROFILES[26];
        } else if (key.find("MLDSA44") != std::string::npos) {
            matched = &PROFILES[25];
        } else if (key.find("SLHDSA") != std::string::npos && key.find("256") != std::string::npos) {
            matched = &PROFILES[30];
        } else if (key.find("SLHDSA") != std::string::npos && key.find("128S") != std::string::npos) {
            matched = &PROFILES[29];
        } else if (key.find("SLHDSA") != std::string::npos) {
            matched = &PROFILES[28];
        } else if (key.find("RSA") != std::string::npos) {
            matched = &PROFILES[1]; // default RSA-2048
        } else if (key.find("ECDSA") != std::string::npos || key.find("ECDH") != std::string::npos) {
            matched = &PROFILES[6]; // default ECDSA P-256
        } else if (key.find("AES256") != std::string::npos) {
            matched = &PROFILES[19];
        } else if (key.find("AES128") != std::string::npos) {
            matched = &PROFILES[17];
        } else if (key.find("SHA3") != std::string::npos) {
            matched = &PROFILES[21];
        } else if (key.find("SHA256") != std::string::npos) {
            matched = &PROFILES[20];
        } else if (key.find("SHA1") != std::string::npos) {
            matched = &PROFILES[14];
        } else {
            return QS_ERR_INVALID_ARG;
        }
    }

    const double margin = z - (x + y);
    const int32_t mosca_urgent = ((matched->shor_vulnerable != 0 || matched->risk_level >= 2) && (x + y > z)) ? 1 : 0;

    double urgency = 0.0;
    if (matched->risk_level == 0) {
        urgency = 5.0;
    } else if (matched->risk_level == 1) {
        urgency = (margin < 0.0) ? std::min(65.0, 35.0 + (-margin) * 4.0) : std::max(15.0, 35.0 - margin * 2.0);
    } else {
        const double base = (matched->risk_level == 3) ? 75.0 : 62.0;
        if (margin < 0.0) {
            urgency = std::min(100.0, base + (-margin) * 5.0);
        } else {
            urgency = std::max(30.0, base - margin * 3.5);
        }
    }

    out_result->logical_qubits = matched->logical_qubits;
    out_result->physical_qubits_2021 = matched->phys_2021;
    out_result->physical_qubits_2025 = matched->phys_2025;
    out_result->break_hours = matched->break_hours;
    out_result->mosca_margin_years = margin;
    out_result->urgency_score = urgency;
    out_result->classical_bits = matched->classical_bits;
    out_result->quantum_effective_bits = matched->quantum_bits;
    out_result->risk_level = matched->risk_level;
    out_result->shor_vulnerable = matched->shor_vulnerable;
    out_result->grover_impacted = matched->grover_impacted;
    out_result->mosca_urgent = mosca_urgent;
    copy_cstr(out_result->attack_model, matched->attack_model);
    copy_cstr(out_result->recommended_pqc, matched->recommended_pqc);
    return QS_OK;
}

QS_API int32_t qs_fast_scan_buffer(
    const uint8_t* data, size_t data_len,
    const char* const* patterns,
    const int32_t* pattern_lens,
    int32_t num_patterns,
    int32_t case_insensitive,
    int32_t* out_pattern_idx,
    int64_t* out_byte_offset,
    int32_t* out_line_number,
    int32_t max_matches,
    int32_t* out_total_found,
    double* out_mb_per_sec
) {
    if ((!data && data_len > 0U) || !patterns || !pattern_lens || num_patterns <= 0) {
        return QS_ERR_INVALID_ARG;
    }
    if (max_matches > 0 && (!out_pattern_idx || !out_byte_offset || !out_line_number)) {
        return QS_ERR_INVALID_ARG;
    }

    const bool ci = (case_insensitive != 0);
    std::vector<std::vector<uint8_t>> norm_pats(static_cast<size_t>(num_patterns));
    uint8_t first_char_lut[256] = {};

    for (int32_t p = 0; p < num_patterns; ++p) {
        if (!patterns[p] || pattern_lens[p] <= 0) return QS_ERR_INVALID_ARG;
        const int32_t plen = pattern_lens[p];
        norm_pats[static_cast<size_t>(p)].resize(static_cast<size_t>(plen));
        for (int32_t i = 0; i < plen; ++i) {
            const uint8_t c = static_cast<uint8_t>(patterns[p][i]);
            norm_pats[static_cast<size_t>(p)][static_cast<size_t>(i)] = ci ? to_lower_ascii(c) : c;
        }
        const uint8_t c0 = norm_pats[static_cast<size_t>(p)][0];
        first_char_lut[c0] = 1U;
        if (ci && c0 >= 'a' && c0 <= 'z') {
            first_char_lut[static_cast<uint8_t>(c0 - 32U)] = 1U;
        }
    }

    const auto t0 = std::chrono::steady_clock::now();

    // Build newline offset index for O(log L) exact line numbers across parallel chunks
    std::vector<size_t> newline_positions;
    newline_positions.reserve(data_len / 48U + 16U);
    {
        size_t i = 0U;
#if defined(__AVX2__)
        const __m256i vnl = _mm256_set1_epi8('\n');
        for (; i + 32U <= data_len; i += 32U) {
            const __m256i chunk = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(data + i));
            uint32_t mask = static_cast<uint32_t>(_mm256_movemask_epi8(_mm256_cmpeq_epi8(chunk, vnl)));
            while (mask != 0U) {
                unsigned long bit = 0;
#if defined(_MSC_VER)
                _BitScanForward(&bit, mask);
#else
                bit = static_cast<unsigned long>(__builtin_ctz(mask));
#endif
                newline_positions.push_back(i + static_cast<size_t>(bit));
                mask &= (mask - 1U);
            }
        }
#endif
        for (; i < data_len; ++i) {
            if (data[i] == '\n') newline_positions.push_back(i);
        }
    }

    const int32_t num_chunks = (data_len >= 65536U) ? 8 : 1;
    const size_t chunk_size = (data_len + static_cast<size_t>(num_chunks) - 1U) / static_cast<size_t>(num_chunks);
    std::vector<std::vector<ScanHit>> chunk_hits(static_cast<size_t>(num_chunks));

    #pragma omp parallel for schedule(static) if(num_chunks > 1)
    for (int32_t ch = 0; ch < num_chunks; ++ch) {
        const size_t start = static_cast<size_t>(ch) * chunk_size;
        const size_t end = (start + chunk_size < data_len) ? (start + chunk_size) : data_len;
        auto& local = chunk_hits[static_cast<size_t>(ch)];

        for (size_t pos = start; pos < end; ++pos) {
            if (first_char_lut[data[pos]] == 0U) continue;
            for (int32_t p = 0; p < num_patterns; ++p) {
                const int32_t plen = pattern_lens[p];
                if (pos + static_cast<size_t>(plen) > data_len) continue;
                if (match_at(data + pos, norm_pats[static_cast<size_t>(p)].data(), plen, ci)) {
                    const auto it = std::lower_bound(newline_positions.begin(), newline_positions.end(), pos);
                    const int32_t line_no = static_cast<int32_t>(it - newline_positions.begin()) + 1;
                    local.push_back(ScanHit{p, static_cast<int64_t>(pos), line_no});
                }
            }
        }
    }

    const auto t1 = std::chrono::steady_clock::now();
    const double secs = std::chrono::duration<double>(t1 - t0).count();
    const double safe_secs = secs > 1e-9 ? secs : 1e-9;

    int32_t total = 0;
    int32_t written = 0;
    for (int32_t ch = 0; ch < num_chunks; ++ch) {
        for (const auto& hit : chunk_hits[static_cast<size_t>(ch)]) {
            ++total;
            if (written < max_matches) {
                out_pattern_idx[written] = hit.pattern_idx;
                out_byte_offset[written] = hit.offset;
                out_line_number[written] = hit.line;
                ++written;
            }
        }
    }

    if (out_total_found) *out_total_found = total;
    if (out_mb_per_sec) *out_mb_per_sec = (static_cast<double>(data_len) / (1024.0 * 1024.0)) / safe_secs;
    return written;
}
