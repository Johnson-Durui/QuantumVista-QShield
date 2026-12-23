// The shield: learning with errors at ML-KEM's numbers (modulus 3,329, secret and error from
// -2 to 2), with a plain random matrix where ML-KEM uses a structured one.
import { serve } from './rpc.mjs';
import { lwe } from './lwe-core.mjs';

serve({
  eliminate: ({ n, noise, seed }) => lwe.eliminate(n, noise, seed),
  brute: ({ n, seed }, tell) => lwe.brute(n, seed, (done, ms) => tell({ done, ms })),
});
