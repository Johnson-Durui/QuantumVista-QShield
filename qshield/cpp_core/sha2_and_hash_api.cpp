// SHA-2 family (FIPS 180-4): SHA-224, SHA-256, SHA-384, SHA-512, SHA-512/224,
// SHA-512/256; HMAC-SHA-256 and HMAC-SHA-512 (FIPS 198-1); a generic hash
// dispatcher; and the message prefix M' shared by ML-DSA and SLH-DSA
// (FIPS 204 algorithms 2 and 4, FIPS 205 algorithms 22 and 23).

#include "qshield_export.h"

#include <cstring>

namespace qshield_internal {

namespace {

inline uint32_t rotr32(uint32_t x, unsigned n) { return (x >> n) | (x << (32U - n)); }
inline uint64_t rotr64(uint64_t x, unsigned n) { return (x >> n) | (x << (64U - n)); }

inline uint32_t load_be32(const uint8_t* p) {
    return (static_cast<uint32_t>(p[0]) << 24) | (static_cast<uint32_t>(p[1]) << 16)
         | (static_cast<uint32_t>(p[2]) << 8) | static_cast<uint32_t>(p[3]);
}
inline uint64_t load_be64(const uint8_t* p) {
    uint64_t v = 0;
    for (int i = 0; i < 8; ++i) v = (v << 8) | static_cast<uint64_t>(p[i]);
    return v;
}
inline void store_be32(uint8_t* p, uint32_t v) {
    for (int i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>(v >> (24 - 8 * i));
}
inline void store_be64(uint8_t* p, uint64_t v) {
    for (int i = 0; i < 8; ++i) p[i] = static_cast<uint8_t>(v >> (56 - 8 * i));
}

constexpr uint32_t K256[64] = {
    0x428a2f98U, 0x71374491U, 0xb5c0fbcfU, 0xe9b5dba5U, 0x3956c25bU, 0x59f111f1U, 0x923f82a4U, 0xab1c5ed5U,
    0xd807aa98U, 0x12835b01U, 0x243185beU, 0x550c7dc3U, 0x72be5d74U, 0x80deb1feU, 0x9bdc06a7U, 0xc19bf174U,
    0xe49b69c1U, 0xefbe4786U, 0x0fc19dc6U, 0x240ca1ccU, 0x2de92c6fU, 0x4a7484aaU, 0x5cb0a9dcU, 0x76f988daU,
    0x983e5152U, 0xa831c66dU, 0xb00327c8U, 0xbf597fc7U, 0xc6e00bf3U, 0xd5a79147U, 0x06ca6351U, 0x14292967U,
    0x27b70a85U, 0x2e1b2138U, 0x4d2c6dfcU, 0x53380d13U, 0x650a7354U, 0x766a0abbU, 0x81c2c92eU, 0x92722c85U,
    0xa2bfe8a1U, 0xa81a664bU, 0xc24b8b70U, 0xc76c51a3U, 0xd192e819U, 0xd6990624U, 0xf40e3585U, 0x106aa070U,
    0x19a4c116U, 0x1e376c08U, 0x2748774cU, 0x34b0bcb5U, 0x391c0cb3U, 0x4ed8aa4aU, 0x5b9cca4fU, 0x682e6ff3U,
    0x748f82eeU, 0x78a5636fU, 0x84c87814U, 0x8cc70208U, 0x90befffaU, 0xa4506cebU, 0xbef9a3f7U, 0xc67178f2U
};

constexpr uint64_t K512[80] = {
    0x428a2f98d728ae22ULL, 0x7137449123ef65cdULL, 0xb5c0fbcfec4d3b2fULL, 0xe9b5dba58189dbbcULL,
    0x3956c25bf348b538ULL, 0x59f111f1b605d019ULL, 0x923f82a4af194f9bULL, 0xab1c5ed5da6d8118ULL,
    0xd807aa98a3030242ULL, 0x12835b0145706fbeULL, 0x243185be4ee4b28cULL, 0x550c7dc3d5ffb4e2ULL,
    0x72be5d74f27b896fULL, 0x80deb1fe3b1696b1ULL, 0x9bdc06a725c71235ULL, 0xc19bf174cf692694ULL,
    0xe49b69c19ef14ad2ULL, 0xefbe4786384f25e3ULL, 0x0fc19dc68b8cd5b5ULL, 0x240ca1cc77ac9c65ULL,
    0x2de92c6f592b0275ULL, 0x4a7484aa6ea6e483ULL, 0x5cb0a9dcbd41fbd4ULL, 0x76f988da831153b5ULL,
    0x983e5152ee66dfabULL, 0xa831c66d2db43210ULL, 0xb00327c898fb213fULL, 0xbf597fc7beef0ee4ULL,
    0xc6e00bf33da88fc2ULL, 0xd5a79147930aa725ULL, 0x06ca6351e003826fULL, 0x142929670a0e6e70ULL,
    0x27b70a8546d22ffcULL, 0x2e1b21385c26c926ULL, 0x4d2c6dfc5ac42aedULL, 0x53380d139d95b3dfULL,
    0x650a73548baf63deULL, 0x766a0abb3c77b2a8ULL, 0x81c2c92e47edaee6ULL, 0x92722c851482353bULL,
    0xa2bfe8a14cf10364ULL, 0xa81a664bbc423001ULL, 0xc24b8b70d0f89791ULL, 0xc76c51a30654be30ULL,
    0xd192e819d6ef5218ULL, 0xd69906245565a910ULL, 0xf40e35855771202aULL, 0x106aa07032bbd1b8ULL,
    0x19a4c116b8d2d0c8ULL, 0x1e376c085141ab53ULL, 0x2748774cdf8eeb99ULL, 0x34b0bcb5e19b48a8ULL,
    0x391c0cb3c5c95a63ULL, 0x4ed8aa4ae3418acbULL, 0x5b9cca4f7763e373ULL, 0x682e6ff3d6b2b8a3ULL,
    0x748f82ee5defb2fcULL, 0x78a5636f43172f60ULL, 0x84c87814a1f0ab72ULL, 0x8cc702081a6439ecULL,
    0x90befffa23631e28ULL, 0xa4506cebde82bde9ULL, 0xbef9a3f7b2c67915ULL, 0xc67178f2e372532bULL,
    0xca273eceea26619cULL, 0xd186b8c721c0c207ULL, 0xeada7dd6cde0eb1eULL, 0xf57d4f7fee6ed178ULL,
    0x06f067aa72176fbaULL, 0x0a637dc5a2c898a6ULL, 0x113f9804bef90daeULL, 0x1b710b35131c471bULL,
    0x28db77f523047d84ULL, 0x32caab7b40c72493ULL, 0x3c9ebe0a15c9bebcULL, 0x431d67c49c100d4cULL,
    0x4cc5d4becb3e42b6ULL, 0x597f299cfc657e2aULL, 0x5fcb6fab3ad6faecULL, 0x6c44198c4a475817ULL
};

void compress256(uint32_t h[8], const uint8_t* blk) {
    uint32_t w[64];
    for (int i = 0; i < 16; ++i) w[i] = load_be32(blk + 4 * i);
    for (int i = 16; i < 64; ++i) {
        const uint32_t s0 = rotr32(w[i - 15], 7) ^ rotr32(w[i - 15], 18) ^ (w[i - 15] >> 3);
        const uint32_t s1 = rotr32(w[i - 2], 17) ^ rotr32(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
    for (int i = 0; i < 64; ++i) {
        const uint32_t S1 = rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25);
        const uint32_t ch = (e & f) ^ (~e & g);
        const uint32_t t1 = hh + S1 + ch + K256[i] + w[i];
        const uint32_t S0 = rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22);
        const uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        const uint32_t t2 = S0 + maj;
        hh = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d;
    h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
}

void compress512(uint64_t h[8], const uint8_t* blk) {
    uint64_t w[80];
    for (int i = 0; i < 16; ++i) w[i] = load_be64(blk + 8 * i);
    for (int i = 16; i < 80; ++i) {
        const uint64_t s0 = rotr64(w[i - 15], 1) ^ rotr64(w[i - 15], 8) ^ (w[i - 15] >> 7);
        const uint64_t s1 = rotr64(w[i - 2], 19) ^ rotr64(w[i - 2], 61) ^ (w[i - 2] >> 6);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint64_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
    for (int i = 0; i < 80; ++i) {
        const uint64_t S1 = rotr64(e, 14) ^ rotr64(e, 18) ^ rotr64(e, 41);
        const uint64_t ch = (e & f) ^ (~e & g);
        const uint64_t t1 = hh + S1 + ch + K512[i] + w[i];
        const uint64_t S0 = rotr64(a, 28) ^ rotr64(a, 34) ^ rotr64(a, 39);
        const uint64_t maj = (a & b) ^ (a & c) ^ (b & c);
        const uint64_t t2 = S0 + maj;
        hh = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d;
    h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
}

}  // namespace

void Sha256::init() {
    static constexpr uint32_t iv[8] = {0x6a09e667U, 0xbb67ae85U, 0x3c6ef372U, 0xa54ff53aU,
                                       0x510e527fU, 0x9b05688cU, 0x1f83d9abU, 0x5be0cd19U};
    std::memcpy(h, iv, sizeof(h));
    total = 0;
    blen = 0;
}

void Sha256::init224() {
    static constexpr uint32_t iv[8] = {0xc1059ed8U, 0x367cd507U, 0x3070dd17U, 0xf70e5939U,
                                       0xffc00b31U, 0x68581511U, 0x64f98fa7U, 0xbefa4fa4U};
    std::memcpy(h, iv, sizeof(h));
    total = 0;
    blen = 0;
}

void Sha256::update(const uint8_t* data, size_t len) {
    if (len == 0) return;
    total += len;
    while (len > 0) {
        if (blen == 0 && len >= 64) {
            compress256(h, data);
            data += 64;
            len -= 64;
            continue;
        }
        size_t take = 64 - blen;
        if (take > len) take = len;
        std::memcpy(buf + blen, data, take);
        blen += take;
        data += take;
        len -= take;
        if (blen == 64) {
            compress256(h, buf);
            blen = 0;
        }
    }
}

void Sha256::finish(uint8_t* out, size_t out_len) { finish_bits(0, 0, out, out_len); }

void Sha256::finish_bits(uint8_t last, unsigned extra, uint8_t* out, size_t out_len) {
    const uint64_t bits = total * 8ULL + extra;
    buf[blen++] = static_cast<uint8_t>((last & (0xFF00U >> extra)) | (0x80U >> extra));
    if (blen > 56) {
        std::memset(buf + blen, 0, 64 - blen);
        compress256(h, buf);
        blen = 0;
    }
    std::memset(buf + blen, 0, 56 - blen);
    store_be64(buf + 56, bits);
    compress256(h, buf);
    uint8_t full[32];
    for (int i = 0; i < 8; ++i) store_be32(full + 4 * i, h[i]);
    std::memcpy(out, full, out_len > 32 ? 32 : out_len);
    ct_secure_zero(full, sizeof(full));
}

void Sha512::init() {
    static constexpr uint64_t iv[8] = {
        0x6a09e667f3bcc908ULL, 0xbb67ae8584caa73bULL, 0x3c6ef372fe94f82bULL, 0xa54ff53a5f1d36f1ULL,
        0x510e527fade682d1ULL, 0x9b05688c2b3e6c1fULL, 0x1f83d9abfb41bd6bULL, 0x5be0cd19137e2179ULL};
    std::memcpy(h, iv, sizeof(h));
    total = 0;
    blen = 0;
}

void Sha512::init384() {
    static constexpr uint64_t iv[8] = {
        0xcbbb9d5dc1059ed8ULL, 0x629a292a367cd507ULL, 0x9159015a3070dd17ULL, 0x152fecd8f70e5939ULL,
        0x67332667ffc00b31ULL, 0x8eb44a8768581511ULL, 0xdb0c2e0d64f98fa7ULL, 0x47b5481dbefa4fa4ULL};
    std::memcpy(h, iv, sizeof(h));
    total = 0;
    blen = 0;
}

void Sha512::init512_224() {
    static constexpr uint64_t iv[8] = {
        0x8c3d37c819544da2ULL, 0x73e1996689dcd4d6ULL, 0x1dfab7ae32ff9c82ULL, 0x679dd514582f9fcfULL,
        0x0f6d2b697bd44da8ULL, 0x77e36f7304c48942ULL, 0x3f9d85a86a1d36c8ULL, 0x1112e6ad91d692a1ULL};
    std::memcpy(h, iv, sizeof(h));
    total = 0;
    blen = 0;
}

void Sha512::init512_256() {
    static constexpr uint64_t iv[8] = {
        0x22312194fc2bf72cULL, 0x9f555fa3c84c64c2ULL, 0x2393b86b6f53b151ULL, 0x963877195940eabdULL,
        0x96283ee2a88effe3ULL, 0xbe5e1e2553863992ULL, 0x2b0199fc2c85b8aaULL, 0x0eb72ddc81c52ca2ULL};
    std::memcpy(h, iv, sizeof(h));
    total = 0;
    blen = 0;
}

void Sha512::update(const uint8_t* data, size_t len) {
    if (len == 0) return;
    total += len;
    while (len > 0) {
        if (blen == 0 && len >= 128) {
            compress512(h, data);
            data += 128;
            len -= 128;
            continue;
        }
        size_t take = 128 - blen;
        if (take > len) take = len;
        std::memcpy(buf + blen, data, take);
        blen += take;
        data += take;
        len -= take;
        if (blen == 128) {
            compress512(h, buf);
            blen = 0;
        }
    }
}

void Sha512::finish(uint8_t* out, size_t out_len) { finish_bits(0, 0, out, out_len); }

void Sha512::finish_bits(uint8_t last, unsigned extra, uint8_t* out, size_t out_len) {
    const uint64_t bits = total * 8ULL + extra;  // messages shorter than 2^61 bytes
    buf[blen++] = static_cast<uint8_t>((last & (0xFF00U >> extra)) | (0x80U >> extra));
    if (blen > 112) {
        std::memset(buf + blen, 0, 128 - blen);
        compress512(h, buf);
        blen = 0;
    }
    std::memset(buf + blen, 0, 120 - blen);
    store_be64(buf + 120, bits);
    compress512(h, buf);
    uint8_t full[64];
    for (int i = 0; i < 8; ++i) store_be64(full + 8 * i, h[i]);
    std::memcpy(out, full, out_len > 64 ? 64 : out_len);
    ct_secure_zero(full, sizeof(full));
}

void sha256(const uint8_t* in, size_t len, uint8_t out32[32]) {
    Sha256 c;
    c.init();
    c.update(in, len);
    c.finish(out32, 32);
}

void sha512(const uint8_t* in, size_t len, uint8_t out64[64]) {
    Sha512 c;
    c.init();
    c.update(in, len);
    c.finish(out64, 64);
}

void hmac_sha256_2(const uint8_t* key, size_t key_len, const uint8_t* m1, size_t l1, const uint8_t* m2, size_t l2,
                   const uint8_t* m3, size_t l3, uint8_t out32[32]) {
    uint8_t k0[64] = {};
    if (key_len > 64) {
        sha256(key, key_len, k0);
    } else if (key_len > 0) {
        std::memcpy(k0, key, key_len);
    }
    uint8_t pad[64];
    for (int i = 0; i < 64; ++i) pad[i] = static_cast<uint8_t>(k0[i] ^ 0x36);
    uint8_t inner[32];
    Sha256 c;
    c.init();
    c.update(pad, 64);
    if (l1) c.update(m1, l1);
    if (l2) c.update(m2, l2);
    if (l3) c.update(m3, l3);
    c.finish(inner, 32);
    for (int i = 0; i < 64; ++i) pad[i] = static_cast<uint8_t>(k0[i] ^ 0x5c);
    c.init();
    c.update(pad, 64);
    c.update(inner, 32);
    c.finish(out32, 32);
    ct_secure_zero(k0, sizeof(k0));
    ct_secure_zero(pad, sizeof(pad));
    ct_secure_zero(inner, sizeof(inner));
}

void hmac_sha256(const uint8_t* key, size_t key_len, const uint8_t* msg, size_t msg_len, uint8_t out32[32]) {
    hmac_sha256_2(key, key_len, msg, msg_len, nullptr, 0, nullptr, 0, out32);
}

void hmac_sha512_2(const uint8_t* key, size_t key_len, const uint8_t* m1, size_t l1, const uint8_t* m2, size_t l2,
                   const uint8_t* m3, size_t l3, uint8_t out64[64]) {
    uint8_t k0[128] = {};
    if (key_len > 128) {
        sha512(key, key_len, k0);
    } else if (key_len > 0) {
        std::memcpy(k0, key, key_len);
    }
    uint8_t pad[128];
    for (int i = 0; i < 128; ++i) pad[i] = static_cast<uint8_t>(k0[i] ^ 0x36);
    uint8_t inner[64];
    Sha512 c;
    c.init();
    c.update(pad, 128);
    if (l1) c.update(m1, l1);
    if (l2) c.update(m2, l2);
    if (l3) c.update(m3, l3);
    c.finish(inner, 64);
    for (int i = 0; i < 128; ++i) pad[i] = static_cast<uint8_t>(k0[i] ^ 0x5c);
    c.init();
    c.update(pad, 128);
    c.update(inner, 64);
    c.finish(out64, 64);
    ct_secure_zero(k0, sizeof(k0));
    ct_secure_zero(pad, sizeof(pad));
    ct_secure_zero(inner, sizeof(inner));
}

bool hash_any(int32_t alg, const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len) {
    if ((!in && in_len) || (!out && out_len)) return false;
    switch (alg) {
        case QS_HASH_SHA2_224: {
            if (out_len != 28) return false;
            Sha256 c; c.init224(); c.update(in, in_len); c.finish(out, 28);
            return true;
        }
        case QS_HASH_SHA2_256: {
            if (out_len != 32) return false;
            Sha256 c; c.init(); c.update(in, in_len); c.finish(out, 32);
            return true;
        }
        case QS_HASH_SHA2_384: {
            if (out_len != 48) return false;
            Sha512 c; c.init384(); c.update(in, in_len); c.finish(out, 48);
            return true;
        }
        case QS_HASH_SHA2_512: {
            if (out_len != 64) return false;
            Sha512 c; c.init(); c.update(in, in_len); c.finish(out, 64);
            return true;
        }
        case QS_HASH_SHA2_512_224: {
            if (out_len != 28) return false;
            Sha512 c; c.init512_224(); c.update(in, in_len); c.finish(out, 28);
            return true;
        }
        case QS_HASH_SHA2_512_256: {
            if (out_len != 32) return false;
            Sha512 c; c.init512_256(); c.update(in, in_len); c.finish(out, 32);
            return true;
        }
        case QS_HASH_SHA3_224:
            if (out_len != 28) return false;
            sha3_224(in, in_len, out);
            return true;
        case QS_HASH_SHA3_256:
            if (out_len != 32) return false;
            sha3_256(in, in_len, out);
            return true;
        case QS_HASH_SHA3_384:
            if (out_len != 48) return false;
            sha3_384(in, in_len, out);
            return true;
        case QS_HASH_SHA3_512:
            if (out_len != 64) return false;
            sha3_512(in, in_len, out);
            return true;
        case QS_HASH_SHAKE_128:
            shake128(in, in_len, out, out_len);
            return true;
        case QS_HASH_SHAKE_256:
            shake256(in, in_len, out, out_len);
            return true;
        default:
            return false;
    }
}

bool prehash_params(int32_t alg, const uint8_t** oid11, size_t* digest_len) {
    // DER encoding of the hash OIDs 2.16.840.1.101.3.4.2.x (FIPS 204 section 5.4).
    static constexpr uint8_t OIDS[12][11] = {
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x04},  // SHA-224
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x01},  // SHA-256
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x02},  // SHA-384
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x03},  // SHA-512
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x05},  // SHA-512/224
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x06},  // SHA-512/256
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x07},  // SHA3-224
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x08},  // SHA3-256
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x09},  // SHA3-384
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x0a},  // SHA3-512
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x0b},  // SHAKE128
        {0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x0c},  // SHAKE256
    };
    static constexpr size_t LENS[12] = {28, 32, 48, 64, 28, 32, 28, 32, 48, 64, 32, 64};
    if (alg < QS_HASH_SHA2_224 || alg > QS_HASH_SHAKE_256) return false;
    *oid11 = OIDS[alg - 1];
    *digest_len = LENS[alg - 1];
    return true;
}

int32_t build_message_prefix(int32_t mode, int32_t ph, const uint8_t* ctx, size_t ctx_len,
                             const uint8_t* msg, size_t msg_len,
                             uint8_t prefix[512], size_t* prefix_len, bool* use_msg) {
    if (ctx_len > 255 || (ctx_len && !ctx) || (msg_len && !msg)) return QS_ERR_INVALID_ARG;
    switch (mode) {
        case QS_SIG_PURE:
            if (ph != 0) return QS_ERR_INVALID_ARG;
            prefix[0] = 0x00;
            prefix[1] = static_cast<uint8_t>(ctx_len);
            if (ctx_len) std::memcpy(prefix + 2, ctx, ctx_len);
            *prefix_len = 2 + ctx_len;
            *use_msg = true;
            return QS_OK;
        case QS_SIG_PREHASH: {
            const uint8_t* oid = nullptr;
            size_t dlen = 0;
            if (!prehash_params(ph, &oid, &dlen)) return QS_ERR_INVALID_ARG;
            prefix[0] = 0x01;
            prefix[1] = static_cast<uint8_t>(ctx_len);
            if (ctx_len) std::memcpy(prefix + 2, ctx, ctx_len);
            size_t off = 2 + ctx_len;
            std::memcpy(prefix + off, oid, 11);
            off += 11;
            if (!hash_any(ph, msg, msg_len, prefix + off, dlen)) return QS_ERR_INVALID_ARG;
            *prefix_len = off + dlen;
            *use_msg = false;
            return QS_OK;
        }
        case QS_SIG_INTERNAL:
            if (ph != 0 || ctx_len != 0) return QS_ERR_INVALID_ARG;
            *prefix_len = 0;
            *use_msg = true;
            return QS_OK;
        default:
            return QS_ERR_INVALID_ARG;
    }
}

}  // namespace qshield_internal

QS_API int32_t qs_hash(int32_t alg, const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len) {
    return qshield_internal::hash_any(alg, in, in_len, out, out_len) ? QS_OK : QS_ERR_INVALID_ARG;
}

QS_API int32_t qs_hash_bits(int32_t alg, const uint8_t* in, uint64_t in_bits, uint8_t* out, uint64_t out_bits) {
    using namespace qshield_internal;
    if ((!in && in_bits) || (!out && out_bits)) return QS_ERR_INVALID_ARG;
    const size_t whole = static_cast<size_t>(in_bits / 8U), out_len = static_cast<size_t>((out_bits + 7U) / 8U);
    const unsigned extra = static_cast<unsigned>(in_bits % 8U);
    const uint8_t last = extra ? in[whole] : uint8_t{0};
    const auto sha2_small = [&](void (Sha256::*init)(), size_t n) -> int32_t {
        if (out_bits != n * 8U) return QS_ERR_INVALID_ARG;
        Sha256 c; (c.*init)(); c.update(in, whole); c.finish_bits(last, extra, out, n);
        return QS_OK;
    };
    const auto sha2_large = [&](void (Sha512::*init)(), size_t n) -> int32_t {
        if (out_bits != n * 8U) return QS_ERR_INVALID_ARG;
        Sha512 c; (c.*init)(); c.update(in, whole); c.finish_bits(last, extra, out, n);
        return QS_OK;
    };
    const auto sponge = [&](size_t rate, uint8_t domain, size_t n) -> int32_t {  // n = 0: extendable output
        if (n != 0 && out_bits != n * 8U) return QS_ERR_INVALID_ARG;
        KeccakSponge sp; sp.init(rate, domain); sp.absorb(in, whole);
        if (extra) sp.absorb_bits(last, extra);
        sp.squeeze(out, out_len);
        if (out_bits % 8U) out[out_len - 1U] &= static_cast<uint8_t>((1U << (out_bits % 8U)) - 1U);
        return QS_OK;
    };
    switch (alg) {
        case QS_HASH_SHA2_224: return sha2_small(&Sha256::init224, 28);
        case QS_HASH_SHA2_256: return sha2_small(&Sha256::init, 32);
        case QS_HASH_SHA2_384: return sha2_large(&Sha512::init384, 48);
        case QS_HASH_SHA2_512: return sha2_large(&Sha512::init, 64);
        case QS_HASH_SHA2_512_224: return sha2_large(&Sha512::init512_224, 28);
        case QS_HASH_SHA2_512_256: return sha2_large(&Sha512::init512_256, 32);
        case QS_HASH_SHA3_224: return sponge(144U, 0x06U, 28);
        case QS_HASH_SHA3_256: return sponge(136U, 0x06U, 32);
        case QS_HASH_SHA3_384: return sponge(104U, 0x06U, 48);
        case QS_HASH_SHA3_512: return sponge(72U, 0x06U, 64);
        case QS_HASH_SHAKE_128: return sponge(168U, 0x1FU, 0);
        case QS_HASH_SHAKE_256: return sponge(136U, 0x1FU, 0);
        default: return QS_ERR_INVALID_ARG;
    }
}

QS_API int32_t qs_hmac_sha256(const uint8_t* key, size_t key_len, const uint8_t* msg, size_t msg_len, uint8_t out32[32]) {
    if ((!key && key_len) || (!msg && msg_len) || !out32) return QS_ERR_INVALID_ARG;
    qshield_internal::hmac_sha256(key, key_len, msg, msg_len, out32);
    return QS_OK;
}
