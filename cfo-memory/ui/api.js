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

  async function raw(path) {
    const s = load();
    const res = await fetch(BASE + path, { headers: s && s.token ? { Authorization: 'Bearer ' + s.token } : {} });
    if (!res.ok) throw Object.assign(new Error(res.statusText), { status: res.status });
    return res.text();
  }

  // "Use sample books": reuse a working session, else log in to the Apex demo org, else seed it once.
  async function useSampleBooks(member = 'founder') {
    let s = load();
    if (s && s.orgId && s.token && s.member === member) {
      try { await call('GET', `/orgs/${s.orgId}/home`); return s; } catch (e) { /* stale session: log in again */ }
    }
    try {
      const r = await call('POST', '/demo/login', { member });
      s = { orgId: r.org_id, token: r.token, member };
    } catch (e) {
      if (e.status !== 404) throw e;
      const seeded = await call('POST', '/demo/seed');
      s = { orgId: seeded.org_id, tokens: seeded.tokens, token: seeded.tokens[member], member };
    }
    save(s);
    return s;
  }

  // "Finish setup": create a real org from the onboarding answers (wheel values are in lakh).
  const LAKH = 100000;
  const rupees = (lakh) => (lakh == null ? undefined : (Number(lakh) * LAKH).toFixed(2));
  const TERMS = { Upfront: 'upfront', 'In 30 days': '30', 'In 60 days': '60', 'It varies': 'varies' };
  async function signUp(ans, company) {
    const body = {
      name: ans.name || 'Founder',
      company: company || ans.company || 'My company',
      sells: ans.sell ? String(ans.sell).toLowerCase().replace(/\s+brand$/, '') : undefined,
      stage: ans.stage,
      team_size: ans.team,
      cash: rupees(ans.cash),
      monthly_spend: rupees(ans.spend),
      monthly_revenue: rupees(ans.revenue),
      customer_terms: TERMS[ans.pays],
      floor: ans.floor == null ? undefined : { amount: rupees(ans.floor) },
      worries: ans.worries,
      consent: true,
    };
    const r = await call('POST', '/orgs', body);
    const s = { orgId: r.org.id, token: r.token, member: 'founder', real: true };
    save(s);
    return r;
  }

  const org = (p) => `/orgs/${load().orgId}${p}`;
  window.ManiAPI = {
    base: BASE,
    session: load,
    useSampleBooks,
    signUp,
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
    decision: (id) => call('GET', org(`/decisions/${id}`)),
    alerts: () => call('GET', org('/statutory/alerts')),
    createPlan: (body = {}) => call('POST', org('/plans'), body),
    sendPlan: (id) => call('POST', org(`/plans/${id}/send`)),
    // day-by-day closing balance (rupees, as strings) for one option of an evaluated decision
    planSeries: (id, option, mode = 'memory') => raw(org(`/decisions/${id}/plan.csv?option_id=${encodeURIComponent(option)}&mode=${mode}`))
      .then((t) => t.trim().split('\n').slice(1).map((l) => l.split(',')[4])),
    call,
    raw,
  };
})();
