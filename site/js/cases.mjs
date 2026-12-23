// Runs official test-vector cases (the format written by scripts/vector_packs.py)
// against qshield.wasm. Mirrors qshield/qshield/conformance/runner.py.
import { hex } from './wasm.mjs';
import { HASH, Refused } from './qshield.mjs';

const H = hex.from;
const eq = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

function matches(q, expected, got) {
  if (expected == null) return true;
  if (expected.startsWith('sha256:')) return hex.to(q.hash('SHA2-256', got)) === expected.slice(7);
  return hex.to(got) === expected.toLowerCase();
}

function sigOpts(c) {
  const i = c.in, mode = c.mode || 'pure';
  if (mode === 'external_mu') return [H(i.mu), { mode }];
  const o = { mode };
  if (mode === 'pure' || mode === 'prehash') o.ctx = H(i.context);
  if (mode === 'prehash') o.ph = HASH[i.hashAlg];
  return [H(i.message), o];
}
const variant = (c) => parseInt(c.param.split('-').pop(), 10);

const OPS = {
  hash(q, c) {
    const { alg, bits, outbits } = c.in, msg = H(c.in.msg);
    if (bits == null) return matches(q, c.out.md, q.hash(alg, msg, c.in.outlen));
    const odd = bits % 8, oddOut = (outbits ?? 0) % 8; // ACVP keeps odd bits at the top of the byte, FIPS 202 at the bottom
    if (odd && !alg.startsWith('SHA2')) msg[msg.length - 1] >>= 8 - odd;
    const md = q.hashBits(alg, msg, bits, outbits);
    if (oddOut) md[md.length - 1] <<= 8 - oddOut;
    return matches(q, c.out.md, md);
  },
  'hash.mct'(q, c) {
    const alg = c.in.alg; let seed = H(c.in.msg);
    if (alg.startsWith('SHA3')) {
      let md = seed;
      for (const want of c.out.md) { for (let i = 0; i < 1000; i++) md = q.hash(alg, md); if (hex.to(md) !== want.toLowerCase()) return false; }
      return true;
    }
    const alt = c.in.mct === 'alternate', n0 = seed.length;
    for (const want of c.out.md) {
      let a = seed, b = seed, cc = seed, md = null;
      for (let i = 0; i < 1000; i++) {
        let msg = new Uint8Array(a.length + b.length + cc.length);
        msg.set(a); msg.set(b, a.length); msg.set(cc, a.length + b.length);
        if (alt) { if (msg.length >= n0) msg = msg.slice(0, n0); else { const p = new Uint8Array(n0); p.set(msg); msg = p; } }
        md = q.hash(alg, msg); a = b; b = cc; cc = md;
      }
      if (hex.to(md) !== want.toLowerCase()) return false;
      seed = md;
    }
    return true;
  },
  hmac(q, c) { return matches(q, c.out.mac, q.hmac(c.in.alg, H(c.in.key), H(c.in.msg)).slice(0, c.in.maclen)); },
  'hmac.check'(q, c) {
    const tag = H(c.in.tag), full = q.hmac(c.in.alg, H(c.in.key), H(c.in.msg));
    if (!tag.length || !eq(full.slice(0, tag.length), tag)) throw new Refused('tag mismatch');
    return true;
  },
  aes_gcm(q, c) {
    const [key, iv, aad, pt, ct, tag] = ['key', 'iv', 'aad', 'pt', 'ct', 'tag'].map((k) => H(c.in[k]));
    if (c.expect === 'valid') {
      const [ct2, tag2] = q.gcmEncrypt(key, iv, aad, pt);
      return eq(ct2, ct) && eq(tag2, tag) && eq(q.gcmDecrypt(key, iv, aad, ct, tag), pt);
    }
    if (tag.length !== 16) throw new Refused('tag must be 16 bytes');
    q.gcmDecrypt(key, iv, aad, ct, tag);
    return true;
  },
  x25519(q, c) { return matches(q, c.out.ss, q.x25519(H(c.in.sk), H(c.in.pk))); },
  'mlkem.keygen'(q, c) {
    const seed = H(c.in.seed);
    if (seed.length !== 64) throw new Refused('seed must be 64 bytes');
    const [ek, dk] = q.mlkemKeygen(variant(c), seed);
    return matches(q, c.out.ek, ek) && matches(q, c.out.dk, dk);
  },
  'mlkem.encaps'(q, c) {
    const m = H(c.in.m);
    if (m.length !== 32) throw new Refused('m must be 32 bytes');
    const [ct, k] = q.mlkemEncaps(variant(c), H(c.in.ek), m);
    return matches(q, c.out.c, ct) && matches(q, c.out.k, k);
  },
  'mlkem.decaps'(q, c) {
    const v = variant(c);
    let dk;
    if (c.in.seed) {
      const seed = H(c.in.seed);
      if (seed.length !== 64) throw new Refused('seed must be 64 bytes');
      const [ek, d] = q.mlkemKeygen(v, seed); dk = d;
      if (c.out.ek && !matches(q, c.out.ek, ek)) return false;
    } else dk = H(c.in.dk);
    return matches(q, c.out.k, q.mlkemDecaps(v, dk, H(c.in.c)));
  },
  'mlkem.ekcheck'(q, c) { if (!q.mlkemCheckEk(variant(c), H(c.in.ek))) throw new Refused('key check failed'); return true; },
  'mlkem.dkcheck'(q, c) { if (!q.mlkemCheckDk(variant(c), H(c.in.dk))) throw new Refused('key check failed'); return true; },
  'mldsa.keygen'(q, c) {
    const [pk, sk] = q.mldsaKeygen(variant(c), H(c.in.seed));
    return matches(q, c.out.pk, pk) && matches(q, c.out.sk, sk);
  },
  'mldsa.sign'(q, c) {
    const v = variant(c);
    let sk;
    if (c.in.seed) { const seed = H(c.in.seed); if (seed.length !== 32) throw new Refused('seed must be 32 bytes'); sk = q.mldsaKeygen(v, seed)[1]; }
    else sk = H(c.in.sk);
    const [msg, o] = sigOpts(c);
    if (o.ctx && o.ctx.length > 255) throw new Refused('context too long');
    o.rnd = c.in.rnd ? H(c.in.rnd) : new Uint8Array(32);
    return matches(q, c.out.sig, q.mldsaSign(v, sk, msg, o));
  },
  'mldsa.verify'(q, c) {
    const [msg, o] = sigOpts(c);
    if (o.ctx && o.ctx.length > 255) throw new Refused('context too long');
    if (!q.mldsaVerify(variant(c), H(c.in.pk), msg, H(c.in.sig), o)) throw new Refused('signature rejected');
    return true;
  },
  'slhdsa.keygen'(q, c) {
    const [pk, sk] = q.slhKeygen(c.param, H(c.in.seed));
    return matches(q, c.out.pk, pk) && matches(q, c.out.sk, sk);
  },
  'slhdsa.sign'(q, c) {
    const sk = H(c.in.sk), n = sk.length / 4;
    const [msg, o] = sigOpts(c);
    o.rnd = c.in.rnd ? H(c.in.rnd) : sk.slice(2 * n, 3 * n);
    return matches(q, c.out.sig, q.slhSign(c.param, sk, msg, o));
  },
  'slhdsa.verify'(q, c) {
    const [msg, o] = sigOpts(c);
    if (!q.slhVerify(c.param, H(c.in.pk), msg, H(c.in.sig), o)) throw new Refused('signature rejected');
    return true;
  },
  'ecdsa.verify'(q, c) {
    const sig = H(c.in.sig);
    if (sig.length !== 64) throw new Refused('signature is not 64 bytes');
    if (!q.ecdsaVerify(H(c.in.pk), q.hash('SHA2-256', H(c.in.msg)), sig)) throw new Refused('signature rejected');
    return true;
  },
  'ecdsa.verify_der'(q, c) {
    if (!q.ecdsaVerifyDer(H(c.in.pk), q.hash('SHA2-256', H(c.in.msg)), H(c.in.sig))) throw new Refused('signature rejected');
    return true;
  },
  'bip340.sign'(q, c) {
    const sk = H(c.in.sk);
    if (!matches(q, c.out.pk, q.secpPubkey(sk).xonly)) return false;
    return matches(q, c.out.sig, q.schnorrSign(sk, H(c.in.msg), H(c.in.aux)));
  },
  'bip340.verify'(q, c) {
    if (!q.schnorrVerify(H(c.in.pk), H(c.in.msg), H(c.in.sig))) throw new Refused('signature rejected');
    return true;
  },
};

export function runCase(q, c) {
  if (c.op === 'skip') return { status: 'skip', detail: c.skip };
  const op = OPS[c.op];
  if (!op) return { status: 'skip', detail: `${c.op} is checked by the Python runner, not in the browser` };
  try {
    const ok = op(q, c);
    if (c.expect === 'invalid') return { status: 'fail', detail: 'accepted an invalid input' };
    return ok ? { status: 'pass', detail: '' } : { status: 'fail', detail: 'result differs from the official one' };
  } catch (e) {
    if (!(e instanceof Refused)) throw e;
    if (c.expect === 'invalid' || c.expect === 'acceptable') return { status: 'pass', detail: `refused: ${e.message}` };
    return { status: 'fail', detail: `refused a valid input: ${e.message}` };
  }
}
