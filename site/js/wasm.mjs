// Load a WebAssembly module built by scripts/build_wasm.py (wasm32-wasi, reactor).
// The four WASI functions the modules import are provided here: randomness
// comes from crypto.getRandomValues, file output is refused.

export async function loadWasm(source) {
  let memory;
  const ENOSYS = 52;
  const wasi = {
    random_get(ptr, len) {
      const view = new Uint8Array(memory.buffer, ptr, len);
      for (let off = 0; off < len; off += 65536) crypto.getRandomValues(view.subarray(off, Math.min(len, off + 65536)));
      return 0;
    },
    fd_write: () => ENOSYS,
    fd_seek: () => ENOSYS,
    fd_close: () => ENOSYS,
    proc_exit(code) { throw new Error(`WebAssembly module exited with ${code}`); },
  };
  const imports = { wasi_snapshot_preview1: new Proxy(wasi, { get: (t, k) => t[k] ?? (() => ENOSYS) }) };
  let instance;
  if (source instanceof ArrayBuffer || ArrayBuffer.isView(source)) {
    ({ instance } = await WebAssembly.instantiate(source, imports));
  } else if (typeof WebAssembly.instantiateStreaming === 'function') {
    const res = await fetch(source);
    if (!res.ok) throw new Error(`could not load ${source}: HTTP ${res.status}`);
    ({ instance } = await WebAssembly.instantiateStreaming(res, imports));
  } else {
    const res = await fetch(source);
    ({ instance } = await WebAssembly.instantiate(await res.arrayBuffer(), imports));
  }
  memory = instance.exports.memory;
  if (instance.exports._initialize) instance.exports._initialize();
  return instance.exports;
}

// Small helpers to move bytes in and out of a module's memory.
export class Heap {
  constructor(ex) { this.ex = ex; this.live = []; }
  bytes(data) {
    const n = Math.max(1, data.length);
    const ptr = this.ex.malloc(n);
    if (!ptr) throw new Error('out of WebAssembly memory');
    new Uint8Array(this.ex.memory.buffer, ptr, data.length).set(data);
    this.live.push(ptr);
    return ptr;
  }
  alloc(n) {
    const ptr = this.ex.malloc(Math.max(1, n));
    if (!ptr) throw new Error('out of WebAssembly memory');
    new Uint8Array(this.ex.memory.buffer, ptr, Math.max(1, n)).fill(0);
    this.live.push(ptr);
    return ptr;
  }
  read(ptr, n) { return new Uint8Array(this.ex.memory.buffer, ptr, n).slice(); }
  i32(ptr) { return new DataView(this.ex.memory.buffer).getInt32(ptr, true); }
  free() { for (const p of this.live) this.ex.free(p); this.live = []; }
}

export const hex = {
  to: (u8) => Array.from(u8, (b) => b.toString(16).padStart(2, '0')).join(''),
  from: (s) => {
    if (!s) return new Uint8Array(0);
    const out = new Uint8Array(s.length >> 1);
    for (let i = 0; i < out.length; i++) out[i] = parseInt(s.substr(2 * i, 2), 16);
    return out;
  },
};
