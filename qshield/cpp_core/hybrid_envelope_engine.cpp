// QShield native core, part 5: the QSENV1 envelope.
// This is the project's own format, not an IETF or NIST standard (it is
// neither X-Wing nor HPKE). A message is encrypted to a recipient's X25519 and
// ML-KEM-768 keys: both shared secrets go through HKDF-SHA3-256 with a salt that
// binds the ephemeral key, the recipient key and the ML-KEM ciphertext, and the
// payload is sealed with AES-256-GCM. The header fields are authenticated as AAD.

#include "qshield_export.h"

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
