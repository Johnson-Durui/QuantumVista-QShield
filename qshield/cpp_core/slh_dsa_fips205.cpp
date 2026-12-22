// QShield PQC Enterprise v1.0 — Engine 4: NIST FIPS 205 SLH-DSA (Stateless Hash-Based Signatures)
// Exact SHAKE256 instantiations: SLH-DSA-SHAKE-128f / 128s / 256f
// WOTS+ chains, FORS few-time signature forest, XMSS & Hypertree with OpenMP acceleration.

#include "qshield_export.h"

#include <array>
#include <chrono>
#include <cstring>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

namespace {

constexpr uint32_t ADRS_WOTS_HASH = 0U;
constexpr uint32_t ADRS_WOTS_PK   = 1U;
constexpr uint32_t ADRS_TREE      = 2U;
constexpr uint32_t ADRS_FORS_TREE = 3U;
constexpr uint32_t ADRS_FORS_ROOT = 4U;
constexpr uint32_t ADRS_WOTS_PRF  = 5U;
constexpr uint32_t ADRS_FORS_PRF  = 6U;

struct SlhParams {
    int32_t variant;
    uint32_t n;
    uint32_t h;
    uint32_t d;
    uint32_t hp;     // h / d
    uint32_t a;
    uint32_t k;
    uint32_t w;      // 16
    uint32_t len1;   // 2 * n
    uint32_t len2;   // 3
    uint32_t len;    // len1 + len2
    uint32_t m;      // digest length
    int32_t pk_bytes;
    int32_t sk_bytes;
    int32_t sig_bytes;
};

bool get_slh_params(int32_t variant, SlhParams& p) {
    if (variant == QS_SLHDSA_SHAKE_128F || variant == 128) {
        p = {QS_SLHDSA_SHAKE_128F, 16U, 66U, 22U, 3U, 6U, 33U, 16U, 32U, 3U, 35U, 34U, 32, 64, 17088};
        return true;
    }
    if (variant == QS_SLHDSA_SHAKE_128S) {
        p = {QS_SLHDSA_SHAKE_128S, 16U, 63U, 7U, 9U, 12U, 14U, 16U, 32U, 3U, 35U, 30U, 32, 64, 7856};
        return true;
    }
    if (variant == QS_SLHDSA_SHAKE_256F || variant == 256) {
        p = {QS_SLHDSA_SHAKE_256F, 32U, 68U, 17U, 4U, 9U, 35U, 16U, 64U, 3U, 67U, 49U, 64, 128, 49856};
        return true;
    }
    return false;
}

inline void store_be32(uint8_t* p, uint32_t v) {
    p[0] = static_cast<uint8_t>((v >> 24) & 0xFFU);
    p[1] = static_cast<uint8_t>((v >> 16) & 0xFFU);
    p[2] = static_cast<uint8_t>((v >> 8) & 0xFFU);
    p[3] = static_cast<uint8_t>(v & 0xFFU);
}

inline void store_be64(uint8_t* p, uint64_t v) {
    p[0] = static_cast<uint8_t>((v >> 56) & 0xFFU);
    p[1] = static_cast<uint8_t>((v >> 48) & 0xFFU);
    p[2] = static_cast<uint8_t>((v >> 40) & 0xFFU);
    p[3] = static_cast<uint8_t>((v >> 32) & 0xFFU);
    p[4] = static_cast<uint8_t>((v >> 24) & 0xFFU);
    p[5] = static_cast<uint8_t>((v >> 16) & 0xFFU);
    p[6] = static_cast<uint8_t>((v >> 8) & 0xFFU);
    p[7] = static_cast<uint8_t>(v & 0xFFU);
}

struct Adrs {
    uint8_t b[32];
    Adrs() { std::memset(b, 0, sizeof(b)); }
    void set_layer(uint32_t layer) { store_be32(b + 0, layer); }
    void set_tree(uint64_t tree) {
        std::memset(b + 4, 0, 4);
        store_be64(b + 8, tree);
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
        return (static_cast<uint32_t>(b[20]) << 24)
             | (static_cast<uint32_t>(b[21]) << 16)
             | (static_cast<uint32_t>(b[22]) << 8)
             | static_cast<uint32_t>(b[23]);
    }
};

// FIPS 205 Section 11.1 SHAKE256 Tweakable Primitives
void slh_prf(const SlhParams& p, const uint8_t* pk_seed, const uint8_t* sk_seed, const Adrs& adrs, uint8_t* out) {
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(pk_seed, p.n);
    sp.absorb(adrs.b, 32);
    sp.absorb(sk_seed, p.n);
    sp.squeeze(out, p.n);
}

void slh_prf_msg(const SlhParams& p, const uint8_t* sk_prf, const uint8_t* opt_rand,
                 const uint8_t* msg, size_t msg_len, uint8_t* out) {
    const uint8_t dom[2] = {0x00U, 0x00U}; // Pure SLH-DSA empty context
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(sk_prf, p.n);
    sp.absorb(opt_rand, p.n);
    sp.absorb(dom, 2);
    if (msg && msg_len > 0U) sp.absorb(msg, msg_len);
    sp.squeeze(out, p.n);
}

void slh_h_msg(const SlhParams& p, const uint8_t* r_rand, const uint8_t* pk_seed, const uint8_t* pk_root,
               const uint8_t* msg, size_t msg_len, uint8_t* out_m) {
    const uint8_t dom[2] = {0x00U, 0x00U};
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(r_rand, p.n);
    sp.absorb(pk_seed, p.n);
    sp.absorb(pk_root, p.n);
    sp.absorb(dom, 2);
    if (msg && msg_len > 0U) sp.absorb(msg, msg_len);
    sp.squeeze(out_m, p.m);
}

void slh_f(const SlhParams& p, const uint8_t* pk_seed, const Adrs& adrs, const uint8_t* m1, uint8_t* out) {
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(pk_seed, p.n);
    sp.absorb(adrs.b, 32);
    sp.absorb(m1, p.n);
    sp.squeeze(out, p.n);
}

void slh_h(const SlhParams& p, const uint8_t* pk_seed, const Adrs& adrs,
           const uint8_t* left, const uint8_t* right, uint8_t* out) {
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(pk_seed, p.n);
    sp.absorb(adrs.b, 32);
    sp.absorb(left, p.n);
    sp.absorb(right, p.n);
    sp.squeeze(out, p.n);
}

void slh_t_l(const SlhParams& p, const uint8_t* pk_seed, const Adrs& adrs,
             const uint8_t* data, size_t byte_len, uint8_t* out) {
    qshield_internal::KeccakSponge sp;
    sp.init(136U, 0x1FU);
    sp.absorb(pk_seed, p.n);
    sp.absorb(adrs.b, 32);
    sp.absorb(data, byte_len);
    sp.squeeze(out, p.n);
}

// FIPS 205 Algorithm 4: base_2b (MSB-first bit stream)
void base_2b(const uint8_t* x, uint32_t b, uint32_t out_len, uint32_t* out) {
    uint32_t total = 0U;
    uint32_t bits = 0U;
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
    for (size_t i = 0; i < len; ++i) {
        v = (v << 8) | static_cast<uint64_t>(data[i]);
    }
    return v;
}

// ============================================================================
// WOTS+ (FIPS 205 Section 5)
// ============================================================================

void wots_chain(const SlhParams& p, const uint8_t* x, uint32_t start, uint32_t steps,
                const uint8_t* pk_seed, Adrs& adrs, uint8_t* out) {
    std::memcpy(out, x, p.n);
    for (uint32_t j = start; j < start + steps; ++j) {
        adrs.set_hash(j);
        slh_f(p, pk_seed, adrs, out, out);
    }
}

void wots_msg_to_lengths(const SlhParams& p, const uint8_t* msg, uint32_t* msg_base) {
    base_2b(msg, 4U, p.len1, msg_base);
    uint32_t csum = 0U;
    for (uint32_t i = 0; i < p.len1; ++i) {
        csum += (p.w - 1U) - msg_base[i];
    }
    // len2 = 3, lg_w = 4 -> 12 bits shifted left by 4 -> 2 bytes big-endian
    csum <<= 4;
    uint8_t csum_bytes[2] = {
        static_cast<uint8_t>((csum >> 8) & 0xFFU),
        static_cast<uint8_t>(csum & 0xFFU)
    };
    base_2b(csum_bytes, 4U, p.len2, msg_base + p.len1);
}

void wots_pk_gen(const SlhParams& p, const uint8_t* sk_seed, const uint8_t* pk_seed,
                 const Adrs& base_adrs, uint8_t* pk_out) {
    Adrs sk_adrs = base_adrs;
    sk_adrs.set_type_and_clear(ADRS_WOTS_PRF);
    sk_adrs.set_keypair(base_adrs.get_keypair());

    Adrs hash_adrs = base_adrs;
    std::vector<uint8_t> tmp(static_cast<size_t>(p.len) * p.n);
    uint8_t sk_val[32];

    for (uint32_t i = 0; i < p.len; ++i) {
        sk_adrs.set_chain(i);
        slh_prf(p, pk_seed, sk_seed, sk_adrs, sk_val);
        hash_adrs.set_chain(i);
        wots_chain(p, sk_val, 0U, p.w - 1U, pk_seed, hash_adrs, tmp.data() + static_cast<size_t>(i) * p.n);
    }

    Adrs pk_adrs = base_adrs;
    pk_adrs.set_type_and_clear(ADRS_WOTS_PK);
    pk_adrs.set_keypair(base_adrs.get_keypair());
    slh_t_l(p, pk_seed, pk_adrs, tmp.data(), tmp.size(), pk_out);
}

void wots_sign(const SlhParams& p, const uint8_t* msg, const uint8_t* sk_seed,
               const uint8_t* pk_seed, const Adrs& base_adrs, uint8_t* sig_out) {
    uint32_t msg_base[67];
    wots_msg_to_lengths(p, msg, msg_base);

    Adrs sk_adrs = base_adrs;
    sk_adrs.set_type_and_clear(ADRS_WOTS_PRF);
    sk_adrs.set_keypair(base_adrs.get_keypair());

    Adrs hash_adrs = base_adrs;
    uint8_t sk_val[32];
    for (uint32_t i = 0; i < p.len; ++i) {
        sk_adrs.set_chain(i);
        slh_prf(p, pk_seed, sk_seed, sk_adrs, sk_val);
        hash_adrs.set_chain(i);
        wots_chain(p, sk_val, 0U, msg_base[i], pk_seed, hash_adrs, sig_out + static_cast<size_t>(i) * p.n);
    }
}

void wots_pk_from_sig(const SlhParams& p, const uint8_t* sig, const uint8_t* msg,
                      const uint8_t* pk_seed, const Adrs& base_adrs, uint8_t* pk_out) {
    uint32_t msg_base[67];
    wots_msg_to_lengths(p, msg, msg_base);

    Adrs hash_adrs = base_adrs;
    std::vector<uint8_t> tmp(static_cast<size_t>(p.len) * p.n);
    for (uint32_t i = 0; i < p.len; ++i) {
        hash_adrs.set_chain(i);
        wots_chain(p, sig + static_cast<size_t>(i) * p.n, msg_base[i], (p.w - 1U) - msg_base[i],
                   pk_seed, hash_adrs, tmp.data() + static_cast<size_t>(i) * p.n);
    }

    Adrs pk_adrs = base_adrs;
    pk_adrs.set_type_and_clear(ADRS_WOTS_PK);
    pk_adrs.set_keypair(base_adrs.get_keypair());
    slh_t_l(p, pk_seed, pk_adrs, tmp.data(), tmp.size(), pk_out);
}

// ============================================================================
// XMSS & Hypertree (FIPS 205 Sections 6 & 7)
// ============================================================================

// Builds full XMSS tree of height hp in parallel; returns root and optional auth path for idx_leaf
void xmss_build_root_and_auth(
    const SlhParams& p,
    const uint8_t* sk_seed,
    const uint8_t* pk_seed,
    const Adrs& tree_base_adrs,
    uint32_t idx_leaf,
    bool need_auth,
    uint8_t* root_out,
    uint8_t* auth_out
) {
    const int32_t num_leaves = static_cast<int32_t>(1U << p.hp);
    std::vector<uint8_t> level(static_cast<size_t>(num_leaves) * p.n);

    #pragma omp parallel for schedule(static) if(num_leaves >= 8)
    for (int32_t leaf = 0; leaf < num_leaves; ++leaf) {
        Adrs adrs = tree_base_adrs;
        adrs.set_type_and_clear(ADRS_WOTS_HASH);
        adrs.set_keypair(static_cast<uint32_t>(leaf));
        wots_pk_gen(p, sk_seed, pk_seed, adrs, level.data() + static_cast<size_t>(leaf) * p.n);
    }

    uint32_t width = static_cast<uint32_t>(num_leaves);
    uint32_t cur_idx = idx_leaf;
    for (uint32_t h = 0; h < p.hp; ++h) {
        if (need_auth && auth_out) {
            const uint32_t sib = cur_idx ^ 1U;
            std::memcpy(auth_out + static_cast<size_t>(h) * p.n,
                        level.data() + static_cast<size_t>(sib) * p.n, p.n);
        }
        const uint32_t next_w = width >> 1;
        std::vector<uint8_t> next_level(static_cast<size_t>(next_w) * p.n);
        Adrs node_adrs = tree_base_adrs;
        node_adrs.set_type_and_clear(ADRS_TREE);
        node_adrs.set_tree_height(h + 1U);
        for (uint32_t j = 0; j < next_w; ++j) {
            node_adrs.set_tree_index(j);
            slh_h(p, pk_seed, node_adrs,
                  level.data() + static_cast<size_t>(2U * j) * p.n,
                  level.data() + static_cast<size_t>(2U * j + 1U) * p.n,
                  next_level.data() + static_cast<size_t>(j) * p.n);
        }
        level.swap(next_level);
        width = next_w;
        cur_idx >>= 1;
    }
    std::memcpy(root_out, level.data(), p.n);
}

void xmss_sign_and_root(
    const SlhParams& p,
    const uint8_t* msg,
    const uint8_t* sk_seed,
    const uint8_t* pk_seed,
    uint32_t idx_leaf,
    const Adrs& tree_base_adrs,
    uint8_t* sig_xmss_out,
    uint8_t* root_out
) {
    Adrs wots_adrs = tree_base_adrs;
    wots_adrs.set_type_and_clear(ADRS_WOTS_HASH);
    wots_adrs.set_keypair(idx_leaf);
    wots_sign(p, msg, sk_seed, pk_seed, wots_adrs, sig_xmss_out);

    xmss_build_root_and_auth(
        p, sk_seed, pk_seed, tree_base_adrs, idx_leaf, true,
        root_out, sig_xmss_out + static_cast<size_t>(p.len) * p.n
    );
}

void xmss_pk_from_sig(
    const SlhParams& p,
    uint32_t idx_leaf,
    const uint8_t* sig_xmss,
    const uint8_t* msg,
    const uint8_t* pk_seed,
    const Adrs& tree_base_adrs,
    uint8_t* root_out
) {
    Adrs wots_adrs = tree_base_adrs;
    wots_adrs.set_type_and_clear(ADRS_WOTS_HASH);
    wots_adrs.set_keypair(idx_leaf);

    uint8_t node[32];
    wots_pk_from_sig(p, sig_xmss, msg, pk_seed, wots_adrs, node);

    const uint8_t* auth = sig_xmss + static_cast<size_t>(p.len) * p.n;
    Adrs tree_adrs = tree_base_adrs;
    tree_adrs.set_type_and_clear(ADRS_TREE);

    uint32_t cur_idx = idx_leaf;
    for (uint32_t h = 0; h < p.hp; ++h) {
        tree_adrs.set_tree_height(h + 1U);
        const uint8_t* sib = auth + static_cast<size_t>(h) * p.n;
        const uint32_t parent_idx = cur_idx >> 1;
        tree_adrs.set_tree_index(parent_idx);
        if ((cur_idx & 1U) == 0U) {
            slh_h(p, pk_seed, tree_adrs, node, sib, node);
        } else {
            slh_h(p, pk_seed, tree_adrs, sib, node, node);
        }
        cur_idx = parent_idx;
    }
    std::memcpy(root_out, node, p.n);
}

// ============================================================================
// FORS (FIPS 205 Section 8)
// ============================================================================

void fors_sign_and_pk(
    const SlhParams& p,
    const uint8_t* md,
    const uint8_t* sk_seed,
    const uint8_t* pk_seed,
    const Adrs& fors_base_adrs,
    uint8_t* sig_fors_out,
    uint8_t* fors_pk_out
) {
    uint32_t indices[35];
    base_2b(md, p.a, p.k, indices);

    const uint32_t tree_leaves = 1U << p.a;
    const size_t tree_sig_stride = static_cast<size_t>(1U + p.a) * p.n;
    std::vector<uint8_t> roots(static_cast<size_t>(p.k) * p.n);
    const int32_t num_trees = static_cast<int32_t>(p.k);

    #pragma omp parallel for schedule(static)
    for (int32_t ti = 0; ti < num_trees; ++ti) {
        const uint32_t t = static_cast<uint32_t>(ti);
        const uint32_t target = indices[t];
        const uint32_t leaf_base = t * tree_leaves;
        uint8_t* out_tree_sig = sig_fors_out + static_cast<size_t>(t) * tree_sig_stride;

        std::vector<uint8_t> level(static_cast<size_t>(tree_leaves) * p.n);
        Adrs sk_adrs = fors_base_adrs;
        sk_adrs.set_type_and_clear(ADRS_FORS_PRF);
        sk_adrs.set_keypair(fors_base_adrs.get_keypair());

        Adrs leaf_adrs = fors_base_adrs;
        leaf_adrs.set_type_and_clear(ADRS_FORS_TREE);
        leaf_adrs.set_keypair(fors_base_adrs.get_keypair());
        leaf_adrs.set_tree_height(0U);

        uint8_t sk_val[32];
        for (uint32_t j = 0; j < tree_leaves; ++j) {
            const uint32_t gidx = leaf_base + j;
            sk_adrs.set_tree_index(gidx);
            slh_prf(p, pk_seed, sk_seed, sk_adrs, sk_val);
            if (j == target) {
                std::memcpy(out_tree_sig, sk_val, p.n);
            }
            leaf_adrs.set_tree_index(gidx);
            slh_f(p, pk_seed, leaf_adrs, sk_val, level.data() + static_cast<size_t>(j) * p.n);
        }

        uint32_t width = tree_leaves;
        uint32_t cur_idx = target;
        uint32_t cur_base = leaf_base;
        for (uint32_t h = 0; h < p.a; ++h) {
            const uint32_t sib = cur_idx ^ 1U;
            std::memcpy(out_tree_sig + static_cast<size_t>(1U + h) * p.n,
                        level.data() + static_cast<size_t>(sib) * p.n, p.n);
            const uint32_t next_w = width >> 1;
            const uint32_t next_base = cur_base >> 1;
            std::vector<uint8_t> next_level(static_cast<size_t>(next_w) * p.n);
            leaf_adrs.set_tree_height(h + 1U);
            for (uint32_t j = 0; j < next_w; ++j) {
                leaf_adrs.set_tree_index(next_base + j);
                slh_h(p, pk_seed, leaf_adrs,
                      level.data() + static_cast<size_t>(2U * j) * p.n,
                      level.data() + static_cast<size_t>(2U * j + 1U) * p.n,
                      next_level.data() + static_cast<size_t>(j) * p.n);
            }
            level.swap(next_level);
            width = next_w;
            cur_idx >>= 1;
            cur_base = next_base;
        }
        std::memcpy(roots.data() + static_cast<size_t>(t) * p.n, level.data(), p.n);
    }

    Adrs root_adrs = fors_base_adrs;
    root_adrs.set_type_and_clear(ADRS_FORS_ROOT);
    root_adrs.set_keypair(fors_base_adrs.get_keypair());
    slh_t_l(p, pk_seed, root_adrs, roots.data(), roots.size(), fors_pk_out);
}

void fors_pk_from_sig(
    const SlhParams& p,
    const uint8_t* sig_fors,
    const uint8_t* md,
    const uint8_t* pk_seed,
    const Adrs& fors_base_adrs,
    uint8_t* fors_pk_out
) {
    uint32_t indices[35];
    base_2b(md, p.a, p.k, indices);

    const uint32_t tree_leaves = 1U << p.a;
    const size_t tree_sig_stride = static_cast<size_t>(1U + p.a) * p.n;
    std::vector<uint8_t> roots(static_cast<size_t>(p.k) * p.n);

    Adrs tree_adrs = fors_base_adrs;
    tree_adrs.set_type_and_clear(ADRS_FORS_TREE);
    tree_adrs.set_keypair(fors_base_adrs.get_keypair());

    for (uint32_t t = 0; t < p.k; ++t) {
        const uint8_t* tree_sig = sig_fors + static_cast<size_t>(t) * tree_sig_stride;
        uint32_t cur_idx = indices[t];
        uint32_t gidx = t * tree_leaves + cur_idx;

        uint8_t node[32];
        tree_adrs.set_tree_height(0U);
        tree_adrs.set_tree_index(gidx);
        slh_f(p, pk_seed, tree_adrs, tree_sig, node);

        for (uint32_t h = 0; h < p.a; ++h) {
            const uint8_t* sib = tree_sig + static_cast<size_t>(1U + h) * p.n;
            tree_adrs.set_tree_height(h + 1U);
            gidx >>= 1;
            tree_adrs.set_tree_index(gidx);
            if ((cur_idx & 1U) == 0U) {
                slh_h(p, pk_seed, tree_adrs, node, sib, node);
            } else {
                slh_h(p, pk_seed, tree_adrs, sib, node, node);
            }
            cur_idx >>= 1;
        }
        std::memcpy(roots.data() + static_cast<size_t>(t) * p.n, node, p.n);
    }

    Adrs root_adrs = fors_base_adrs;
    root_adrs.set_type_and_clear(ADRS_FORS_ROOT);
    root_adrs.set_keypair(fors_base_adrs.get_keypair());
    slh_t_l(p, pk_seed, root_adrs, roots.data(), roots.size(), fors_pk_out);
}

void split_digest(const SlhParams& p, const uint8_t* digest, uint64_t& idx_tree, uint32_t& idx_leaf) {
    const size_t md_bytes = static_cast<size_t>((p.k * p.a + 7U) / 8U);
    const uint32_t tree_bits = p.h - p.hp;
    const size_t tree_bytes = static_cast<size_t>((tree_bits + 7U) / 8U);
    const size_t leaf_bytes = static_cast<size_t>((p.hp + 7U) / 8U);

    const uint64_t raw_tree = bytes_to_u64_be(digest + md_bytes, tree_bytes);
    const uint64_t tree_mask = (tree_bits >= 64U) ? ~0ULL : ((1ULL << tree_bits) - 1ULL);
    idx_tree = raw_tree & tree_mask;

    const uint64_t raw_leaf = bytes_to_u64_be(digest + md_bytes + tree_bytes, leaf_bytes);
    idx_leaf = static_cast<uint32_t>(raw_leaf & ((1ULL << p.hp) - 1ULL));
}

} // namespace

// ============================================================================
// Public C ABI Exports (Engine 4: SLH-DSA FIPS 205)
// ============================================================================

QS_API int32_t qs_slhdsa_sizes(
    int32_t variant,
    int32_t* pk_bytes, int32_t* sk_bytes, int32_t* sig_bytes
) {
    SlhParams p{};
    if (!get_slh_params(variant, p)) return QS_ERR_INVALID_ARG;
    if (pk_bytes) *pk_bytes = p.pk_bytes;
    if (sk_bytes) *sk_bytes = p.sk_bytes;
    if (sig_bytes) *sig_bytes = p.sig_bytes;
    return QS_OK;
}

QS_API int32_t qs_slhdsa_keygen(
    int32_t variant,
    const uint8_t* seed_opt, int32_t seed_len,
    uint8_t* pk, int32_t pk_cap,
    uint8_t* sk, int32_t sk_cap
) {
    SlhParams p{};
    if (!get_slh_params(variant, p) || !pk || !sk) return QS_ERR_INVALID_ARG;
    if (pk_cap < p.pk_bytes || sk_cap < p.sk_bytes) return QS_ERR_BUFFER_TOO_SMALL;

    uint8_t seed[96]; // max 3 * 32
    const int32_t req_seed = static_cast<int32_t>(3U * p.n);
    if (seed_opt) {
        if (seed_len < req_seed) return QS_ERR_INVALID_ARG;
        std::memcpy(seed, seed_opt, static_cast<size_t>(req_seed));
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(seed, static_cast<size_t>(req_seed));
        if (rc != QS_OK) return rc;
    }

    const uint8_t* sk_seed = seed;
    const uint8_t* sk_prf  = seed + p.n;
    const uint8_t* pk_seed = seed + 2U * p.n;

    Adrs top_adrs;
    top_adrs.set_layer(p.d - 1U);
    top_adrs.set_tree(0ULL);

    uint8_t pk_root[32];
    xmss_build_root_and_auth(p, sk_seed, pk_seed, top_adrs, 0U, false, pk_root, nullptr);

    std::memcpy(pk, pk_seed, p.n);
    std::memcpy(pk + p.n, pk_root, p.n);

    std::memcpy(sk, sk_seed, p.n);
    std::memcpy(sk + p.n, sk_prf, p.n);
    std::memcpy(sk + 2U * p.n, pk_seed, p.n);
    std::memcpy(sk + 3U * p.n, pk_root, p.n);

    qshield_internal::ct_secure_zero(seed, sizeof(seed));
    return QS_OK;
}

QS_API int32_t qs_slhdsa_sign(
    int32_t variant,
    const uint8_t* sk, int32_t sk_len,
    const uint8_t* msg, size_t msg_len,
    const uint8_t* opt_rand, int32_t opt_rand_len,
    uint8_t* sig, int32_t sig_cap,
    int32_t* out_sig_len
) {
    SlhParams p{};
    if (!get_slh_params(variant, p) || !sk || !sig) return QS_ERR_INVALID_ARG;
    if (msg_len > 0U && !msg) return QS_ERR_INVALID_ARG;
    if (sk_len != p.sk_bytes) return QS_ERR_INVALID_ARG;
    if (sig_cap < p.sig_bytes) return QS_ERR_BUFFER_TOO_SMALL;

    const uint8_t* sk_seed = sk;
    const uint8_t* sk_prf  = sk + p.n;
    const uint8_t* pk_seed = sk + 2U * p.n;
    const uint8_t* pk_root = sk + 3U * p.n;

    uint8_t rand_buf[32];
    if (opt_rand && opt_rand_len >= static_cast<int32_t>(p.n)) {
        std::memcpy(rand_buf, opt_rand, p.n);
    } else {
        const int32_t rc = qshield_internal::fill_random_bytes(rand_buf, p.n);
        if (rc != QS_OK) return rc;
    }

    // R = PRF_msg(SK.prf, opt_rand, M')
    uint8_t r_val[32];
    slh_prf_msg(p, sk_prf, rand_buf, msg, msg_len, r_val);
    std::memcpy(sig, r_val, p.n);

    // digest = H_msg(R, PK.seed, PK.root, M')
    uint8_t digest[64];
    slh_h_msg(p, r_val, pk_seed, pk_root, msg, msg_len, digest);

    uint64_t idx_tree = 0ULL;
    uint32_t idx_leaf = 0U;
    split_digest(p, digest, idx_tree, idx_leaf);

    // FORS signature
    Adrs fors_adrs;
    fors_adrs.set_layer(0U);
    fors_adrs.set_tree(idx_tree);
    fors_adrs.set_type_and_clear(ADRS_FORS_TREE);
    fors_adrs.set_keypair(idx_leaf);

    uint8_t cur_msg[32];
    fors_sign_and_pk(p, digest, sk_seed, pk_seed, fors_adrs, sig + p.n, cur_msg);

    // Hypertree signature (d layers)
    size_t off = static_cast<size_t>(p.n) + static_cast<size_t>(p.k * (1U + p.a)) * p.n;
    const size_t xmss_stride = static_cast<size_t>(p.len + p.hp) * p.n;

    for (uint32_t layer = 0; layer < p.d; ++layer) {
        Adrs tree_adrs;
        tree_adrs.set_layer(layer);
        tree_adrs.set_tree(idx_tree);

        uint8_t next_root[32];
        xmss_sign_and_root(p, cur_msg, sk_seed, pk_seed, idx_leaf, tree_adrs, sig + off, next_root);
        std::memcpy(cur_msg, next_root, p.n);
        off += xmss_stride;

        idx_leaf = static_cast<uint32_t>(idx_tree & ((1ULL << p.hp) - 1ULL));
        idx_tree >>= p.hp;
    }

    if (out_sig_len) *out_sig_len = p.sig_bytes;
    qshield_internal::ct_secure_zero(rand_buf, sizeof(rand_buf));
    return QS_OK;
}

QS_API int32_t qs_slhdsa_verify(
    int32_t variant,
    const uint8_t* pk, int32_t pk_len,
    const uint8_t* msg, size_t msg_len,
    const uint8_t* sig, int32_t sig_len
) {
    SlhParams p{};
    if (!get_slh_params(variant, p) || !pk || !sig) return QS_ERR_INVALID_ARG;
    if (msg_len > 0U && !msg) return QS_ERR_INVALID_ARG;
    if (pk_len != p.pk_bytes) return QS_ERR_INVALID_ARG;
    if (sig_len != p.sig_bytes) return 0;

    const uint8_t* pk_seed = pk;
    const uint8_t* pk_root = pk + p.n;
    const uint8_t* r_val = sig;

    uint8_t digest[64];
    slh_h_msg(p, r_val, pk_seed, pk_root, msg, msg_len, digest);

    uint64_t idx_tree = 0ULL;
    uint32_t idx_leaf = 0U;
    split_digest(p, digest, idx_tree, idx_leaf);

    Adrs fors_adrs;
    fors_adrs.set_layer(0U);
    fors_adrs.set_tree(idx_tree);
    fors_adrs.set_type_and_clear(ADRS_FORS_TREE);
    fors_adrs.set_keypair(idx_leaf);

    uint8_t cur_node[32];
    fors_pk_from_sig(p, sig + p.n, digest, pk_seed, fors_adrs, cur_node);

    size_t off = static_cast<size_t>(p.n) + static_cast<size_t>(p.k * (1U + p.a)) * p.n;
    const size_t xmss_stride = static_cast<size_t>(p.len + p.hp) * p.n;

    for (uint32_t layer = 0; layer < p.d; ++layer) {
        Adrs tree_adrs;
        tree_adrs.set_layer(layer);
        tree_adrs.set_tree(idx_tree);

        uint8_t next_node[32];
        xmss_pk_from_sig(p, idx_leaf, sig + off, cur_node, pk_seed, tree_adrs, next_node);
        std::memcpy(cur_node, next_node, p.n);
        off += xmss_stride;

        idx_leaf = static_cast<uint32_t>(idx_tree & ((1ULL << p.hp) - 1ULL));
        idx_tree >>= p.hp;
    }

    return qshield_internal::ct_memcmp_eq(cur_node, pk_root, p.n) ? 1 : 0;
}

QS_API int32_t qs_slhdsa_bench(
    int32_t variant,
    int32_t iterations,
    int32_t num_threads,
    double* out_keygen_ms,
    double* out_sign_ms,
    double* out_verify_ms,
    int32_t* out_valid_passed,
    int32_t* out_tamper_rejected
) {
    SlhParams p{};
    if (!get_slh_params(variant, p) || iterations <= 0) return QS_ERR_INVALID_ARG;
    const int32_t iters = iterations > 10 ? 10 : iterations;

#ifdef _OPENMP
    const int prev_threads = omp_get_max_threads();
    const int eff_threads = (num_threads > 0) ? num_threads : prev_threads;
    omp_set_num_threads(eff_threads);
#else
    (void)num_threads;
#endif

    std::vector<uint8_t> pk(static_cast<size_t>(p.pk_bytes));
    std::vector<uint8_t> sk(static_cast<size_t>(p.sk_bytes));
    std::vector<uint8_t> sig(static_cast<size_t>(p.sig_bytes));

    uint8_t seed[96];
    const uint8_t tag[] = "QShield-SLH-DSA-Bench-v1";
    qshield_internal::shake256(tag, sizeof(tag) - 1U, seed, sizeof(seed));
    const uint8_t msg[] = "QShield FIPS-205 Root CA Certificate Payload";
    const size_t msg_len = sizeof(msg) - 1U;

    using Clock = std::chrono::steady_clock;

    const auto t0 = Clock::now();
    for (int32_t i = 0; i < iters; ++i) {
        seed[0] = static_cast<uint8_t>(i);
        qs_slhdsa_keygen(variant, seed, static_cast<int32_t>(3U * p.n), pk.data(), p.pk_bytes, sk.data(), p.sk_bytes);
    }
    const auto t1 = Clock::now();

    int32_t slen = 0;
    for (int32_t i = 0; i < iters; ++i) {
        qs_slhdsa_sign(variant, sk.data(), p.sk_bytes, msg, msg_len, seed, static_cast<int32_t>(p.n), sig.data(), p.sig_bytes, &slen);
    }
    const auto t2 = Clock::now();

    int32_t valid_count = 0;
    for (int32_t i = 0; i < iters; ++i) {
        if (qs_slhdsa_verify(variant, pk.data(), p.pk_bytes, msg, msg_len, sig.data(), p.sig_bytes) == 1) {
            ++valid_count;
        }
    }
    const auto t3 = Clock::now();

    uint8_t bad_msg[sizeof(msg)];
    std::memcpy(bad_msg, msg, sizeof(msg));
    bad_msg[0] ^= 0x01U;
    const int32_t r_msg = qs_slhdsa_verify(variant, pk.data(), p.pk_bytes, bad_msg, msg_len, sig.data(), p.sig_bytes);

    std::vector<uint8_t> bad_sig = sig;
    bad_sig[static_cast<size_t>(p.sig_bytes) - 1U] ^= 0x01U;
    const int32_t r_sig = qs_slhdsa_verify(variant, pk.data(), p.pk_bytes, msg, msg_len, bad_sig.data(), p.sig_bytes);

#ifdef _OPENMP
    omp_set_num_threads(prev_threads);
#endif

    if (out_keygen_ms) *out_keygen_ms = std::chrono::duration<double, std::milli>(t1 - t0).count() / static_cast<double>(iters);
    if (out_sign_ms)   *out_sign_ms   = std::chrono::duration<double, std::milli>(t2 - t1).count() / static_cast<double>(iters);
    if (out_verify_ms) *out_verify_ms = std::chrono::duration<double, std::milli>(t3 - t2).count() / static_cast<double>(iters);
    if (out_valid_passed) *out_valid_passed = (valid_count == iters) ? 1 : 0;
    if (out_tamper_rejected) *out_tamper_rejected = (r_msg == 0 && r_sig == 0) ? 1 : 0;

    return QS_OK;
}
