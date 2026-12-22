// QShield native core, part 4: SLH-DSA (FIPS 205), all twelve parameter sets.
// SHAKE instantiation (section 11.1) and SHA-2 instantiation (section 11.2),
// WOTS+, XMSS, the hypertree and FORS. Pure, pre-hash (HashSLH-DSA) and
// internal interfaces. Tree building is split over threads when OpenMP is on.

#include "qshield_export.h"

#include <cstring>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

namespace {

using qshield_internal::Sha256;
using qshield_internal::Sha512;

constexpr uint32_t ADRS_WOTS_HASH = 0U;
constexpr uint32_t ADRS_WOTS_PK = 1U;
constexpr uint32_t ADRS_TREE = 2U;
constexpr uint32_t ADRS_FORS_TREE = 3U;
constexpr uint32_t ADRS_FORS_ROOT = 4U;
constexpr uint32_t ADRS_WOTS_PRF = 5U;
constexpr uint32_t ADRS_FORS_PRF = 6U;

struct SlhParams {
    int32_t id;
    bool sha2;
    uint32_t n, h, d, hp, a, k, m;
    uint32_t len;  // 2n + 3 (lg_w = 4)
    int32_t pk_bytes, sk_bytes, sig_bytes;
};

bool get_slh_params(int32_t id, SlhParams& p) {
    struct Row { int32_t id; uint32_t n, h, d, hp, a, k, m; };
    static constexpr Row rows[] = {
        {QS_SLHDSA_SHAKE_128S, 16, 63, 7, 9, 12, 14, 30},
        {QS_SLHDSA_SHAKE_128F, 16, 66, 22, 3, 6, 33, 34},
        {QS_SLHDSA_SHAKE_192S, 24, 63, 7, 9, 14, 17, 39},
        {QS_SLHDSA_SHAKE_192F, 24, 66, 22, 3, 8, 33, 42},
        {QS_SLHDSA_SHAKE_256S, 32, 64, 8, 8, 14, 22, 47},
        {QS_SLHDSA_SHAKE_256F, 32, 68, 17, 4, 9, 35, 49},
        {QS_SLHDSA_SHA2_128S, 16, 63, 7, 9, 12, 14, 30},
        {QS_SLHDSA_SHA2_128F, 16, 66, 22, 3, 6, 33, 34},
        {QS_SLHDSA_SHA2_192S, 24, 63, 7, 9, 14, 17, 39},
        {QS_SLHDSA_SHA2_192F, 24, 66, 22, 3, 8, 33, 42},
        {QS_SLHDSA_SHA2_256S, 32, 64, 8, 8, 14, 22, 47},
        {QS_SLHDSA_SHA2_256F, 32, 68, 17, 4, 9, 35, 49},
    };
    for (const Row& r : rows) {
        if (r.id != id) continue;
        p.id = r.id;
        p.sha2 = r.id >= 10000;
        p.n = r.n; p.h = r.h; p.d = r.d; p.hp = r.hp; p.a = r.a; p.k = r.k; p.m = r.m;
        p.len = 2U * r.n + 3U;
        p.pk_bytes = static_cast<int32_t>(2U * r.n);
        p.sk_bytes = static_cast<int32_t>(4U * r.n);
        p.sig_bytes = static_cast<int32_t>(r.n * (1U + r.k * (1U + r.a) + r.h + r.d * p.len));
        return true;
    }
    return false;
}

inline void store_be32(uint8_t* p, uint32_t v) {
    p[0] = static_cast<uint8_t>(v >> 24);
    p[1] = static_cast<uint8_t>(v >> 16);
    p[2] = static_cast<uint8_t>(v >> 8);
    p[3] = static_cast<uint8_t>(v);
}

struct Adrs {
    uint8_t b[32];
    Adrs() { std::memset(b, 0, sizeof(b)); }
    void set_layer(uint32_t layer) { store_be32(b + 0, layer); }
    void set_tree(uint64_t tree) {
        std::memset(b + 4, 0, 4);
        store_be32(b + 8, static_cast<uint32_t>(tree >> 32));
        store_be32(b + 12, static_cast<uint32_t>(tree));
    }
    void set_type_and_clear(uint32_t type) {
        store_be32(b + 16, type);
        std::memset(b + 20, 0, 12);
    }
    void set_keypair(uint32_t kp) { store_be32(b + 20, kp); }
    void set_chain(uint32_t ch) { store_be32(b + 24, ch); }
    void set_tree_height(uint32_t ht) { store_be32(b + 24, ht); }
    void set_hash(uint32_t ha) { store_be32(b + 28, ha); }
    void set_tree_index(uint32_t idx) { store_be32(b + 28, idx); }
    uint32_t get_keypair() const {
        return (static_cast<uint32_t>(b[20]) << 24) | (static_cast<uint32_t>(b[21]) << 16)
             | (static_cast<uint32_t>(b[22]) << 8) | static_cast<uint32_t>(b[23]);
    }
    // ADRSc (FIPS 205 section 11.2): ADRS[3] || ADRS[8:16] || ADRS[19] || ADRS[20:32].
    void compressed(uint8_t out[22]) const {
        out[0] = b[3];
        std::memcpy(out + 1, b + 8, 8);
        out[9] = b[19];
        std::memcpy(out + 10, b + 20, 12);
    }
};

// One signing or verification context: parameters, public seed and, for the
// SHA-2 sets, the hash states after the first block PK.seed || 0^(64-n)
// (and 0^(128-n) for SHA-512), computed once per call.
struct Ctx {
    SlhParams p;
    const uint8_t* pk_seed;
    Sha256 mid256;
    Sha512 mid512;

    void init(const SlhParams& params, const uint8_t* seed) {
        p = params;
        pk_seed = seed;
        if (p.sha2) {
            uint8_t block[128] = {};
            std::memcpy(block, seed, p.n);
            mid256.init();
            mid256.update(block, 64);
            mid512.init();
            mid512.update(block, 128);
        }
    }

    // Tweakable hash with SHA-256 (F, PRF in every category; H and T_l in category 1).
    void sha256_t(const Adrs& adrs, const uint8_t* m1, size_t l1, const uint8_t* m2, size_t l2, uint8_t* out) const {
        uint8_t ac[22];
        adrs.compressed(ac);
        Sha256 c = mid256;
        c.update(ac, 22);
        if (l1) c.update(m1, l1);
        if (l2) c.update(m2, l2);
        c.finish(out, p.n);
    }
    // Tweakable hash with SHA-512 (H and T_l in categories 3 and 5).
    void sha512_t(const Adrs& adrs, const uint8_t* m1, size_t l1, const uint8_t* m2, size_t l2, uint8_t* out) const {
        uint8_t ac[22];
        adrs.compressed(ac);
        Sha512 c = mid512;
        c.update(ac, 22);
        if (l1) c.update(m1, l1);
        if (l2) c.update(m2, l2);
        c.finish(out, p.n);
    }
    void shake_t(const Adrs& adrs, const uint8_t* m1, size_t l1, const uint8_t* m2, size_t l2, uint8_t* out) const {
        qshield_internal::KeccakSponge sp;
        sp.init(136U, 0x1FU);
        sp.absorb(pk_seed, p.n);
        sp.absorb(adrs.b, 32);
        if (l1) sp.absorb(m1, l1);
        if (l2) sp.absorb(m2, l2);
        sp.squeeze(out, p.n);
    }

    void F(const Adrs& adrs, const uint8_t* m1, uint8_t* out) const {
        if (p.sha2) sha256_t(adrs, m1, p.n, nullptr, 0, out);
        else shake_t(adrs, m1, p.n, nullptr, 0, out);
    }
    void H(const Adrs& adrs, const uint8_t* left, const uint8_t* right, uint8_t* out) const {
        if (!p.sha2) shake_t(adrs, left, p.n, right, p.n, out);
        else if (p.n == 16) sha256_t(adrs, left, p.n, right, p.n, out);
        else sha512_t(adrs, left, p.n, right, p.n, out);
    }
    void T(const Adrs& adrs, const uint8_t* data, size_t len, uint8_t* out) const {
        if (!p.sha2) shake_t(adrs, data, len, nullptr, 0, out);
        else if (p.n == 16) sha256_t(adrs, data, len, nullptr, 0, out);
        else sha512_t(adrs, data, len, nullptr, 0, out);
    }
    void PRF(const Adrs& adrs, const uint8_t* sk_seed, uint8_t* out) const {
        if (p.sha2) sha256_t(adrs, sk_seed, p.n, nullptr, 0, out);
        else shake_t(adrs, sk_seed, p.n, nullptr, 0, out);
    }
};

// M' = prefix || (use_msg ? msg : empty)
struct MsgView {
    const uint8_t* prefix;
    size_t prefix_len;
    const uint8_t* msg;
    size_t msg_len;
};

void prf_msg(const SlhParams& p, const uint8_t* sk_prf, const uint8_t* opt_rand, const MsgView& mv, uint8_t* out) {
    if (!p.sha2) {
        qshield_internal::KeccakSponge sp;
        sp.init(136U, 0x1FU);
        sp.absorb(sk_prf, p.n);
        sp.absorb(opt_rand, p.n);
        if (mv.prefix_len) sp.absorb(mv.prefix, mv.prefix_len);
        if (mv.msg_len) sp.absorb(mv.msg, mv.msg_len);
        sp.squeeze(out, p.n);
        return;
    }
    if (p.n == 16) {
        uint8_t full[32];
        qshield_internal::hmac_sha256_2(sk_prf, p.n, opt_rand, p.n, mv.prefix, mv.prefix_len, mv.msg, mv.msg_len, full);
        std::memcpy(out, full, p.n);
    } else {
        uint8_t full[64];
        qshield_internal::hmac_sha512_2(sk_prf, p.n, opt_rand, p.n, mv.prefix, mv.prefix_len, mv.msg, mv.msg_len, full);
        std::memcpy(out, full, p.n);
    }
}

// H_msg(R, PK.seed, PK.root, M')
void h_msg(const SlhParams& p, const uint8_t* r, const uint8_t* pk_seed, const uint8_t* pk_root, const MsgView& mv, uint8_t* out) {
    if (!p.sha2) {
        qshield_internal::KeccakSponge sp;
        sp.init(136U, 0x1FU);
        sp.absorb(r, p.n);
        sp.absorb(pk_seed, p.n);
        sp.absorb(pk_root, p.n);
        if (mv.prefix_len) sp.absorb(mv.prefix, mv.prefix_len);
        if (mv.msg_len) sp.absorb(mv.msg, mv.msg_len);
        sp.squeeze(out, p.m);
        return;
    }
    // MGF1-SHA-x(R || PK.seed || SHA-x(R || PK.seed || PK.root || M'), m)
    uint8_t seed[64 + 64 + 64];
    size_t seed_len = 0;
    std::memcpy(seed, r, p.n);
    std::memcpy(seed + p.n, pk_seed, p.n);
    seed_len = 2U * p.n;
    if (p.n == 16) {
        Sha256 c;
        c.init();
        c.update(r, p.n);
        c.update(pk_seed, p.n);
        c.update(pk_root, p.n);
        if (mv.prefix_len) c.update(mv.prefix, mv.prefix_len);
        if (mv.msg_len) c.update(mv.msg, mv.msg_len);
        c.finish(seed + seed_len, 32);
        seed_len += 32;
        uint8_t block[32];
        for (uint32_t counter = 0, done = 0; done < p.m; ++counter) {
            uint8_t ctr[4];
            store_be32(ctr, counter);
            Sha256 g;
            g.init();
            g.update(seed, seed_len);
            g.update(ctr, 4);
            g.finish(block, 32);
            const uint32_t take = (p.m - done) < 32U ? (p.m - done) : 32U;
            std::memcpy(out + done, block, take);
            done += take;
        }
    } else {
        Sha512 c;
        c.init();
        c.update(r, p.n);
        c.update(pk_seed, p.n);
        c.update(pk_root, p.n);
        if (mv.prefix_len) c.update(mv.prefix, mv.prefix_len);
        if (mv.msg_len) c.update(mv.msg, mv.msg_len);
        c.finish(seed + seed_len, 64);
        seed_len += 64;
        uint8_t block[64];
        for (uint32_t counter = 0, done = 0; done < p.m; ++counter) {
            uint8_t ctr[4];
            store_be32(ctr, counter);
            Sha512 g;
            g.init();
            g.update(seed, seed_len);
            g.update(ctr, 4);
            g.finish(block, 64);
            const uint32_t take = (p.m - done) < 64U ? (p.m - done) : 64U;
            std::memcpy(out + done, block, take);
            done += take;
        }
    }
}

// FIPS 205 algorithm 4 (base_2b), MSB first.
void base_2b(const uint8_t* x, uint32_t b, uint32_t out_len, uint32_t* out) {
    uint32_t total = 0U, bits = 0U;
    size_t in_pos = 0U;
    const uint32_t mask = (1U << b) - 1U;
    for (uint32_t i = 0; i < out_len; ++i) {
        while (bits < b) {
            total = (total << 8) | static_cast<uint32_t>(x[in_pos++]);
            bits += 8U;
        }
        bits -= b;
        out[i] = (total >> bits) & mask;
    }
}

uint64_t bytes_to_u64_be(const uint8_t* data, size_t len) {
    uint64_t v = 0ULL;
    for (size_t i = 0; i < len; ++i) v = (v << 8) | static_cast<uint64_t>(data[i]);
    return v;
}

// ---------------------------------------------------------------------------
// WOTS+ (section 5)
// ---------------------------------------------------------------------------
void wots_chain(const Ctx& c, const uint8_t* x, uint32_t start, uint32_t steps, Adrs& adrs, uint8_t* out) {
    std::memcpy(out, x, c.p.n);
    for (uint32_t j = start; j < start + steps; ++j) {
        adrs.set_hash(j);
        c.F(adrs, out, out);
    }
}

void wots_msg_to_lengths(const SlhParams& p, const uint8_t* msg, uint32_t* msg_base) {
    const uint32_t len1 = 2U * p.n;
    base_2b(msg, 4U, len1, msg_base);
    uint32_t csum = 0U;
    for (uint32_t i = 0; i < len1; ++i) csum += 15U - msg_base[i];
    csum <<= 4;  // (8 - ((len2 * lg_w) mod 8)) mod 8 = 4
    const uint8_t csum_bytes[2] = {static_cast<uint8_t>(csum >> 8), static_cast<uint8_t>(csum)};
    base_2b(csum_bytes, 4U, 3U, msg_base + len1);
}

void wots_pk_gen(const Ctx& c, const uint8_t* sk_seed, const Adrs& base, uint8_t* pk_out) {
    const SlhParams& p = c.p;
    Adrs sk_adrs = base;
    sk_adrs.set_type_and_clear(ADRS_WOTS_PRF);
    sk_adrs.set_keypair(base.get_keypair());
    Adrs hash_adrs = base;
    std::vector<uint8_t> tmp(static_cast<size_t>(p.len) * p.n);
    uint8_t sk_val[32];
    for (uint32_t i = 0; i < p.len; ++i) {
        sk_adrs.set_chain(i);
        c.PRF(sk_adrs, sk_seed, sk_val);
        hash_adrs.set_chain(i);
        wots_chain(c, sk_val, 0U, 15U, hash_adrs, tmp.data() + static_cast<size_t>(i) * p.n);
    }
    qshield_internal::ct_secure_zero(sk_val, sizeof(sk_val));
    Adrs pk_adrs = base;
    pk_adrs.set_type_and_clear(ADRS_WOTS_PK);
    pk_adrs.set_keypair(base.get_keypair());
    c.T(pk_adrs, tmp.data(), tmp.size(), pk_out);
}

void wots_sign(const Ctx& c, const uint8_t* msg, const uint8_t* sk_seed, const Adrs& base, uint8_t* sig_out) {
    const SlhParams& p = c.p;
    uint32_t msg_base[67];
    wots_msg_to_lengths(p, msg, msg_base);
    Adrs sk_adrs = base;
    sk_adrs.set_type_and_clear(ADRS_WOTS_PRF);
    sk_adrs.set_keypair(base.get_keypair());
    Adrs hash_adrs = base;
    uint8_t sk_val[32];
    for (uint32_t i = 0; i < p.len; ++i) {
        sk_adrs.set_chain(i);
        c.PRF(sk_adrs, sk_seed, sk_val);
        hash_adrs.set_chain(i);
        wots_chain(c, sk_val, 0U, msg_base[i], hash_adrs, sig_out + static_cast<size_t>(i) * p.n);
    }
    qshield_internal::ct_secure_zero(sk_val, sizeof(sk_val));
}

void wots_pk_from_sig(const Ctx& c, const uint8_t* sig, const uint8_t* msg, const Adrs& base, uint8_t* pk_out) {
    const SlhParams& p = c.p;
    uint32_t msg_base[67];
    wots_msg_to_lengths(p, msg, msg_base);
    Adrs hash_adrs = base;
    std::vector<uint8_t> tmp(static_cast<size_t>(p.len) * p.n);
    for (uint32_t i = 0; i < p.len; ++i) {
        hash_adrs.set_chain(i);
        wots_chain(c, sig + static_cast<size_t>(i) * p.n, msg_base[i], 15U - msg_base[i], hash_adrs,
                   tmp.data() + static_cast<size_t>(i) * p.n);
    }
    Adrs pk_adrs = base;
    pk_adrs.set_type_and_clear(ADRS_WOTS_PK);
    pk_adrs.set_keypair(base.get_keypair());
    c.T(pk_adrs, tmp.data(), tmp.size(), pk_out);
}

// ---------------------------------------------------------------------------
// XMSS and the hypertree (sections 6 and 7)
// ---------------------------------------------------------------------------
void xmss_root_and_auth(const Ctx& c, const uint8_t* sk_seed, const Adrs& tree_base, uint32_t idx_leaf, bool need_auth,
                        uint8_t* root_out, uint8_t* auth_out) {
    const SlhParams& p = c.p;
    const int32_t leaves = static_cast<int32_t>(1U << p.hp);
    std::vector<uint8_t> level(static_cast<size_t>(leaves) * p.n);
    QS_OMP(parallel for schedule(static) if(leaves >= 8))
    for (int32_t leaf = 0; leaf < leaves; ++leaf) {
        Adrs adrs = tree_base;
        adrs.set_type_and_clear(ADRS_WOTS_HASH);
        adrs.set_keypair(static_cast<uint32_t>(leaf));
        wots_pk_gen(c, sk_seed, adrs, level.data() + static_cast<size_t>(leaf) * p.n);
    }
    uint32_t width = static_cast<uint32_t>(leaves);
    uint32_t cur = idx_leaf;
    for (uint32_t h = 0; h < p.hp; ++h) {
        if (need_auth && auth_out) {
            std::memcpy(auth_out + static_cast<size_t>(h) * p.n, level.data() + static_cast<size_t>(cur ^ 1U) * p.n, p.n);
        }
        const uint32_t next_w = width >> 1;
        std::vector<uint8_t> next(static_cast<size_t>(next_w) * p.n);
        Adrs node = tree_base;
        node.set_type_and_clear(ADRS_TREE);
        node.set_tree_height(h + 1U);
        for (uint32_t j = 0; j < next_w; ++j) {
            node.set_tree_index(j);
            c.H(node, level.data() + static_cast<size_t>(2U * j) * p.n, level.data() + static_cast<size_t>(2U * j + 1U) * p.n,
                next.data() + static_cast<size_t>(j) * p.n);
        }
        level.swap(next);
        width = next_w;
        cur >>= 1;
    }
    std::memcpy(root_out, level.data(), p.n);
}

void xmss_sign_and_root(const Ctx& c, const uint8_t* msg, const uint8_t* sk_seed, uint32_t idx_leaf, const Adrs& tree_base,
                        uint8_t* sig_out, uint8_t* root_out) {
    Adrs wots = tree_base;
    wots.set_type_and_clear(ADRS_WOTS_HASH);
    wots.set_keypair(idx_leaf);
    wots_sign(c, msg, sk_seed, wots, sig_out);
    xmss_root_and_auth(c, sk_seed, tree_base, idx_leaf, true, root_out, sig_out + static_cast<size_t>(c.p.len) * c.p.n);
}

void xmss_pk_from_sig(const Ctx& c, uint32_t idx_leaf, const uint8_t* sig, const uint8_t* msg, const Adrs& tree_base, uint8_t* root_out) {
    const SlhParams& p = c.p;
    Adrs wots = tree_base;
    wots.set_type_and_clear(ADRS_WOTS_HASH);
    wots.set_keypair(idx_leaf);
    uint8_t node[32];
    wots_pk_from_sig(c, sig, msg, wots, node);
    const uint8_t* auth = sig + static_cast<size_t>(p.len) * p.n;
    Adrs tree = tree_base;
    tree.set_type_and_clear(ADRS_TREE);
    uint32_t cur = idx_leaf;
    for (uint32_t h = 0; h < p.hp; ++h) {
        tree.set_tree_height(h + 1U);
        const uint8_t* sib = auth + static_cast<size_t>(h) * p.n;
        tree.set_tree_index(cur >> 1);
        if ((cur & 1U) == 0U) c.H(tree, node, sib, node);
        else c.H(tree, sib, node, node);
        cur >>= 1;
    }
    std::memcpy(root_out, node, p.n);
}

// ---------------------------------------------------------------------------
// FORS (section 8)
// ---------------------------------------------------------------------------
void fors_sign_and_pk(const Ctx& c, const uint8_t* md, const uint8_t* sk_seed, const Adrs& fors_base, uint8_t* sig_out, uint8_t* pk_out) {
    const SlhParams& p = c.p;
    uint32_t indices[35];
    base_2b(md, p.a, p.k, indices);
    const uint32_t tree_leaves = 1U << p.a;
    const size_t stride = static_cast<size_t>(1U + p.a) * p.n;
    std::vector<uint8_t> roots(static_cast<size_t>(p.k) * p.n);
    const int32_t trees = static_cast<int32_t>(p.k);
    QS_OMP(parallel for schedule(static))
    for (int32_t ti = 0; ti < trees; ++ti) {
        const uint32_t t = static_cast<uint32_t>(ti);
        const uint32_t target = indices[t];
        const uint32_t leaf_base = t * tree_leaves;
        uint8_t* out_sig = sig_out + static_cast<size_t>(t) * stride;
        std::vector<uint8_t> level(static_cast<size_t>(tree_leaves) * p.n);
        Adrs sk_adrs = fors_base;
        sk_adrs.set_type_and_clear(ADRS_FORS_PRF);
        sk_adrs.set_keypair(fors_base.get_keypair());
        Adrs node = fors_base;
        node.set_type_and_clear(ADRS_FORS_TREE);
        node.set_keypair(fors_base.get_keypair());
        node.set_tree_height(0U);
        uint8_t sk_val[32];
        for (uint32_t j = 0; j < tree_leaves; ++j) {
            const uint32_t g = leaf_base + j;
            sk_adrs.set_tree_index(g);
            c.PRF(sk_adrs, sk_seed, sk_val);
            if (j == target) std::memcpy(out_sig, sk_val, p.n);
            node.set_tree_index(g);
            c.F(node, sk_val, level.data() + static_cast<size_t>(j) * p.n);
        }
        qshield_internal::ct_secure_zero(sk_val, sizeof(sk_val));
        uint32_t width = tree_leaves, cur = target, base = leaf_base;
        for (uint32_t h = 0; h < p.a; ++h) {
            std::memcpy(out_sig + static_cast<size_t>(1U + h) * p.n, level.data() + static_cast<size_t>(cur ^ 1U) * p.n, p.n);
            const uint32_t next_w = width >> 1, next_base = base >> 1;
            std::vector<uint8_t> next(static_cast<size_t>(next_w) * p.n);
            node.set_tree_height(h + 1U);
            for (uint32_t j = 0; j < next_w; ++j) {
                node.set_tree_index(next_base + j);
                c.H(node, level.data() + static_cast<size_t>(2U * j) * p.n, level.data() + static_cast<size_t>(2U * j + 1U) * p.n,
                    next.data() + static_cast<size_t>(j) * p.n);
            }
            level.swap(next);
            width = next_w;
            cur >>= 1;
            base = next_base;
        }
        std::memcpy(roots.data() + static_cast<size_t>(t) * p.n, level.data(), p.n);
    }
    Adrs root_adrs = fors_base;
    root_adrs.set_type_and_clear(ADRS_FORS_ROOT);
    root_adrs.set_keypair(fors_base.get_keypair());
    c.T(root_adrs, roots.data(), roots.size(), pk_out);
}

void fors_pk_from_sig(const Ctx& c, const uint8_t* sig, const uint8_t* md, const Adrs& fors_base, uint8_t* pk_out) {
    const SlhParams& p = c.p;
    uint32_t indices[35];
    base_2b(md, p.a, p.k, indices);
    const uint32_t tree_leaves = 1U << p.a;
    const size_t stride = static_cast<size_t>(1U + p.a) * p.n;
    std::vector<uint8_t> roots(static_cast<size_t>(p.k) * p.n);
    Adrs node = fors_base;
    node.set_type_and_clear(ADRS_FORS_TREE);
    node.set_keypair(fors_base.get_keypair());
    for (uint32_t t = 0; t < p.k; ++t) {
        const uint8_t* tree_sig = sig + static_cast<size_t>(t) * stride;
        uint32_t cur = indices[t];
        uint32_t g = t * tree_leaves + cur;
        uint8_t val[32];
        node.set_tree_height(0U);
        node.set_tree_index(g);
        c.F(node, tree_sig, val);
        for (uint32_t h = 0; h < p.a; ++h) {
            const uint8_t* sib = tree_sig + static_cast<size_t>(1U + h) * p.n;
            node.set_tree_height(h + 1U);
            g >>= 1;
            node.set_tree_index(g);
            if ((cur & 1U) == 0U) c.H(node, val, sib, val);
            else c.H(node, sib, val, val);
            cur >>= 1;
        }
        std::memcpy(roots.data() + static_cast<size_t>(t) * p.n, val, p.n);
    }
    Adrs root_adrs = fors_base;
    root_adrs.set_type_and_clear(ADRS_FORS_ROOT);
    root_adrs.set_keypair(fors_base.get_keypair());
    c.T(root_adrs, roots.data(), roots.size(), pk_out);
}

void split_digest(const SlhParams& p, const uint8_t* digest, uint64_t& idx_tree, uint32_t& idx_leaf) {
    const size_t md_bytes = static_cast<size_t>((p.k * p.a + 7U) / 8U);
    const uint32_t tree_bits = p.h - p.hp;
    const size_t tree_bytes = static_cast<size_t>((tree_bits + 7U) / 8U);
    const size_t leaf_bytes = static_cast<size_t>((p.hp + 7U) / 8U);
    const uint64_t raw_tree = bytes_to_u64_be(digest + md_bytes, tree_bytes);
    idx_tree = raw_tree & ((tree_bits >= 64U) ? ~0ULL : ((1ULL << tree_bits) - 1ULL));
    const uint64_t raw_leaf = bytes_to_u64_be(digest + md_bytes + tree_bytes, leaf_bytes);
    idx_leaf = static_cast<uint32_t>(raw_leaf & ((1ULL << p.hp) - 1ULL));
}

// slh_sign_internal (algorithm 19)
void sign_internal(const SlhParams& p, const uint8_t* sk, const MsgView& mv, const uint8_t* opt_rand, uint8_t* sig) {
    const uint8_t* sk_seed = sk;
    const uint8_t* sk_prf = sk + p.n;
    const uint8_t* pk_seed = sk + 2U * p.n;
    const uint8_t* pk_root = sk + 3U * p.n;
    Ctx c;
    c.init(p, pk_seed);

    uint8_t r[32];
    prf_msg(p, sk_prf, opt_rand, mv, r);
    std::memcpy(sig, r, p.n);
    uint8_t digest[64];
    h_msg(p, r, pk_seed, pk_root, mv, digest);
    uint64_t idx_tree = 0;
    uint32_t idx_leaf = 0;
    split_digest(p, digest, idx_tree, idx_leaf);

    Adrs fors;
    fors.set_layer(0U);
    fors.set_tree(idx_tree);
    fors.set_type_and_clear(ADRS_FORS_TREE);
    fors.set_keypair(idx_leaf);
    uint8_t cur[32];
    fors_sign_and_pk(c, digest, sk_seed, fors, sig + p.n, cur);

    size_t off = static_cast<size_t>(p.n) + static_cast<size_t>(p.k * (1U + p.a)) * p.n;
    const size_t xmss_stride = static_cast<size_t>(p.len + p.hp) * p.n;
    for (uint32_t layer = 0; layer < p.d; ++layer) {
        Adrs tree;
        tree.set_layer(layer);
        tree.set_tree(idx_tree);
        uint8_t next[32];
        xmss_sign_and_root(c, cur, sk_seed, idx_leaf, tree, sig + off, next);
        std::memcpy(cur, next, p.n);
        off += xmss_stride;
        idx_leaf = static_cast<uint32_t>(idx_tree & ((1ULL << p.hp) - 1ULL));
        idx_tree >>= p.hp;
    }
}

// slh_verify_internal (algorithm 20)
int32_t verify_internal(const SlhParams& p, const uint8_t* pk, const MsgView& mv, const uint8_t* sig) {
    const uint8_t* pk_seed = pk;
    const uint8_t* pk_root = pk + p.n;
    Ctx c;
    c.init(p, pk_seed);
    uint8_t digest[64];
    h_msg(p, sig, pk_seed, pk_root, mv, digest);
    uint64_t idx_tree = 0;
    uint32_t idx_leaf = 0;
    split_digest(p, digest, idx_tree, idx_leaf);
    Adrs fors;
    fors.set_layer(0U);
    fors.set_tree(idx_tree);
    fors.set_type_and_clear(ADRS_FORS_TREE);
    fors.set_keypair(idx_leaf);
    uint8_t node[32];
    fors_pk_from_sig(c, sig + p.n, digest, fors, node);
    size_t off = static_cast<size_t>(p.n) + static_cast<size_t>(p.k * (1U + p.a)) * p.n;
    const size_t xmss_stride = static_cast<size_t>(p.len + p.hp) * p.n;
    for (uint32_t layer = 0; layer < p.d; ++layer) {
        Adrs tree;
        tree.set_layer(layer);
        tree.set_tree(idx_tree);
        uint8_t next[32];
        xmss_pk_from_sig(c, idx_leaf, sig + off, node, tree, next);
        std::memcpy(node, next, p.n);
        off += xmss_stride;
        idx_leaf = static_cast<uint32_t>(idx_tree & ((1ULL << p.hp) - 1ULL));
        idx_tree >>= p.hp;
    }
    return qshield_internal::ct_memcmp_eq(node, pk_root, p.n) ? 1 : 0;
}

}  // namespace

QS_API int32_t qs_slhdsa_sizes(int32_t variant, int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes) {
    SlhParams p{};
    if (!get_slh_params(variant, p)) return QS_ERR_INVALID_ARG;
    if (pk_bytes) *pk_bytes = p.pk_bytes;
    if (sk_bytes) *sk_bytes = p.sk_bytes;
    if (sig_bytes) *sig_bytes = p.sig_bytes;
    return QS_OK;
}

QS_API int32_t qs_slhdsa_keygen(int32_t variant, const uint8_t* seed_opt, int32_t seed_len,
                                uint8_t* pk, int32_t pk_cap, uint8_t* sk, int32_t sk_cap) {
    SlhParams p{};
    if (!get_slh_params(variant, p) || !pk || !sk) return QS_ERR_INVALID_ARG;
    if (pk_cap < p.pk_bytes || sk_cap < p.sk_bytes) return QS_ERR_BUFFER_TOO_SMALL;
    uint8_t seed[96];
    const int32_t need = static_cast<int32_t>(3U * p.n);
    if (seed_opt) {
        if (seed_len != need) return QS_ERR_INVALID_ARG;
        std::memcpy(seed, seed_opt, static_cast<size_t>(need));
    } else {
        if (seed_len != 0) return QS_ERR_INVALID_ARG;
        const int32_t rc = qshield_internal::fill_random_bytes(seed, static_cast<size_t>(need));
        if (rc != QS_OK) return rc;
    }
    const uint8_t* sk_seed = seed;
    const uint8_t* sk_prf = seed + p.n;
    const uint8_t* pk_seed = seed + 2U * p.n;
    Ctx c;
    c.init(p, pk_seed);
    Adrs top;
    top.set_layer(p.d - 1U);
    top.set_tree(0ULL);
    uint8_t root[32];
    xmss_root_and_auth(c, sk_seed, top, 0U, false, root, nullptr);
    std::memcpy(pk, pk_seed, p.n);
    std::memcpy(pk + p.n, root, p.n);
    std::memcpy(sk, sk_seed, p.n);
    std::memcpy(sk + p.n, sk_prf, p.n);
    std::memcpy(sk + 2U * p.n, pk_seed, p.n);
    std::memcpy(sk + 3U * p.n, root, p.n);
    qshield_internal::ct_secure_zero(seed, sizeof(seed));
    return QS_OK;
}

QS_API int32_t qs_slhdsa_sign_ex(int32_t variant, const uint8_t* sk, int32_t sk_len, int32_t mode, int32_t ph,
                                 const uint8_t* ctx, size_t ctx_len, const uint8_t* msg, size_t msg_len,
                                 const uint8_t* opt_rand, int32_t opt_rand_len,
                                 uint8_t* sig, int32_t sig_cap, int32_t* out_sig_len) {
    SlhParams p{};
    if (!get_slh_params(variant, p) || !sk || !sig) return QS_ERR_INVALID_ARG;
    if ((msg_len > 0U && !msg) || sk_len != p.sk_bytes) return QS_ERR_INVALID_ARG;
    if (sig_cap < p.sig_bytes) return QS_ERR_BUFFER_TOO_SMALL;
    if (mode == QS_SIG_EXTERNAL_MU) return QS_ERR_INVALID_ARG;

    uint8_t rand_buf[32];
    if (opt_rand) {
        if (opt_rand_len != static_cast<int32_t>(p.n)) return QS_ERR_INVALID_ARG;
        std::memcpy(rand_buf, opt_rand, p.n);
    } else {
        if (opt_rand_len != 0) return QS_ERR_INVALID_ARG;
        const int32_t rc = qshield_internal::fill_random_bytes(rand_buf, p.n);
        if (rc != QS_OK) return rc;
    }
    uint8_t prefix[512];
    size_t prefix_len = 0;
    bool use_msg = true;
    const int32_t rc = qshield_internal::build_message_prefix(mode, ph, ctx, ctx_len, msg, msg_len, prefix, &prefix_len, &use_msg);
    if (rc != QS_OK) return rc;
    const MsgView mv{prefix, prefix_len, use_msg ? msg : nullptr, use_msg ? msg_len : 0U};
    sign_internal(p, sk, mv, rand_buf, sig);
    qshield_internal::ct_secure_zero(rand_buf, sizeof(rand_buf));
    if (out_sig_len) *out_sig_len = p.sig_bytes;
    return QS_OK;
}

QS_API int32_t qs_slhdsa_verify_ex(int32_t variant, const uint8_t* pk, int32_t pk_len, int32_t mode, int32_t ph,
                                   const uint8_t* ctx, size_t ctx_len, const uint8_t* msg, size_t msg_len,
                                   const uint8_t* sig, int32_t sig_len) {
    SlhParams p{};
    if (!get_slh_params(variant, p) || !pk || !sig) return QS_ERR_INVALID_ARG;
    if ((msg_len > 0U && !msg) || pk_len != p.pk_bytes) return QS_ERR_INVALID_ARG;
    if (mode == QS_SIG_EXTERNAL_MU) return QS_ERR_INVALID_ARG;
    uint8_t prefix[512];
    size_t prefix_len = 0;
    bool use_msg = true;
    const int32_t rc = qshield_internal::build_message_prefix(mode, ph, ctx, ctx_len, msg, msg_len, prefix, &prefix_len, &use_msg);
    if (rc != QS_OK) return rc;
    if (sig_len != p.sig_bytes) return 0;
    const MsgView mv{prefix, prefix_len, use_msg ? msg : nullptr, use_msg ? msg_len : 0U};
    return verify_internal(p, pk, mv, sig);
}

QS_API int32_t qs_slhdsa_sign(int32_t variant, const uint8_t* sk, int32_t sk_len, const uint8_t* msg, size_t msg_len,
                              const uint8_t* opt_rand, int32_t opt_rand_len, uint8_t* sig, int32_t sig_cap, int32_t* out_sig_len) {
    return qs_slhdsa_sign_ex(variant, sk, sk_len, QS_SIG_PURE, 0, nullptr, 0, msg, msg_len, opt_rand, opt_rand_len, sig, sig_cap, out_sig_len);
}

QS_API int32_t qs_slhdsa_verify(int32_t variant, const uint8_t* pk, int32_t pk_len, const uint8_t* msg, size_t msg_len,
                                const uint8_t* sig, int32_t sig_len) {
    return qs_slhdsa_verify_ex(variant, pk, pk_len, QS_SIG_PURE, 0, nullptr, 0, msg, msg_len, sig, sig_len);
}
