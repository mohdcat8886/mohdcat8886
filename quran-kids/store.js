// Progress for each child. Kept on this device, and in the artifact's private
// database when the app runs on claude.ai, so it follows the family between devices.
{
  const KEY = 'lantern-quran-v1';
  let s = { kids: {}, now: null };
  try { s = Object.assign(s, JSON.parse(localStorage.getItem(KEY))); } catch { /* first visit */ }
  let col = null, chain = Promise.resolve();
  const listeners = [];

  const blank = (id, name, color) => ({ id, name, color, gone: false, steps: {}, heart: {}, tricky: {}, days: {}, last: {} });

  // Two copies of one child: counts keep the larger, switches keep the newer.
  function merge(a, b) {
    const o = Object.assign(blank(b.id, b.name, b.color), a);
    o.gone = !!(a.gone || b.gone);
    for (const k of ['steps', 'days', 'last']) {
      o[k] = { ...a[k] };
      for (const [n, v] of Object.entries(b[k] || {})) o[k][n] = Math.max(o[k][n] || 0, v);
    }
    for (const k of ['heart', 'tricky']) {
      o[k] = { ...a[k] };
      for (const [n, v] of Object.entries(b[k] || {})) if (!o[k][n] || v.t > o[k][n].t) o[k][n] = v;
    }
    return o;
  }

  function save(kid) {
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* storage blocked */ }
    if (kid && col) {
      const copy = JSON.parse(JSON.stringify(kid));
      chain = chain.then(() => col.doc(kid.id).set(copy)).catch(() => {});
    }
  }

  const day = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

  window.Store = {
    day,
    kids: () => Object.values(s.kids).filter(k => !k.gone),
    kid: () => (s.kids[s.now] && !s.kids[s.now].gone ? s.kids[s.now] : null),
    choose(id) { s.now = id; save(); },
    add(name, color) {
      const id = 'k' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
      s.kids[id] = blank(id, name, color); s.now = id; save(s.kids[id]);
    },
    remove(id) { s.kids[id].gone = true; if (s.now === id) s.now = null; save(s.kids[id]); },
    step(n, name) { const k = this.kid(); k.steps[n + '.' + name] = 1; k.last[n] = Date.now(); save(k); },
    has(n, name) { return !!this.kid().steps[n + '.' + name]; },
    repeat() { const k = this.kid(), d = day(); k.days[d] = (k.days[d] || 0) + 1; save(k); },
    touch(n) { const k = this.kid(); k.last[n] = Date.now(); save(k); },
    is(kind, key) { return !!this.kid()[kind][key]?.on; },
    toggle(kind, key) { const k = this.kid(), on = !this.is(kind, key); k[kind][key] = { on, t: Date.now() }; save(k); return on; },
    onChange: f => listeners.push(f),
  };

  (async () => {
    const use = window.claude?.use;
    if (!use) return;
    const [db, user] = await Promise.all([use('db'), use('user')]);
    if (!db || !user) return;
    const c = db.collection('data/users/' + await user.id());
    const snap = await c.get();
    for (const d of snap.docs) {
      const r = d.data();
      if (r && typeof r.name === 'string' && r.id) s.kids[r.id] = s.kids[r.id] ? merge(s.kids[r.id], r) : merge(r, r);
    }
    col = c;
    save();
    Object.values(s.kids).forEach(k => save(k));
    listeners.forEach(f => f());
  })().catch(() => { /* stay on this device's copy */ });
}
