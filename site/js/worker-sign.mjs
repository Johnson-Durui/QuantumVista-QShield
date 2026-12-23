// Three signatures of one sentence, made and checked by qshield.wasm in this browser.
import { QShield } from './qshield.mjs';
import { serve } from './rpc.mjs';

const SLH = 'SLH-DSA-SHA2-128s';
let q, keys;
async function ready() {
  q ??= await QShield.load(new URL('../wasm/qshield.wasm', import.meta.url));
  if (!keys) {
    const sk = q.randomBytes(32);
    keys = { schnorr: { sk, pk: q.secpPubkey(sk).xonly }, mldsa: q.mldsaKeygen(65, q.randomBytes(32)), slh: q.slhKeygen(SLH, q.randomBytes(48)) };
  }
  return q;
}
const enc = (s) => new TextEncoder().encode(s);

serve({
  async sign({ alg, text }) {
    const q = await ready(), msg = enc(text), t0 = performance.now();
    let sig;
    if (alg === 'schnorr') sig = q.schnorrSign(keys.schnorr.sk, msg, q.randomBytes(32));
    else if (alg === 'mldsa') sig = q.mldsaSign(65, keys.mldsa[1], msg, { rnd: q.randomBytes(32) });
    else sig = q.slhSign(SLH, keys.slh[1], msg, { rnd: q.randomBytes(16) });
    return { sig, ms: performance.now() - t0 };
  },
  async verify({ alg, text, sig }) {
    const q = await ready(), msg = enc(text);
    if (alg === 'schnorr') return q.schnorrVerify(keys.schnorr.pk, msg, sig);
    try {
      return alg === 'mldsa' ? q.mldsaVerify(65, keys.mldsa[0], msg, sig) : q.slhVerify(SLH, keys.slh[0], msg, sig);
    } catch { return false; }
  },
});
