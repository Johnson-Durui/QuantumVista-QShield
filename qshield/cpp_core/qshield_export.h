// QShield native core: public C interface.
//
// Every function returns an int32_t status. Functions that answer a yes/no
// question (signature verification, key checks) return 1 for "valid",
// 0 for "invalid" and a negative QS_ERR_* code when the call itself is wrong.
// No function ever substitutes its own data for missing or malformed input.
#pragma once

#include <cstddef>
#include <cstdint>

#if defined(_WIN32)
#define QS_API extern "C" __declspec(dllexport)
#else
#define QS_API extern "C" __attribute__((visibility("default")))
#endif

// OpenMP is optional. Pragmas go through this macro so that builds without
// OpenMP (WebAssembly, macOS Apple Clang, release wheels) compile cleanly.
#if defined(_OPENMP)
#if defined(_MSC_VER) && !defined(__clang__)
#define QS_OMP(x) __pragma(omp x)
#else
#define QS_OMP_STR(x) #x
#define QS_OMP(x) _Pragma(QS_OMP_STR(omp x))
#endif
#else
#define QS_OMP(x)
#endif

// ---------------------------------------------------------------------------
// Status codes
// ---------------------------------------------------------------------------
constexpr int32_t QS_OK = 0;
constexpr int32_t QS_ERR_INVALID_ARG = -1;      // null pointer, wrong length, bad identifier
constexpr int32_t QS_ERR_BUFFER_TOO_SMALL = -2;
constexpr int32_t QS_ERR_AUTH_FAILED = -3;      // AEAD tag mismatch
constexpr int32_t QS_ERR_INTERNAL = -4;
constexpr int32_t QS_ERR_CRYPTO = -5;           // e.g. low-order X25519 point, signing gave up
constexpr int32_t QS_ERR_RNG = -6;              // the operating system did not deliver randomness
constexpr int32_t QS_ERR_INVALID_KEY = -7;      // key fails the checks of FIPS 203 / FIPS 204
constexpr int32_t QS_ERR_UNSUPPORTED = -8;      // e.g. no system randomness in this build

// ---------------------------------------------------------------------------
// Identifiers
// ---------------------------------------------------------------------------
// Hash functions (also the pre-hash identifiers for HashML-DSA / HashSLH-DSA).
constexpr int32_t QS_HASH_SHA2_224 = 1;
constexpr int32_t QS_HASH_SHA2_256 = 2;
constexpr int32_t QS_HASH_SHA2_384 = 3;
constexpr int32_t QS_HASH_SHA2_512 = 4;
constexpr int32_t QS_HASH_SHA2_512_224 = 5;
constexpr int32_t QS_HASH_SHA2_512_256 = 6;
constexpr int32_t QS_HASH_SHA3_224 = 7;
constexpr int32_t QS_HASH_SHA3_256 = 8;
constexpr int32_t QS_HASH_SHA3_384 = 9;
constexpr int32_t QS_HASH_SHA3_512 = 10;
constexpr int32_t QS_HASH_SHAKE_128 = 11;  // variable output length
constexpr int32_t QS_HASH_SHAKE_256 = 12;  // variable output length

// Signature interfaces (FIPS 204 section 5.2-5.4, FIPS 205 section 10).
constexpr int32_t QS_SIG_PURE = 0;         // M' = 0 || len(ctx) || ctx || M
constexpr int32_t QS_SIG_PREHASH = 1;      // M' = 1 || len(ctx) || ctx || OID(ph) || PH(M)
constexpr int32_t QS_SIG_INTERNAL = 2;     // the caller passes M' itself; ctx must be empty
constexpr int32_t QS_SIG_EXTERNAL_MU = 3;  // ML-DSA only: the caller passes the 64-byte mu

// SLH-DSA parameter sets (FIPS 205 table 2).
constexpr int32_t QS_SLHDSA_SHAKE_128F = 1280;
constexpr int32_t QS_SLHDSA_SHAKE_128S = 1281;
constexpr int32_t QS_SLHDSA_SHAKE_192F = 1920;
constexpr int32_t QS_SLHDSA_SHAKE_192S = 1921;
constexpr int32_t QS_SLHDSA_SHAKE_256F = 2560;
constexpr int32_t QS_SLHDSA_SHAKE_256S = 2561;
constexpr int32_t QS_SLHDSA_SHA2_128F = 11280;
constexpr int32_t QS_SLHDSA_SHA2_128S = 11281;
constexpr int32_t QS_SLHDSA_SHA2_192F = 11920;
constexpr int32_t QS_SLHDSA_SHA2_192S = 11921;
constexpr int32_t QS_SLHDSA_SHA2_256F = 12560;
constexpr int32_t QS_SLHDSA_SHA2_256S = 12561;

// ---------------------------------------------------------------------------
// Library information and randomness
// ---------------------------------------------------------------------------
// Writes a JSON description (version, build features, algorithms) and returns
// its length, or a negative error code.
QS_API int32_t qs_core_info(char* out_json, int32_t out_cap);
// Fills `out` from the operating system's generator. Returns QS_ERR_RNG on
// failure and QS_ERR_UNSUPPORTED in builds without one (WebAssembly).
QS_API int32_t qs_random_bytes(uint8_t* out, size_t len);

// ---------------------------------------------------------------------------
// Hash functions, MAC, KDF
// ---------------------------------------------------------------------------
QS_API int32_t qs_sha3_256(const uint8_t* in, size_t in_len, uint8_t out32[32]);
QS_API int32_t qs_sha3_512(const uint8_t* in, size_t in_len, uint8_t out64[64]);
QS_API int32_t qs_shake128(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);
QS_API int32_t qs_shake256(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);
// Any QS_HASH_* function. For fixed-length hashes out_len must equal the
// digest length; for SHAKE it may be any length.
QS_API int32_t qs_hash(int32_t alg, const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);
// The same hashes for a message whose length is given in bits. When the last byte is
// partial, its bits are the high bits for SHA-2 (FIPS 180-4) and the low bits for SHA-3
// and SHAKE (FIPS 202, appendix B), as in NIST's test vectors. Only SHAKE may be asked
// for a partial last output byte; its bits are the low bits and the rest are zero.
QS_API int32_t qs_hash_bits(int32_t alg, const uint8_t* in, uint64_t in_bits, uint8_t* out, uint64_t out_bits);
QS_API int32_t qs_hmac_sha3_256(const uint8_t* key, size_t key_len, const uint8_t* msg, size_t msg_len, uint8_t out32[32]);
QS_API int32_t qs_hmac_sha256(const uint8_t* key, size_t key_len, const uint8_t* msg, size_t msg_len, uint8_t out32[32]);
QS_API int32_t qs_hkdf_sha3_256(
    const uint8_t* salt, size_t salt_len,
    const uint8_t* ikm, size_t ikm_len,
    const uint8_t* info, size_t info_len,
    uint8_t* okm, size_t okm_len
);

// ---------------------------------------------------------------------------
// AES-256-GCM (SP 800-38D) and X25519 (RFC 7748)
// ---------------------------------------------------------------------------
QS_API int32_t qs_aes256_gcm_encrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* pt, size_t pt_len,
    uint8_t* ct,
    uint8_t tag16[16]
);
// On QS_ERR_AUTH_FAILED the plaintext buffer is zeroed.
QS_API int32_t qs_aes256_gcm_decrypt(
    const uint8_t key32[32],
    const uint8_t* iv, size_t iv_len,
    const uint8_t* aad, size_t aad_len,
    const uint8_t* ct, size_t ct_len,
    const uint8_t tag16[16],
    uint8_t* pt
);
// seed32_opt == nullptr draws a fresh private key from the system generator.
QS_API int32_t qs_x25519_keygen(const uint8_t* seed32_opt, uint8_t sk32[32], uint8_t pk32[32]);
// Returns QS_ERR_CRYPTO when the shared secret is all zero (low-order point).
QS_API int32_t qs_x25519_shared_secret(const uint8_t sk32[32], const uint8_t peer_pk32[32], uint8_t ss32[32]);

// ---------------------------------------------------------------------------
// ML-KEM (FIPS 203). variant: 512, 768 or 1024.
// ---------------------------------------------------------------------------
QS_API int32_t qs_mlkem_sizes(int32_t variant, int32_t* pk_bytes, int32_t* sk_bytes, int32_t* ct_bytes, int32_t* ss_bytes);
// seed64_opt = d || z (FIPS 203 ML-KEM.KeyGen_internal); nullptr = fresh randomness.
QS_API int32_t qs_mlkem_keygen(int32_t variant, const uint8_t* seed64_opt, uint8_t* pk, int32_t pk_cap, uint8_t* sk, int32_t sk_cap);
// rand32_opt = m (ML-KEM.Encaps_internal); nullptr = fresh randomness.
// Rejects encapsulation keys that fail the modulus check of FIPS 203 section 7.2.
QS_API int32_t qs_mlkem_encaps(int32_t variant, const uint8_t* pk, int32_t pk_len, const uint8_t* rand32_opt, uint8_t* ct, int32_t ct_cap, uint8_t ss32[32]);
// Rejects decapsulation keys that fail the hash check of FIPS 203 section 7.3.
QS_API int32_t qs_mlkem_decaps(int32_t variant, const uint8_t* sk, int32_t sk_len, const uint8_t* ct, int32_t ct_len, uint8_t ss32[32]);
// Input checks on their own: 1 = valid key, 0 = invalid key.
QS_API int32_t qs_mlkem_check_ek(int32_t variant, const uint8_t* pk, int32_t pk_len);
QS_API int32_t qs_mlkem_check_dk(int32_t variant, const uint8_t* sk, int32_t sk_len);

// ---------------------------------------------------------------------------
// ML-DSA (FIPS 204). variant: 44, 65 or 87.
// ---------------------------------------------------------------------------
QS_API int32_t qs_mldsa_sizes(int32_t variant, int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes);
QS_API int32_t qs_mldsa_keygen(int32_t variant, const uint8_t* seed32_opt, uint8_t* pk, int32_t pk_cap, uint8_t* sk, int32_t sk_cap);
// Pure ML-DSA with an empty context. rnd32_opt: nullptr = hedged (fresh
// randomness); 32 zero bytes = the deterministic variant.
QS_API int32_t qs_mldsa_sign(int32_t variant, const uint8_t* sk, int32_t sk_len, const uint8_t* msg, size_t msg_len, const uint8_t* rnd32_opt, uint8_t* sig, int32_t sig_cap, int32_t* out_sig_len);
QS_API int32_t qs_mldsa_verify(int32_t variant, const uint8_t* pk, int32_t pk_len, const uint8_t* msg, size_t msg_len, const uint8_t* sig, int32_t sig_len);
// Every interface of FIPS 204. mode: QS_SIG_*; ph: QS_HASH_* for QS_SIG_PREHASH, else 0.
// ctx_len <= 255. For QS_SIG_EXTERNAL_MU, msg is the 64-byte mu.
// Returns QS_ERR_INVALID_KEY for private keys whose s1 or s2 lies outside [-eta, eta].
QS_API int32_t qs_mldsa_sign_ex(int32_t variant, const uint8_t* sk, int32_t sk_len, int32_t mode, int32_t ph, const uint8_t* ctx, size_t ctx_len, const uint8_t* msg, size_t msg_len, const uint8_t* rnd32_opt, uint8_t* sig, int32_t sig_cap, int32_t* out_sig_len);
QS_API int32_t qs_mldsa_verify_ex(int32_t variant, const uint8_t* pk, int32_t pk_len, int32_t mode, int32_t ph, const uint8_t* ctx, size_t ctx_len, const uint8_t* msg, size_t msg_len, const uint8_t* sig, int32_t sig_len);

// ---------------------------------------------------------------------------
// SLH-DSA (FIPS 205), all twelve parameter sets (QS_SLHDSA_*).
// ---------------------------------------------------------------------------
QS_API int32_t qs_slhdsa_sizes(int32_t variant, int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes);
// seed = SK.seed || SK.prf || PK.seed (3n bytes); nullptr = fresh randomness.
QS_API int32_t qs_slhdsa_keygen(int32_t variant, const uint8_t* seed_opt, int32_t seed_len, uint8_t* pk, int32_t pk_cap, uint8_t* sk, int32_t sk_cap);
// opt_rand: nullptr with length 0 = fresh randomness (hedged); exactly n bytes
// otherwise (pass PK.seed for the deterministic variant). Any other length is an error.
QS_API int32_t qs_slhdsa_sign(int32_t variant, const uint8_t* sk, int32_t sk_len, const uint8_t* msg, size_t msg_len, const uint8_t* opt_rand, int32_t opt_rand_len, uint8_t* sig, int32_t sig_cap, int32_t* out_sig_len);
QS_API int32_t qs_slhdsa_verify(int32_t variant, const uint8_t* pk, int32_t pk_len, const uint8_t* msg, size_t msg_len, const uint8_t* sig, int32_t sig_len);
// mode: QS_SIG_PURE, QS_SIG_PREHASH or QS_SIG_INTERNAL.
QS_API int32_t qs_slhdsa_sign_ex(int32_t variant, const uint8_t* sk, int32_t sk_len, int32_t mode, int32_t ph, const uint8_t* ctx, size_t ctx_len, const uint8_t* msg, size_t msg_len, const uint8_t* opt_rand, int32_t opt_rand_len, uint8_t* sig, int32_t sig_cap, int32_t* out_sig_len);
QS_API int32_t qs_slhdsa_verify_ex(int32_t variant, const uint8_t* pk, int32_t pk_len, int32_t mode, int32_t ph, const uint8_t* ctx, size_t ctx_len, const uint8_t* msg, size_t msg_len, const uint8_t* sig, int32_t sig_len);

// ---------------------------------------------------------------------------
// QSENV1 envelope: this project's own format, not a standard.
// X25519 + ML-KEM-768, combined with HKDF-SHA3-256, payload in AES-256-GCM.
// ---------------------------------------------------------------------------
QS_API int32_t qs_hybrid_sizes(int32_t* pk_bytes, int32_t* sk_bytes, int32_t* eph_pk_bytes, int32_t* kem_ct_bytes, int32_t* nonce_bytes, int32_t* tag_bytes);
QS_API int32_t qs_hybrid_keygen(const uint8_t* seed96_opt, uint8_t* pk, int32_t pk_cap, uint8_t* sk, int32_t sk_cap);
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

// ---------------------------------------------------------------------------
// Bitcoin: SHA-256, RIPEMD-160, secp256k1, ECDSA (RFC 6979), BIP-340, BIP-341
// tweak, BIP-360 P2MR. secp256k1 arithmetic here is NOT constant time.
// ---------------------------------------------------------------------------
QS_API int32_t qs_sha256(const uint8_t* in, size_t in_len, uint8_t out32[32]);
QS_API int32_t qs_sha256d(const uint8_t* in, size_t in_len, uint8_t out32[32]);
QS_API int32_t qs_ripemd160(const uint8_t* in, size_t in_len, uint8_t out20[20]);
QS_API int32_t qs_hash160(const uint8_t* in, size_t in_len, uint8_t out20[20]);
QS_API int32_t qs_bip340_tagged_hash(const char* tag, const uint8_t* msg, size_t msg_len, uint8_t out32[32]);
QS_API int32_t qs_secp256k1_pubkey(const uint8_t seckey32[32], uint8_t out_compressed33[33], uint8_t out_uncompressed65[65], uint8_t out_xonly32[32]);
QS_API int32_t qs_secp256k1_taproot_tweak(const uint8_t internal_xonly32[32], const uint8_t* merkle_root32_opt, uint8_t out_output_xonly32[32], int32_t* out_parity);
// Deterministic ECDSA (RFC 6979, HMAC-SHA256), low-S, compact r || s.
QS_API int32_t qs_ecdsa_secp256k1_sign(const uint8_t seckey32[32], const uint8_t msghash32[32], uint8_t out_sig64[64]);
// Compact r || s. Bitcoin policy: high-S signatures are invalid.
QS_API int32_t qs_ecdsa_secp256k1_verify(const uint8_t* pubkey, int32_t pubkey_len, const uint8_t msghash32[32], const uint8_t sig64[64]);
// Strict DER as required by BIP-66, plus the low-S rule of BIP-146.
QS_API int32_t qs_ecdsa_secp256k1_verify_der(const uint8_t* pubkey, int32_t pubkey_len, const uint8_t msghash32[32], const uint8_t* der, int32_t der_len);
QS_API int32_t qs_ecdsa_sig_to_der(const uint8_t sig64[64], uint8_t* out_der, int32_t der_cap, int32_t* out_der_len);
// BIP-340 with a 32-byte message (aux32_opt == nullptr draws fresh randomness).
QS_API int32_t qs_bip340_schnorr_sign(const uint8_t seckey32[32], const uint8_t msg32[32], const uint8_t* aux32_opt, uint8_t out_sig64[64]);
QS_API int32_t qs_bip340_schnorr_verify(const uint8_t xonly32[32], const uint8_t msg32[32], const uint8_t sig64[64]);
// BIP-340 with a message of any length (test vectors 15 to 18).
QS_API int32_t qs_bip340_sign_msg(const uint8_t seckey32[32], const uint8_t* msg, size_t msg_len, const uint8_t aux32[32], uint8_t out_sig64[64]);
QS_API int32_t qs_bip340_verify_msg(const uint8_t xonly32[32], const uint8_t* msg, size_t msg_len, const uint8_t sig64[64]);
// BIP-341 tagged hashes for script trees: TapLeaf(leaf_version || compact_size(len) || script)
// and TapBranch(min(a, b) || max(a, b)).
QS_API int32_t qs_tapleaf_hash(int32_t leaf_version, const uint8_t* script, size_t script_len, uint8_t out32[32]);
QS_API int32_t qs_tapbranch_hash(const uint8_t a32[32], const uint8_t b32[32], uint8_t out32[32]);
// BIP-360 (P2MR, draft 0.13.0) script-path check: recomputes the Merkle root from
// the leaf script and the control block (1 + 32m bytes, m <= 128, lowest bit of
// c[0] set) and compares it with the 32-byte witness program.
// Returns 1 if they match, 0 if not, QS_ERR_INVALID_ARG for a malformed control block.
QS_API int32_t qs_p2mr_root_from_control(const uint8_t* script, size_t script_len, const uint8_t* control, size_t control_len, uint8_t out_root32[32]);
QS_API int32_t qs_p2mr_verify_control_block(const uint8_t program32[32], const uint8_t* script, size_t script_len, const uint8_t* control, size_t control_len);

// ---------------------------------------------------------------------------
// Dual witness: this project's own experiment, not part of any BIP.
// A 32-byte commitment binds BOTH keys (x-only Schnorr key and the
// post-quantum public key); a spend needs a valid Schnorr signature AND a
// valid ML-DSA / SLH-DSA signature over the same anchor.
// pqc_alg: ML-DSA variant (44/65/87) or a QS_SLHDSA_* identifier.
// ---------------------------------------------------------------------------
QS_API int32_t qs_dualsig_pqc_sizes(int32_t pqc_alg, int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes);
QS_API int32_t qs_dualsig_commitment(int32_t pqc_alg, const uint8_t xonly32[32], const uint8_t* pqc_pk, int32_t pqc_pk_len, uint8_t out32[32]);
QS_API int32_t qs_dualsig_sign(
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
QS_API int32_t qs_dualsig_verify(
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

// ============================================================================
// Internal primitives shared between translation units (not exported).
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
    void absorb_bits(uint8_t last, unsigned bits);  // the last 1 to 7 bits of a message
    void finalize();
    void squeeze(uint8_t* out, size_t len);
};

void keccak_f1600(uint64_t state[25]);
void sha3_224(const uint8_t* in, size_t in_len, uint8_t out28[28]);
void sha3_256(const uint8_t* in, size_t in_len, uint8_t out32[32]);
void sha3_384(const uint8_t* in, size_t in_len, uint8_t out48[48]);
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

// SHA-2 family (FIPS 180-4), streaming.
struct Sha256 {
    uint32_t h[8];
    uint8_t buf[64];
    uint64_t total;
    size_t blen;
    void init();       // SHA-256
    void init224();    // SHA-224
    void update(const uint8_t* data, size_t len);
    void finish(uint8_t* out, size_t out_len);  // out_len <= 32
    void finish_bits(uint8_t last, unsigned bits, uint8_t* out, size_t out_len);  // 0 to 7 more bits
};
struct Sha512 {
    uint64_t h[8];
    uint8_t buf[128];
    uint64_t total;
    size_t blen;
    void init();        // SHA-512
    void init384();     // SHA-384
    void init512_224(); // SHA-512/224
    void init512_256(); // SHA-512/256
    void update(const uint8_t* data, size_t len);
    void finish(uint8_t* out, size_t out_len);  // out_len <= 64
    void finish_bits(uint8_t last, unsigned bits, uint8_t* out, size_t out_len);  // 0 to 7 more bits
};
void sha256(const uint8_t* in, size_t len, uint8_t out32[32]);
void sha512(const uint8_t* in, size_t len, uint8_t out64[64]);
void hmac_sha256(const uint8_t* key, size_t key_len, const uint8_t* msg, size_t msg_len, uint8_t out32[32]);
// HMAC over two concatenated message parts (avoids copying long messages).
void hmac_sha256_2(const uint8_t* key, size_t key_len, const uint8_t* m1, size_t l1, const uint8_t* m2, size_t l2, const uint8_t* m3, size_t l3, uint8_t out32[32]);
void hmac_sha512_2(const uint8_t* key, size_t key_len, const uint8_t* m1, size_t l1, const uint8_t* m2, size_t l2, const uint8_t* m3, size_t l3, uint8_t out64[64]);

// Generic hash used by qs_hash and by the pre-hash signature modes.
// Returns false for an unknown identifier or a wrong output length.
bool hash_any(int32_t alg, const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);
// Pre-hash parameters: DER-encoded OID (11 bytes) and the digest length
// FIPS 204 / FIPS 205 prescribe (SHAKE128: 32 bytes, SHAKE256: 64 bytes).
bool prehash_params(int32_t alg, const uint8_t** oid11, size_t* digest_len);

// Builds the prefix of M' for the pure and pre-hash interfaces:
//   pure:    0x00 || len(ctx) || ctx
//   prehash: 0x01 || len(ctx) || ctx || OID || PH(msg)
// For QS_SIG_INTERNAL the prefix is empty. `prefix` must hold 512 bytes.
// On success *use_msg tells whether the raw message follows the prefix.
int32_t build_message_prefix(int32_t mode, int32_t ph, const uint8_t* ctx, size_t ctx_len,
                             const uint8_t* msg, size_t msg_len,
                             uint8_t prefix[512], size_t* prefix_len, bool* use_msg);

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
