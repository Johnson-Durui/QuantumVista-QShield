#pragma once

#include <cstddef>
#include <cstdint>

#if defined(_WIN32)
#define QS_API extern "C" __declspec(dllexport)
#else
#define QS_API extern "C" __attribute__((visibility("default")))
#endif

// Standard QShield C ABI status codes
constexpr int32_t QS_OK = 0;
constexpr int32_t QS_ERR_INVALID_ARG = -1;
constexpr int32_t QS_ERR_BUFFER_TOO_SMALL = -2;
constexpr int32_t QS_ERR_AUTH_FAILED = -3;
constexpr int32_t QS_ERR_INTERNAL = -4;
constexpr int32_t QS_ERR_CRYPTO = -5;

// SLH-DSA variant identifiers (FIPS 205 SHAKE instantiations)
constexpr int32_t QS_SLHDSA_SHAKE_128F = 1280;
constexpr int32_t QS_SLHDSA_SHAKE_128S = 1281;
constexpr int32_t QS_SLHDSA_SHAKE_256F = 2560;

// Hybrid TLS 1.3 handshake benchmark modes
constexpr int32_t QS_TLS_MODE_X25519 = 0;
constexpr int32_t QS_TLS_MODE_X25519_MLKEM768 = 1;
constexpr int32_t QS_TLS_MODE_X25519_MLKEM1024 = 2;

// Threat estimator result struct (zero-padding standard-layout C ABI)
struct QsThreatResult {
    double logical_qubits;
    double physical_qubits_2021;
    double physical_qubits_2025;
    double break_hours;
    double mosca_margin_years;
    double urgency_score;
    int32_t classical_bits;
    int32_t quantum_effective_bits;
    int32_t risk_level;          // 3=CRITICAL, 2=HIGH, 1=MEDIUM, 0=SAFE
    int32_t shor_vulnerable;     // 1 or 0
    int32_t grover_impacted;     // 1 or 0
    int32_t mosca_urgent;        // 1 if X + Y > Z and algorithm is quantum-threatened
    char attack_model[64];
    char recommended_pqc[64];
};

static_assert(sizeof(QsThreatResult) == 6 * 8 + 6 * 4 + 128, "QsThreatResult ABI layout mismatch");

// ============================================================================
// Public C ABI Declarations across all 7 QShield C++20 Engines (v2.0.0)
// ============================================================================

// Engine Info & CSPRNG
QS_API int32_t qs_core_info(char* out_json, int32_t out_cap);
QS_API int32_t qs_random_bytes(uint8_t* out, size_t len);

// Engine 1: Keccak (FIPS 202), AES-256-GCM (FIPS 197 + SP 800-38D), X25519 (RFC 7748), HKDF-SHA3-256
QS_API int32_t qs_sha3_256(const uint8_t* in, size_t in_len, uint8_t out32[32]);
QS_API int32_t qs_sha3_512(const uint8_t* in, size_t in_len, uint8_t out64[64]);
QS_API int32_t qs_shake128(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);
QS_API int32_t qs_shake256(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);
QS_API int32_t qs_hkdf_sha3_256(
    const uint8_t* salt, size_t salt_len,
    const uint8_t* ikm, size_t ikm_len,
    const uint8_t* info, size_t info_len,
    uint8_t* okm, size_t okm_len
);
QS_API int32_t qs_aes256_gcm_encrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* pt, size_t pt_len,
    uint8_t* ct,
    uint8_t tag16[16]
);
QS_API int32_t qs_aes256_gcm_decrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* ct, size_t ct_len,
    const uint8_t tag16[16],
    uint8_t* pt
);
QS_API int32_t qs_x25519_keygen(const uint8_t* seed32_opt, uint8_t sk32[32], uint8_t pk32[32]);
QS_API int32_t qs_x25519_shared_secret(const uint8_t sk32[32], const uint8_t peer_pk32[32], uint8_t ss32[32]);

// Engine 2: ML-KEM (NIST FIPS 203: 512 / 768 / 1024)
QS_API int32_t qs_mlkem_sizes(
    int32_t variant,
    int32_t* pk_bytes, int32_t* sk_bytes,
    int32_t* ct_bytes, int32_t* ss_bytes
);
QS_API int32_t qs_mlkem_keygen(
    int32_t variant,
    const uint8_t* seed64_opt,
    uint8_t* pk, int32_t pk_cap,
    uint8_t* sk, int32_t sk_cap
);
QS_API int32_t qs_mlkem_encaps(
    int32_t variant,
    const uint8_t* pk, int32_t pk_len,
    const uint8_t* rand32_opt,
    uint8_t* ct, int32_t ct_cap,
    uint8_t ss32[32]
);
QS_API int32_t qs_mlkem_decaps(
    int32_t variant,
    const uint8_t* sk, int32_t sk_len,
    const uint8_t* ct, int32_t ct_len,
    uint8_t ss32[32]
);
QS_API int32_t qs_mlkem_batch_bench(
    int32_t variant,
    int32_t iterations,
    int32_t num_threads,
    double* out_keygen_ops_s,
    double* out_encaps_ops_s,
    double* out_decaps_ops_s,
    double* out_ntt_polys_s,
    double* out_avg_latency_us,
    int32_t* out_roundtrip_errors,
    int32_t* out_tamper_rejected
);

// Engine 3: ML-DSA (NIST FIPS 204: 44 / 65 / 87)
QS_API int32_t qs_mldsa_sizes(
    int32_t variant,
    int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes
);
QS_API int32_t qs_mldsa_keygen(
    int32_t variant,
    const uint8_t* seed32_opt,
    uint8_t* pk, int32_t pk_cap,
    uint8_t* sk, int32_t sk_cap
);
QS_API int32_t qs_mldsa_sign(
    int32_t variant,
    const uint8_t* sk, int32_t sk_len,
    const uint8_t* msg, size_t msg_len,
    const uint8_t* rnd32_opt,
    uint8_t* sig, int32_t sig_cap,
    int32_t* out_sig_len
);
QS_API int32_t qs_mldsa_verify(
    int32_t variant,
    const uint8_t* pk, int32_t pk_len,
    const uint8_t* msg, size_t msg_len,
    const uint8_t* sig, int32_t sig_len
);
QS_API int32_t qs_mldsa_batch_bench(
    int32_t variant,
    int32_t iterations,
    int32_t num_threads,
    double* out_keygen_ops_s,
    double* out_sign_ops_s,
    double* out_verify_ops_s,
    double* out_avg_sign_us,
    double* out_avg_verify_us,
    int32_t* out_valid_passed,
    int32_t* out_tamper_rejected
);

// Engine 4: SLH-DSA (NIST FIPS 205: SHAKE-128f / 128s / 256f)
QS_API int32_t qs_slhdsa_sizes(
    int32_t variant,
    int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes
);
QS_API int32_t qs_slhdsa_keygen(
    int32_t variant,
    const uint8_t* seed_opt, int32_t seed_len,
    uint8_t* pk, int32_t pk_cap,
    uint8_t* sk, int32_t sk_cap
);
QS_API int32_t qs_slhdsa_sign(
    int32_t variant,
    const uint8_t* sk, int32_t sk_len,
    const uint8_t* msg, size_t msg_len,
    const uint8_t* opt_rand, int32_t opt_rand_len,
    uint8_t* sig, int32_t sig_cap,
    int32_t* out_sig_len
);
QS_API int32_t qs_slhdsa_verify(
    int32_t variant,
    const uint8_t* pk, int32_t pk_len,
    const uint8_t* msg, size_t msg_len,
    const uint8_t* sig, int32_t sig_len
);
QS_API int32_t qs_slhdsa_bench(
    int32_t variant,
    int32_t iterations,
    int32_t num_threads,
    double* out_keygen_ms,
    double* out_sign_ms,
    double* out_verify_ms,
    int32_t* out_valid_passed,
    int32_t* out_tamper_rejected
);

// Engine 5: Hybrid X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM Envelope & TLS 1.3 Bench
QS_API int32_t qs_hybrid_sizes(
    int32_t* pk_bytes, int32_t* sk_bytes,
    int32_t* eph_pk_bytes, int32_t* kem_ct_bytes,
    int32_t* nonce_bytes, int32_t* tag_bytes
);
QS_API int32_t qs_hybrid_keygen(
    const uint8_t* seed96_opt,
    uint8_t* pk, int32_t pk_cap,
    uint8_t* sk, int32_t sk_cap
);
QS_API int32_t qs_hybrid_encrypt(
    const uint8_t* recip_pk, int32_t recip_pk_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* pt, size_t pt_len,
    const uint8_t* rand76_opt,
    uint8_t out_eph_pk32[32],
    uint8_t out_kem_ct1088[1088],
    uint8_t out_nonce12[12],
    uint8_t out_tag16[16],
    uint8_t* out_ct
);
QS_API int32_t qs_hybrid_decrypt(
    const uint8_t* recip_sk, int32_t recip_sk_len,
    const uint8_t eph_pk32[32],
    const uint8_t kem_ct1088[1088],
    const uint8_t nonce12[12],
    const uint8_t tag16[16],
    const uint8_t* aad, size_t aad_len,
    const uint8_t* ct, size_t ct_len,
    uint8_t* out_pt
);
QS_API int32_t qs_hybrid_tls_handshake_bench(
    int32_t mode,
    int32_t iterations,
    double* out_client_keygen_us,
    double* out_server_encaps_us,
    double* out_client_decaps_us,
    double* out_kdf_aead_us,
    double* out_total_us,
    int32_t* out_client_hello_bytes,
    int32_t* out_server_hello_bytes,
    int32_t* out_handshake_ok
);

// Engine 6: Quantum Threat Estimator & High-Speed CBOM Multi-Pattern Scanner
QS_API int32_t qs_estimate_quantum_threat(
    const char* algo_name,
    double data_shelf_life_years,
    double migration_years,
    double crqc_horizon_years,
    QsThreatResult* out_result
);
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
);

// Engine 7: Bitcoin secp256k1 / RFC 6979 ECDSA / BIP-340 Schnorr / BIP-341 TapTweak /
//           BIP-360 P2QRH Hybrid (Schnorr + ML-DSA / SLH-DSA, SHA3-256 anchor)
// P2QRH PQC algorithm identifiers reuse ML-DSA variants (44/65/87) and SLH-DSA codes (1280/1281/2560).
QS_API int32_t qs_sha256(const uint8_t* in, size_t in_len, uint8_t out32[32]);
QS_API int32_t qs_sha256d(const uint8_t* in, size_t in_len, uint8_t out32[32]);
QS_API int32_t qs_ripemd160(const uint8_t* in, size_t in_len, uint8_t out20[20]);
QS_API int32_t qs_hash160(const uint8_t* in, size_t in_len, uint8_t out20[20]);
QS_API int32_t qs_bip340_tagged_hash(const char* tag, const uint8_t* msg, size_t msg_len, uint8_t out32[32]);
QS_API int32_t qs_secp256k1_pubkey(
    const uint8_t seckey32[32],
    uint8_t out_compressed33[33],
    uint8_t out_uncompressed65[65],
    uint8_t out_xonly32[32]
);
QS_API int32_t qs_secp256k1_taproot_tweak(
    const uint8_t internal_xonly32[32],
    const uint8_t* merkle_root32_opt,
    uint8_t out_output_xonly32[32],
    int32_t* out_parity
);
QS_API int32_t qs_ecdsa_secp256k1_sign(const uint8_t seckey32[32], const uint8_t msghash32[32], uint8_t out_sig64[64]);
QS_API int32_t qs_ecdsa_secp256k1_verify(
    const uint8_t* pubkey, int32_t pubkey_len,
    const uint8_t msghash32[32],
    const uint8_t sig64[64]
);
QS_API int32_t qs_ecdsa_sig_to_der(const uint8_t sig64[64], uint8_t* out_der, int32_t der_cap, int32_t* out_der_len);
QS_API int32_t qs_bip340_schnorr_sign(
    const uint8_t seckey32[32],
    const uint8_t msg32[32],
    const uint8_t* aux32_opt,
    uint8_t out_sig64[64]
);
QS_API int32_t qs_bip340_schnorr_verify(const uint8_t xonly32[32], const uint8_t msg32[32], const uint8_t sig64[64]);
QS_API int32_t qs_p2qrh_pqc_sizes(int32_t pqc_alg, int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes);
QS_API int32_t qs_p2qrh_commitment(int32_t pqc_alg, const uint8_t* pqc_pk, int32_t pqc_pk_len, uint8_t out32[32]);
QS_API int32_t qs_p2qrh_hybrid_sign(
    int32_t pqc_alg,
    const uint8_t seckey32[32],
    const uint8_t* pqc_sk, int32_t pqc_sk_len,
    const uint8_t* pqc_pk, int32_t pqc_pk_len,
    const uint8_t sighash32[32],
    const uint8_t* aux32_opt,
    uint8_t out_xonly32[32],
    uint8_t out_commit32[32],
    uint8_t out_anchor32[32],
    uint8_t out_schnorr_sig64[64],
    uint8_t* out_pqc_sig, int32_t pqc_sig_cap,
    int32_t* out_pqc_sig_len
);
QS_API int32_t qs_p2qrh_hybrid_verify(
    int32_t pqc_alg,
    const uint8_t xonly32[32],
    const uint8_t* pqc_pk, int32_t pqc_pk_len,
    const uint8_t commit32[32],
    const uint8_t sighash32[32],
    const uint8_t schnorr_sig64[64],
    const uint8_t* pqc_sig, int32_t pqc_sig_len,
    int32_t* out_commit_ok,
    int32_t* out_classical_ok,
    int32_t* out_pqc_ok
);
QS_API int32_t qs_bitcoin_secp256k1_kat_selftest(
    int32_t* out_total,
    int32_t* out_passed,
    char* out_json, int32_t out_cap
);
QS_API int32_t qs_bitcoin_batch_bench(
    int32_t iterations,
    int32_t num_threads,
    double* out_keygen_us,
    double* out_ecdsa_sign_us,
    double* out_ecdsa_verify_us,
    double* out_schnorr_sign_us,
    double* out_schnorr_verify_us,
    double* out_sha256d_mb_s,
    double* out_parallel_verify_ops_s,
    int32_t* out_valid_passed,
    int32_t* out_tamper_rejected
);

// ============================================================================
// Internal Cross-Engine C++ Primitives (shared across translation units)
// ============================================================================
namespace qshield_internal {

struct KeccakSponge {
    uint64_t state[25];
    size_t rate;
    size_t pos;
    uint8_t domain;
    bool finalized;

    void init(size_t rate_bytes, uint8_t domain_sep);
    void absorb(const uint8_t* data, size_t len);
    void finalize();
    void squeeze(uint8_t* out, size_t len);
};

void keccak_f1600(uint64_t state[25]);
void sha3_256(const uint8_t* in, size_t in_len, uint8_t out32[32]);
void sha3_512(const uint8_t* in, size_t in_len, uint8_t out64[64]);
void shake128(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);
void shake256(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);
void hmac_sha3_256(const uint8_t* key, size_t key_len, const uint8_t* msg, size_t msg_len, uint8_t out32[32]);
int32_t hkdf_sha3_256(
    const uint8_t* salt, size_t salt_len,
    const uint8_t* ikm, size_t ikm_len,
    const uint8_t* info, size_t info_len,
    uint8_t* okm, size_t okm_len
);

int32_t aes256_gcm_encrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* pt, size_t pt_len,
    uint8_t* ct, uint8_t tag16[16]
);
int32_t aes256_gcm_decrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* ct, size_t ct_len,
    const uint8_t tag16[16], uint8_t* pt
);

int32_t x25519_keygen(const uint8_t* seed32_opt, uint8_t sk32[32], uint8_t pk32[32]);
int32_t x25519_shared_secret(const uint8_t sk32[32], const uint8_t peer_pk32[32], uint8_t ss32[32]);

int32_t fill_random_bytes(uint8_t* out, size_t len);
bool ct_memcmp_eq(const uint8_t* a, const uint8_t* b, size_t len);
void ct_secure_zero(void* ptr, size_t len);

} // namespace qshield_internal
