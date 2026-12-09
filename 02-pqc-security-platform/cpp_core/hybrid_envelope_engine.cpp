// QShield PQC Enterprise v1.0 — Engine 5: IETF Hybrid X25519 + ML-KEM-768 + HKDF-SHA3-256 + AES-256-GCM
// Production Envelope Encryption & TLS 1.3 Post-Quantum Hybrid Handshake Benchmark.

#include "qshield_export.h"

#include <chrono>
#include <cstring>
#include <vector>

namespace {

constexpr int32_t HYBRID_X25519_PK_BYTES = 32;
constexpr int32_t HYBRID_X25519_SK_BYTES = 32;
constexpr int32_t HYBRID_MLKEM768_PK_BYTES = 1184;
constexpr int32_t HYBRID_MLKEM768_SK_BYTES = 2400;
constexpr int32_t HYBRID_MLKEM768_CT_BYTES = 1088;

constexpr int32_t HYBRID_PK_BYTES = HYBRID_X25519_PK_BYTES + HYBRID_MLKEM768_PK_BYTES;                         // 1216
constexpr int32_t HYBRID_SK_BYTES = HYBRID_X25519_SK_BYTES + HYBRID_X25519_PK_BYTES + HYBRID_MLKEM768_SK_BYTES; // 2464
constexpr int32_t HYBRID_NONCE_BYTES = 12;
constexpr int32_t HYBRID_TAG_BYTES = 16;

void derive_hybrid_dek(
    const uint8_t ss_mlkem[32],
    const uint8_t ss_x25519[32],
    const uint8_t eph_pk32[32],
    const uint8_t recip_x25519_pk32[32],
    const uint8_t* kem_ct, size_t kem_ct_len,
    uint8_t out_dek32[32]
) {
    // Domain-separated transcript salt binding classical share, recipient key, and ML-KEM ciphertext
    static constexpr char DOMAIN_SALT[] = "QShield-Hybrid-X25519-MLKEM768-v1";
    static constexpr char KDF_INFO[] = "QShield-AES256-GCM-DEK-v1";

    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x06U); // SHA3-256
    sp.absorb(reinterpret_cast<const uint8_t*>(DOMAIN_SALT), sizeof(DOMAIN_SALT) - 1U);
    sp.absorb(eph_pk32, 32);
    sp.absorb(recip_x25519_pk32, 32);
    sp.absorb(kem_ct, kem_ct_len);
    uint8_t salt32[32];
    sp.squeeze(salt32, 32);

    uint8_t ikm[64];
    std::memcpy(ikm, ss_mlkem, 32);
    std::memcpy(ikm + 32, ss_x25519, 32);

    qshield_internal::hkdf_sha3_256(
        salt32, 32,
        ikm, 64,
        reinterpret_cast<const uint8_t*>(KDF_INFO), sizeof(KDF_INFO) - 1U,
        out_dek32, 32
    );

    qshield_internal::ct_secure_zero(salt32, sizeof(salt32));
    qshield_internal::ct_secure_zero(ikm, sizeof(ikm));
}

void build_envelope_aad(
    const uint8_t eph_pk32[32],
    const uint8_t kem_ct1088[1088],
    const uint8_t nonce12[12],
    const uint8_t* user_aad, size_t user_aad_len,
    std::vector<uint8_t>& full_aad
) {
    static constexpr uint8_t HEADER[6] = {'Q', 'S', 'E', 'N', 'V', '1'};
    full_aad.resize(6U + 32U + 1088U + 12U + user_aad_len);
    size_t off = 0U;
    std::memcpy(full_aad.data() + off, HEADER, 6U); off += 6U;
    std::memcpy(full_aad.data() + off, eph_pk32, 32U); off += 32U;
    std::memcpy(full_aad.data() + off, kem_ct1088, 1088U); off += 1088U;
    std::memcpy(full_aad.data() + off, nonce12, 12U); off += 12U;
    if (user_aad && user_aad_len > 0U) {
        std::memcpy(full_aad.data() + off, user_aad, user_aad_len);
    }
}

} // namespace

// ============================================================================
// Public C ABI Exports (Engine 5: Hybrid Envelope & TLS 1.3 Handshake Bench)
// ============================================================================

QS_API int32_t qs_hybrid_sizes(
    int32_t* pk_bytes, int32_t* sk_bytes,
    int32_t* eph_pk_bytes, int32_t* kem_ct_bytes,
    int32_t* nonce_bytes, int32_t* tag_bytes
) {
    if (pk_bytes) *pk_bytes = HYBRID_PK_BYTES;
    if (sk_bytes) *sk_bytes = HYBRID_SK_BYTES;
    if (eph_pk_bytes) *eph_pk_bytes = HYBRID_X25519_PK_BYTES;
    if (kem_ct_bytes) *kem_ct_bytes = HYBRID_MLKEM768_CT_BYTES;
    if (nonce_bytes) *nonce_bytes = HYBRID_NONCE_BYTES;
    if (tag_bytes) *tag_bytes = HYBRID_TAG_BYTES;
    return QS_OK;
}

QS_API int32_t qs_hybrid_keygen(
    const uint8_t* seed96_opt,
    uint8_t* pk, int32_t pk_cap,
    uint8_t* sk, int32_t sk_cap
) {
    if (!pk || !sk) return QS_ERR_INVALID_ARG;
    if (pk_cap < HYBRID_PK_BYTES || sk_cap < HYBRID_SK_BYTES) return QS_ERR_BUFFER_TOO_SMALL;

    uint8_t seed[96];
    if (seed96_opt) {
        std::memcpy(seed, seed96_opt, 96);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(seed, 96);
        if (rc != QS_OK) return rc;
    }

    // X25519 keypair -> pk[0..31], sk[0..31] (sk) || sk[32..63] (pk copy)
    int32_t rc = qshield_internal::x25519_keygen(seed, sk, pk);
    if (rc != QS_OK) {
        qshield_internal::ct_secure_zero(seed, sizeof(seed));
        return rc;
    }
    std::memcpy(sk + 32, pk, 32);

    // ML-KEM-768 keypair -> pk[32..1215], sk[64..2463]
    rc = qs_mlkem_keygen(
        768,
        seed + 32,
        pk + 32, HYBRID_MLKEM768_PK_BYTES,
        sk + 64, HYBRID_MLKEM768_SK_BYTES
    );

    qshield_internal::ct_secure_zero(seed, sizeof(seed));
    return rc;
}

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
) {
    if (!recip_pk || recip_pk_len != HYBRID_PK_BYTES) return QS_ERR_INVALID_ARG;
    if (!out_eph_pk32 || !out_kem_ct1088 || !out_nonce12 || !out_tag16) return QS_ERR_INVALID_ARG;
    if (pt_len > 0U && (!pt || !out_ct)) return QS_ERR_INVALID_ARG;
    if (aad_len > 0U && !aad) return QS_ERR_INVALID_ARG;

    uint8_t rand_buf[76];
    if (rand76_opt) {
        std::memcpy(rand_buf, rand76_opt, 76);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(rand_buf, 76);
        if (rc != QS_OK) return rc;
    }

    const uint8_t* recip_x25519_pk = recip_pk;
    const uint8_t* recip_mlkem_pk = recip_pk + 32;

    uint8_t eph_sk[32];
    int32_t rc = qshield_internal::x25519_keygen(rand_buf, eph_sk, out_eph_pk32);
    if (rc != QS_OK) {
        qshield_internal::ct_secure_zero(rand_buf, sizeof(rand_buf));
        qshield_internal::ct_secure_zero(eph_sk, sizeof(eph_sk));
        return rc;
    }

    uint8_t ss_x25519[32];
    rc = qshield_internal::x25519_shared_secret(eph_sk, recip_x25519_pk, ss_x25519);
    if (rc != QS_OK) {
        qshield_internal::ct_secure_zero(rand_buf, sizeof(rand_buf));
        qshield_internal::ct_secure_zero(eph_sk, sizeof(eph_sk));
        return rc;
    }

    uint8_t ss_mlkem[32];
    rc = qs_mlkem_encaps(
        768,
        recip_mlkem_pk, HYBRID_MLKEM768_PK_BYTES,
        rand_buf + 32,
        out_kem_ct1088, HYBRID_MLKEM768_CT_BYTES,
        ss_mlkem
    );
    if (rc != QS_OK) {
        qshield_internal::ct_secure_zero(rand_buf, sizeof(rand_buf));
        qshield_internal::ct_secure_zero(eph_sk, sizeof(eph_sk));
        qshield_internal::ct_secure_zero(ss_x25519, sizeof(ss_x25519));
        return rc;
    }

    std::memcpy(out_nonce12, rand_buf + 64, 12);

    uint8_t dek32[32];
    derive_hybrid_dek(ss_mlkem, ss_x25519, out_eph_pk32, recip_x25519_pk,
                      out_kem_ct1088, HYBRID_MLKEM768_CT_BYTES, dek32);

    std::vector<uint8_t> full_aad;
    build_envelope_aad(out_eph_pk32, out_kem_ct1088, out_nonce12, aad, aad_len, full_aad);

    rc = qshield_internal::aes256_gcm_encrypt(
        dek32,
        out_nonce12, 12U,
        full_aad.data(), full_aad.size(),
        pt, pt_len,
        out_ct, out_tag16
    );

    qshield_internal::ct_secure_zero(rand_buf, sizeof(rand_buf));
    qshield_internal::ct_secure_zero(eph_sk, sizeof(eph_sk));
    qshield_internal::ct_secure_zero(ss_x25519, sizeof(ss_x25519));
    qshield_internal::ct_secure_zero(ss_mlkem, sizeof(ss_mlkem));
    qshield_internal::ct_secure_zero(dek32, sizeof(dek32));
    return rc;
}

QS_API int32_t qs_hybrid_decrypt(
    const uint8_t* recip_sk, int32_t recip_sk_len,
    const uint8_t eph_pk32[32],
    const uint8_t kem_ct1088[1088],
    const uint8_t nonce12[12],
    const uint8_t tag16[16],
    const uint8_t* aad, size_t aad_len,
    const uint8_t* ct, size_t ct_len,
    uint8_t* out_pt
) {
    if (!recip_sk || recip_sk_len != HYBRID_SK_BYTES) return QS_ERR_INVALID_ARG;
    if (!eph_pk32 || !kem_ct1088 || !nonce12 || !tag16) return QS_ERR_INVALID_ARG;
    if (ct_len > 0U && (!ct || !out_pt)) return QS_ERR_INVALID_ARG;
    if (aad_len > 0U && !aad) return QS_ERR_INVALID_ARG;

    const uint8_t* recip_x25519_sk = recip_sk;
    const uint8_t* recip_x25519_pk = recip_sk + 32;
    const uint8_t* recip_mlkem_sk = recip_sk + 64;

    uint8_t ss_x25519[32];
    int32_t rc = qshield_internal::x25519_shared_secret(recip_x25519_sk, eph_pk32, ss_x25519);
    if (rc != QS_OK) {
        if (out_pt && ct_len > 0U) qshield_internal::ct_secure_zero(out_pt, ct_len);
        return QS_ERR_AUTH_FAILED;
    }

    uint8_t ss_mlkem[32];
    rc = qs_mlkem_decaps(768, recip_mlkem_sk, HYBRID_MLKEM768_SK_BYTES,
                         kem_ct1088, HYBRID_MLKEM768_CT_BYTES, ss_mlkem);
    if (rc != QS_OK) {
        if (out_pt && ct_len > 0U) qshield_internal::ct_secure_zero(out_pt, ct_len);
        qshield_internal::ct_secure_zero(ss_x25519, sizeof(ss_x25519));
        return QS_ERR_AUTH_FAILED;
    }

    uint8_t dek32[32];
    derive_hybrid_dek(ss_mlkem, ss_x25519, eph_pk32, recip_x25519_pk,
                      kem_ct1088, HYBRID_MLKEM768_CT_BYTES, dek32);

    std::vector<uint8_t> full_aad;
    build_envelope_aad(eph_pk32, kem_ct1088, nonce12, aad, aad_len, full_aad);

    rc = qshield_internal::aes256_gcm_decrypt(
        dek32,
        nonce12, 12U,
        full_aad.data(), full_aad.size(),
        ct, ct_len,
        tag16, out_pt
    );

    qshield_internal::ct_secure_zero(ss_x25519, sizeof(ss_x25519));
    qshield_internal::ct_secure_zero(ss_mlkem, sizeof(ss_mlkem));
    qshield_internal::ct_secure_zero(dek32, sizeof(dek32));
    return rc;
}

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
) {
    if (mode < 0 || mode > 2 || iterations <= 0) return QS_ERR_INVALID_ARG;
    const int32_t iters = iterations > 2000 ? 2000 : iterations;

    const int32_t kem_var = (mode == QS_TLS_MODE_X25519_MLKEM768) ? 768
                          : (mode == QS_TLS_MODE_X25519_MLKEM1024 ? 1024 : 0);
    int32_t kem_pk_len = 0, kem_sk_len = 0, kem_ct_len = 0;
    if (kem_var > 0) {
        qs_mlkem_sizes(kem_var, &kem_pk_len, &kem_sk_len, &kem_ct_len, nullptr);
    }

    std::vector<uint8_t> cli_kem_pk(static_cast<size_t>(kem_pk_len > 0 ? kem_pk_len : 1));
    std::vector<uint8_t> cli_kem_sk(static_cast<size_t>(kem_sk_len > 0 ? kem_sk_len : 1));
    std::vector<uint8_t> srv_kem_ct(static_cast<size_t>(kem_ct_len > 0 ? kem_ct_len : 1));

    uint8_t cli_x_sk[32], cli_x_pk[32], srv_x_sk[32], srv_x_pk[32];
    uint8_t srv_ss_x[32], cli_ss_x[32], srv_ss_kem[32] = {}, cli_ss_kem[32] = {};
    uint8_t seed_stream[160];
    const uint8_t bench_tag[] = "QShield-TLS13-Hybrid-Bench";

    const uint8_t record_pt[64] = {0x16, 0x03, 0x03, 0x00, 0x3C, 0x14, 0x00, 0x00};
    uint8_t record_ct[64], record_dec[64], record_tag[16];
    const uint8_t record_aad[5] = {0x17, 0x03, 0x03, 0x00, 0x50};
    const uint8_t record_iv[12] = {0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C};

    double sum_kg_us = 0.0;
    double sum_enc_us = 0.0;
    double sum_dec_us = 0.0;
    double sum_kdf_us = 0.0;
    int32_t ok_count = 0;

    using Clock = std::chrono::steady_clock;

    for (int32_t i = 0; i < iters; ++i) {
        uint8_t round_seed[32];
        std::memcpy(round_seed, bench_tag, sizeof(bench_tag) - 1U);
        round_seed[28] = static_cast<uint8_t>(i & 0xFF);
        round_seed[29] = static_cast<uint8_t>((i >> 8) & 0xFF);
        round_seed[30] = static_cast<uint8_t>(mode);
        round_seed[31] = 0xA5U;
        qshield_internal::shake256(round_seed, 32, seed_stream, sizeof(seed_stream));

        // 1. Client KeyShare generation (ClientHello)
        const auto t0 = Clock::now();
        qshield_internal::x25519_keygen(seed_stream, cli_x_sk, cli_x_pk);
        if (kem_var > 0) {
            qs_mlkem_keygen(kem_var, seed_stream + 32, cli_kem_pk.data(), kem_pk_len, cli_kem_sk.data(), kem_sk_len);
        }
        const auto t1 = Clock::now();

        // 2. Server KeyShare + Encaps (ServerHello)
        qshield_internal::x25519_keygen(seed_stream + 96, srv_x_sk, srv_x_pk);
        qshield_internal::x25519_shared_secret(srv_x_sk, cli_x_pk, srv_ss_x);
        if (kem_var > 0) {
            qs_mlkem_encaps(kem_var, cli_kem_pk.data(), kem_pk_len, seed_stream + 128,
                            srv_kem_ct.data(), kem_ct_len, srv_ss_kem);
        }
        const auto t2 = Clock::now();

        // 3. Client Decaps + ECDH
        qshield_internal::x25519_shared_secret(cli_x_sk, srv_x_pk, cli_ss_x);
        if (kem_var > 0) {
            qs_mlkem_decaps(kem_var, cli_kem_sk.data(), kem_sk_len,
                            srv_kem_ct.data(), kem_ct_len, cli_ss_kem);
        }
        const auto t3 = Clock::now();

        // 4. HKDF-SHA3-256 traffic key schedule + AES-256-GCM Finished record round-trip
        uint8_t srv_key[32], cli_key[32];
        const size_t ikm_len = (kem_var > 0) ? 64U : 32U;
        uint8_t srv_ikm[64], cli_ikm[64];
        std::memcpy(srv_ikm, srv_ss_x, 32);
        std::memcpy(cli_ikm, cli_ss_x, 32);
        if (kem_var > 0) {
            std::memcpy(srv_ikm + 32, srv_ss_kem, 32);
            std::memcpy(cli_ikm + 32, cli_ss_kem, 32);
        }
        const uint8_t tls_info[] = "tls13 derived hs traffic";
        qshield_internal::hkdf_sha3_256(nullptr, 0, srv_ikm, ikm_len, tls_info, sizeof(tls_info) - 1U, srv_key, 32);
        qshield_internal::hkdf_sha3_256(nullptr, 0, cli_ikm, ikm_len, tls_info, sizeof(tls_info) - 1U, cli_key, 32);

        qshield_internal::aes256_gcm_encrypt(srv_key, record_iv, 12, record_aad, 5, record_pt, 64, record_ct, record_tag);
        const int32_t dec_rc = qshield_internal::aes256_gcm_decrypt(cli_key, record_iv, 12, record_aad, 5, record_ct, 64, record_tag, record_dec);
        const auto t4 = Clock::now();

        if (dec_rc == QS_OK && qshield_internal::ct_memcmp_eq(record_pt, record_dec, 64)) {
            ++ok_count;
        }

        sum_kg_us  += std::chrono::duration<double, std::micro>(t1 - t0).count();
        sum_enc_us += std::chrono::duration<double, std::micro>(t2 - t1).count();
        sum_dec_us += std::chrono::duration<double, std::micro>(t3 - t2).count();
        sum_kdf_us += std::chrono::duration<double, std::micro>(t4 - t3).count();
    }

    const double inv = 1.0 / static_cast<double>(iters);
    const double kg_us = sum_kg_us * inv;
    const double enc_us = sum_enc_us * inv;
    const double dec_us = sum_dec_us * inv;
    const double kdf_us = sum_kdf_us * inv;

    if (out_client_keygen_us) *out_client_keygen_us = kg_us;
    if (out_server_encaps_us) *out_server_encaps_us = enc_us;
    if (out_client_decaps_us) *out_client_decaps_us = dec_us;
    if (out_kdf_aead_us) *out_kdf_aead_us = kdf_us;
    if (out_total_us) *out_total_us = kg_us + enc_us + dec_us + kdf_us;
    if (out_client_hello_bytes) *out_client_hello_bytes = 32 + kem_pk_len;
    if (out_server_hello_bytes) *out_server_hello_bytes = 32 + kem_ct_len;
    if (out_handshake_ok) *out_handshake_ok = (ok_count == iters) ? 1 : 0;

    return QS_OK;
}
