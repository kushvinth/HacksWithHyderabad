// MANI ↔ CFO-Memory backend client. Loaded by index.html; changes nothing visually.
// Served by the backend at /app, so API calls are same-origin. Override with ?api=http://host:8000
(function () {
  const params = new URLSearchParams(location.search);
  const BASE = (params.get('api') || (location.protocol.startsWith('http') ? location.origin : 'http://localhost:8000')) + '/api/v1';
  const KEY = 'mani.session';

  function load() { try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch { return null; } }
  function save(s) { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* private mode */ } }

  async function call(method, path, body) {
    const s = load();
    const res = await fetch(BASE + path, {
      method,
      headers: { 'Content-Type': 'application/json', ...(s && s.token ? { Authorization: 'Bearer ' + s.token } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error((data.error && data.error.message) || res.statusText), { status: res.status, data });
    return data;
  }

  // "Use sample books": seed the Apex demo org once and keep the founder session.
  async function useSampleBooks(member = 'founder') {
    let s = load();
    if (!s || !s.orgId) {
      const seeded = await call('POST', '/demo/seed');
      s = { orgId: seeded.org_id, tokens: seeded.tokens };
    }
    s.token = s.tokens[member];
    save(s);
    return s;
  }

  const org = (p) => `/orgs/${load().orgId}${p}`;
  window.ManiAPI = {
    base: BASE,
    session: load,
    useSampleBooks,
    reset() { localStorage.removeItem(KEY); },
    health: () => fetch(BASE.replace(/\/api\/v1$/, '') + '/health').then((r) => r.json()),
    home: () => call('GET', org('/home')),
    compare: (days = 91) => call('GET', org(`/cash/compare?days=${days}`)),
    forecast: (mode = 'memory', days = 91) => call('GET', org(`/cash/forecast?days=${days}&mode=${mode}`)),
    receivables: () => call('GET', org('/receivables')),
    decisions: () => call('GET', org('/decisions')),
    createDecision: (body) => call('POST', org('/decisions'), body),
    updateDecision: (id, body) => call('PATCH', org(`/decisions/${id}`), body),
    evaluate: (id) => call('POST', org(`/decisions/${id}/evaluate`)),
    commit: (id, body) => call('POST', org(`/decisions/${id}/commit`), body),
    actions: (status = 'pending') => call('GET', org(`/actions?status=${status}`)),
    decide: (id, body) => call('POST', org(`/actions/${id}/decide`), body),
    belief: (cp) => call('GET', org(`/counterparties/${cp}/belief`)),
    agents: () => call('GET', org('/agents')),
    feed: () => call('GET', org('/feed')),
    plans: () => call('GET', org('/plans')),
    advanceClock: (body) => call('POST', org('/clock/advance'), body),
    call,
  };
})();
