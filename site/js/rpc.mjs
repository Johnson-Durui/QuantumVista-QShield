// Calls into a module worker as promises. A handler may also send progress with `tell`.
export function connect(url) {
  const worker = new Worker(url, { type: 'module' });
  const open = new Map();
  let id = 0;
  worker.onmessage = ({ data }) => {
    const c = open.get(data.id);
    if (!c) return;
    if ('note' in data) { c.onNote?.(data.note); return; }
    open.delete(data.id);
    if (data.error) c.reject(new Error(data.error)); else c.resolve(data.result);
  };
  worker.onerror = (e) => { for (const c of open.values()) c.reject(new Error(e.message || 'the worker could not start')); open.clear(); };
  return (method, args = {}, onNote) => new Promise((resolve, reject) => {
    open.set(++id, { resolve, reject, onNote });
    worker.postMessage({ id, method, args });
  });
}

export function serve(handlers) {
  self.onmessage = async ({ data: { id, method, args } }) => {
    try {
      const tell = (note, transfer = []) => self.postMessage({ id, note }, transfer);
      const result = await handlers[method](args, tell);
      self.postMessage({ id, result }, result?.transfer ?? []);
    } catch (e) { self.postMessage({ id, error: e.message || String(e) }); }
  };
}
