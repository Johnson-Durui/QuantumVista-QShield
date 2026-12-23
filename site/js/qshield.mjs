// JavaScript face of qshield.wasm: the same C functions the Python package calls.
import { Heap, loadWasm } from './wasm.mjs';

export const HASH = { 'SHA2-224': 1, 'SHA2-256': 2, 'SHA2-384': 3, 'SHA2-512': 4, 'SHA2-512/224': 5, 'SHA2-512/256': 6,
  'SHA3-224': 7, 'SHA3-256': 8, 'SHA3-384': 9, 'SHA3-512': 10, 'SHAKE-128': 11, 'SHAKE-256': 12 };
const DIGEST = { 1: 28, 2: 32, 3: 48, 4: 64, 5: 28, 6: 32, 7: 28, 8: 32, 9: 48, 10: 64 };
export const SLH = { 'SLH-DSA-SHAKE-128s': 1281, 'SLH-DSA-SHAKE-128f': 1280, 'SLH-DSA-SHAKE-192s': 1921,
  'SLH-DSA-SHAKE-192f': 1920, 'SLH-DSA-SHAKE-256s': 2561, 'SLH-DSA-SHAKE-256f': 2560, 'SLH-DSA-SHA2-128s': 11281,
  'SLH-DSA-SHA2-128f': 11280, 'SLH-DSA-SHA2-192s': 11921, 'SLH-DSA-SHA2-192f': 11920, 'SLH-DSA-SHA2-256s': 12561,
  'SLH-DSA-SHA2-256f': 12560 };
export const MODE = { pure: 0, prehash: 1, internal: 2, external_mu: 3 };

export class Refused extends Error {}

export class QShield {
  static async load(source) { return new QShield(await loadWasm(source)); }
  constructor(ex) { this.ex = ex; }

  #call(fn) {
    const h = new Heap(this.ex);
    try { return fn(h); } finally { h.free(); }
  }
  #check(rc, what) {
    if (rc === -3) throw new Refused(`${what}: authentication failed`);
    if (rc === -7) throw new Refused(`${what}: invalid key`);
    if (rc < 0) throw new Refused(`${what}: error ${rc}`);
    return rc;
  }
  sizes(fn, variant, n) {
    return this.#call((h) => {
      const p = h.alloc(4 * n);
      const args = Array.from({ length: n }, (_, i) => p + 4 * i);
      this.#check(this.ex[fn](variant, ...args), fn);
      return args.map((a) => h.i32(a));
    });
  }

  hash(alg, msg, outlen) {
    const code = HASH[alg];
    const n = DIGEST[code] ?? outlen;
    return this.#call((h) => {
      const out = h.alloc(n);
      this.#check(this.ex.qs_hash(code, h.bytes(msg), msg.length, out, n), 'hash');
      return h.read(out, n);
    });
  }
  /** The first `bits` bits of msg; the bits of a partial last byte are the high ones for SHA-2, the low ones for SHA-3. */
  hashBits(alg, msg, bits, outbits) {
    const code = HASH[alg], want = DIGEST[code] ? 8 * DIGEST[code] : outbits, n = Math.ceil(want / 8);
    return this.#call((h) => {
      const out = h.alloc(n);
      this.#check(this.ex.qs_hash_bits(code, h.bytes(msg), BigInt(bits), out, BigInt(want)), 'hashBits');
      return h.read(out, n);
    });
  }
  hmac(alg, key, msg) {
    const fn = alg === 'HMAC-SHA3-256' ? 'qs_hmac_sha3_256' : 'qs_hmac_sha256';
    return this.#call((h) => {
      const out = h.alloc(32);
      this.#check(this.ex[fn](h.bytes(key), key.length, h.bytes(msg), msg.length, out), alg);
      return h.read(out, 32);
    });
  }
  gcmEncrypt(key, iv, aad, pt) {
    return this.#call((h) => {
      const ct = h.alloc(pt.length), tag = h.alloc(16);
      this.#check(this.ex.qs_aes256_gcm_encrypt(h.bytes(key), h.bytes(iv), iv.length, h.bytes(aad), aad.length,
        h.bytes(pt), pt.length, ct, tag), 'AES-GCM');
      return [h.read(ct, pt.length), h.read(tag, 16)];
    });
  }
  gcmDecrypt(key, iv, aad, ct, tag) {
    return this.#call((h) => {
      const pt = h.alloc(ct.length);
      this.#check(this.ex.qs_aes256_gcm_decrypt(h.bytes(key), h.bytes(iv), iv.length, h.bytes(aad), aad.length,
        h.bytes(ct), ct.length, h.bytes(tag), pt), 'AES-GCM');
      return h.read(pt, ct.length);
    });
  }
  x25519(sk, pk) {
    return this.#call((h) => {
      const ss = h.alloc(32);
      this.#check(this.ex.qs_x25519_shared_secret(h.bytes(sk), h.bytes(pk), ss), 'X25519');
      return h.read(ss, 32);
    });
  }
  mlkemKeygen(v, seed) {
    const [pkn, skn] = this.sizes('qs_mlkem_sizes', v, 4);
    return this.#call((h) => {
      const pk = h.alloc(pkn), sk = h.alloc(skn);
      this.#check(this.ex.qs_mlkem_keygen(v, seed ? h.bytes(seed) : 0, pk, pkn, sk, skn), 'ML-KEM keygen');
      return [h.read(pk, pkn), h.read(sk, skn)];
    });
  }
  mlkemEncaps(v, ek, m) {
    const [pkn, , ctn] = this.sizes('qs_mlkem_sizes', v, 4);
    if (ek.length !== pkn) throw new Refused('wrong key length');
    return this.#call((h) => {
      const ct = h.alloc(ctn), ss = h.alloc(32);
      this.#check(this.ex.qs_mlkem_encaps(v, h.bytes(ek), ek.length, m ? h.bytes(m) : 0, ct, ctn, ss), 'ML-KEM encaps');
      return [h.read(ct, ctn), h.read(ss, 32)];
    });
  }
  mlkemDecaps(v, dk, ct) {
    return this.#call((h) => {
      const ss = h.alloc(32);
      this.#check(this.ex.qs_mlkem_decaps(v, h.bytes(dk), dk.length, h.bytes(ct), ct.length, ss), 'ML-KEM decaps');
      return h.read(ss, 32);
    });
  }
  mlkemCheckEk(v, ek) { return this.#call((h) => this.#check(this.ex.qs_mlkem_check_ek(v, h.bytes(ek), ek.length), 'check') === 1); }
  mlkemCheckDk(v, dk) { return this.#call((h) => this.#check(this.ex.qs_mlkem_check_dk(v, h.bytes(dk), dk.length), 'check') === 1); }
  mldsaKeygen(v, seed) {
    const [pkn, skn] = this.sizes('qs_mldsa_sizes', v, 3);
    return this.#call((h) => {
      const pk = h.alloc(pkn), sk = h.alloc(skn);
      this.#check(this.ex.qs_mldsa_keygen(v, seed ? h.bytes(seed) : 0, pk, pkn, sk, skn), 'ML-DSA keygen');
      return [h.read(pk, pkn), h.read(sk, skn)];
    });
  }
  mldsaSign(v, sk, msg, { mode = 'pure', ph = 0, ctx = new Uint8Array(0), rnd = null } = {}) {
    const [, , sign] = this.sizes('qs_mldsa_sizes', v, 3);
    return this.#call((h) => {
      const sig = h.alloc(sign), outlen = h.alloc(4);
      this.#check(this.ex.qs_mldsa_sign_ex(v, h.bytes(sk), sk.length, MODE[mode], ph, h.bytes(ctx), ctx.length,
        h.bytes(msg), msg.length, rnd ? h.bytes(rnd) : 0, sig, sign, outlen), 'ML-DSA sign');
      return h.read(sig, h.i32(outlen));
    });
  }
  mldsaVerify(v, pk, msg, sig, { mode = 'pure', ph = 0, ctx = new Uint8Array(0) } = {}) {
    return this.#call((h) => this.#check(this.ex.qs_mldsa_verify_ex(v, h.bytes(pk), pk.length, MODE[mode], ph,
      h.bytes(ctx), ctx.length, h.bytes(msg), msg.length, h.bytes(sig), sig.length), 'ML-DSA verify') === 1);
  }
  slhKeygen(set, seed) {
    const id = SLH[set];
    const [pkn, skn] = this.sizes('qs_slhdsa_sizes', id, 3);
    return this.#call((h) => {
      const pk = h.alloc(pkn), sk = h.alloc(skn);
      this.#check(this.ex.qs_slhdsa_keygen(id, seed ? h.bytes(seed) : 0, seed ? seed.length : 0, pk, pkn, sk, skn), 'SLH-DSA keygen');
      return [h.read(pk, pkn), h.read(sk, skn)];
    });
  }
  slhVerify(set, pk, msg, sig, { mode = 'pure', ph = 0, ctx = new Uint8Array(0) } = {}) {
    return this.#call((h) => this.#check(this.ex.qs_slhdsa_verify_ex(SLH[set], h.bytes(pk), pk.length, MODE[mode], ph,
      h.bytes(ctx), ctx.length, h.bytes(msg), msg.length, h.bytes(sig), sig.length), 'SLH-DSA verify') === 1);
  }
  slhSign(set, sk, msg, { mode = 'pure', ph = 0, ctx = new Uint8Array(0), rnd = null } = {}) {
    const id = SLH[set];
    const [, , sign] = this.sizes('qs_slhdsa_sizes', id, 3);
    return this.#call((h) => {
      const sig = h.alloc(sign), outlen = h.alloc(4);
      this.#check(this.ex.qs_slhdsa_sign_ex(id, h.bytes(sk), sk.length, MODE[mode], ph, h.bytes(ctx), ctx.length,
        h.bytes(msg), msg.length, rnd ? h.bytes(rnd) : 0, rnd ? rnd.length : 0, sig, sign, outlen), 'SLH-DSA sign');
      return h.read(sig, h.i32(outlen));
    });
  }
  secpPubkey(sk) {
    return this.#call((h) => {
      const c = h.alloc(33), u = h.alloc(65), x = h.alloc(32);
      this.#check(this.ex.qs_secp256k1_pubkey(h.bytes(sk), c, u, x), 'secp256k1');
      return { compressed: h.read(c, 33), uncompressed: h.read(u, 65), xonly: h.read(x, 32) };
    });
  }
  ecdsaVerify(pk, hash32, sig64) {
    return this.#call((h) => this.#check(this.ex.qs_ecdsa_secp256k1_verify(h.bytes(pk), pk.length, h.bytes(hash32), h.bytes(sig64)), 'ECDSA') === 1);
  }
  ecdsaVerifyDer(pk, hash32, der) {
    return this.#call((h) => this.#check(this.ex.qs_ecdsa_secp256k1_verify_der(h.bytes(pk), pk.length, h.bytes(hash32), h.bytes(der), der.length), 'ECDSA') === 1);
  }
  schnorrSign(sk, msg, aux) {
    return this.#call((h) => {
      const sig = h.alloc(64);
      this.#check(this.ex.qs_bip340_sign_msg(h.bytes(sk), h.bytes(msg), msg.length, h.bytes(aux), sig), 'BIP-340');
      return h.read(sig, 64);
    });
  }
  schnorrVerify(xonly, msg, sig) {
    return this.#call((h) => this.#check(this.ex.qs_bip340_verify_msg(h.bytes(xonly), h.bytes(msg), msg.length, h.bytes(sig)), 'BIP-340') === 1);
  }
  randomBytes(n) {
    return this.#call((h) => { const p = h.alloc(n); this.#check(this.ex.qs_random_bytes(p, n), 'random'); return h.read(p, n); });
  }
}
