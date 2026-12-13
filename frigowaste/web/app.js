'use strict';
const $ = (id) => document.getElementById(id);
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'class') e.className = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  }
  for (const c of kids.flat()) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return e;
}
async function api(path, body, method) {
  const opt = { headers: { 'X-Token': localStorage.getItem('token') || '' } };
  if (body !== undefined) { opt.method = method || 'POST'; opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  if (r.status === 401) { const t = prompt('Jeton du serveur'); if (t) { localStorage.setItem('token', t); return api(path, body, method); } }
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
const fmtH = (x) => x < 1 ? Math.round(x * 60) + ' min' : x.toFixed(1) + ' h';
const fcfa = (x) => Math.round(x).toLocaleString('fr-FR') + ' FCFA';
const SVG = 'http://www.w3.org/2000/svg';
function svg(tag, attrs, ...kids) { const e = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v); for (const c of kids) e.append(c); return e; }
function text(x, y, s, extra) { const t = svg('text', { x, y, 'font-size': 10, fill: '#616e7c', ...extra }); t.textContent = s; return t; }

document.querySelectorAll('#tabs button').forEach((b) => b.addEventListener('click', () => {
  document.querySelectorAll('#tabs button').forEach((x) => x.setAttribute('aria-selected', x === b));
  document.querySelectorAll('main > section').forEach((s) => s.classList.toggle('on', s.id === b.dataset.t));
  if (b.dataset.t === 'log') loadLog();
}));

/* ---- dashboard ---- */
function barChart(values, labelEvery) {
  const w = 720, hgt = 150, pad = 24, bw = (w - 2 * pad) / values.length, max = Math.max(...values, 0.01);
  const s = svg('svg', { viewBox: `0 0 ${w} ${hgt}`, role: 'img', 'aria-label': 'Part des coupures par heure de debut' });
  values.forEach((v, i) => {
    const bh = (v / max) * (hgt - 2 * pad);
    s.append(svg('rect', { x: pad + i * bw + 2, y: hgt - pad - bh, width: bw - 4, height: bh, fill: '#0b5cad' }));
    if (i % labelEvery === 0) s.append(text(pad + i * bw + bw / 2, hgt - 8, i + 'h', { 'text-anchor': 'middle' }));
  });
  return s;
}
async function loadDash() {
  const s = await api('/api/state');
  const b = $('banner');
  if (s.mains.ok) { b.className = 'status ok'; b.textContent = 'Courant present'; }
  else { b.className = 'status cut'; b.textContent = 'COUPURE depuis ' + fmtH(s.mains.elapsed_h) + ' - reste attendu: mediane ' + fmtH(s.remaining_h.median) + ', 9 fois sur 10 moins de ' + fmtH(s.remaining_h.p90); }
  const k = $('kpis'); k.replaceChildren(
    h('div', { class: 'card' }, h('div', { class: 'kpi' }, s.learning.cuts_per_30_days), h('div', { class: 'mute' }, 'coupures par 30 jours (estimation)')),
    h('div', { class: 'card' }, h('div', { class: 'kpi' }, fmtH(s.remaining_h.median)), h('div', { class: 'mute' }, 'duree mediane attendue d\'une coupure')),
    h('div', { class: 'card' }, h('div', { class: 'kpi' }, Math.round(s.learning.weight_data * 100) + ' %'), h('div', { class: 'mute' }, 'poids de vos donnees (' + s.learning.n + ' coupures) face au prior')));
  $('risk').replaceChildren(...Object.entries(s.risk_next).map(([hh, p]) => h('div', {}, h('div', { class: 'kpi' }, Math.round(p * 100) + ' %'), h('div', { class: 'mute' }, 'dans les ' + hh + ' h'))));
  $('hours').replaceChildren(barChart(s.hour_profile, 3));
  $('recent').replaceChildren(table(['Debut', 'Fin', 'Duree', 'Source', ''], s.recent.map((o) => [o.start.replace('T', ' '), o.end.replace('T', ' '), fmtH(o.hours), tag(o.source), delBtn(o.id)])));
  const c = s.model_check;
  $('check').replaceChildren(c.tested === 0 ? h('p', { class: 'mute' }, c.note) : h('div', {},
    table(['Modele', 'Erreur moyenne (CRPS, h)'], [['prior seul', c.crps_prior], ['vos coupures', c.crps_data], ['vos coupures + heure + enchainement', c.crps_context]]),
    h('p', {}, h('b', {}, c.note), ' (' + c.tested + ' coupures testees, chacune prevue avec les seules coupures precedentes; plus petit = meilleur).')));
  $('learn').textContent = 'Au depart le systeme suppose: ' + s.learning.prior + '. Il pondere ensuite vos coupures selon l\'heure de la journee et le delai depuis la coupure precedente. Plus le contexte est precis, moins il y a d\'exemples comparables (' + s.learning.n_eff + ' equivalents) et plus il revient au prior. Observe depuis ' + s.learning.window_days + ' jours.' + (s.learning.n < 20 ? ' Moins de 20 coupures: estimations fragiles.' : '');
}
const delBtn = (id) => h('button', { class: 'act sec', 'aria-label': 'supprimer', onclick: async () => { if (confirm('Supprimer cette coupure du journal ?')) { await api('/api/outage/delete', { id }); await loadDash(); await loadLog(); } } }, 'x');
const tag = (t) => h('span', { class: 'tag' }, t);
function table(head, rows) {
  if (!rows.length) return h('p', { class: 'mute' }, 'Aucune donnee.');
  return h('table', {}, h('thead', {}, h('tr', {}, head.map((x) => h('th', {}, x)))), h('tbody', {}, rows.map((r) => h('tr', {}, r.map((c) => h('td', {}, c))))));
}

/* ---- plan ---- */
let loads = [];
function drawLoads() {
  const tb = document.querySelector('#loads tbody'); tb.replaceChildren();
  loads.forEach((l, i) => {
    const inp = (key, type, step) => { const e = h('input', { type, step: step || 'any', value: l[key], 'aria-label': key }); e.addEventListener('change', () => { l[key] = type === 'number' ? parseFloat(e.value) : e.value; }); return e; };
    tb.append(h('tr', {}, h('td', {}, inp('name', 'text')), h('td', {}, inp('kw', 'number', '0.05')), h('td', {}, inp('loss_per_h', 'number', '100')), h('td', {}, inp('grace_h', 'number', '0.25')),
      h('td', {}, h('button', { class: 'act sec', onclick: () => { loads.splice(i, 1); drawLoads(); } }, 'x'))));
  });
}
async function loadConfig() {
  const c = await api('/api/config');
  loads = c.loads; drawLoads();
  for (const k of ['gen_kw', 'fuel_l', 'fuel_price', 'refill_days']) $(k).value = c.supply[k] ?? '';
}
const supply = () => ({ gen_kw: parseFloat($('gen_kw').value), fuel_l: parseFloat($('fuel_l').value), fuel_price: parseFloat($('fuel_price').value) || 0, refill_days: $('refill_days').value === '' ? null : parseFloat($('refill_days').value) });
$('addload').onclick = () => { loads.push({ name: 'appareil_' + (loads.length + 1), kw: 0.5, loss_per_h: 1000, grace_h: 0 }); drawLoads(); };
$('save').onclick = async () => { try { $('planerr').textContent = ''; await api('/api/config', { loads, supply: supply() }); $('planerr').textContent = 'Enregistre.'; } catch (e) { $('planerr').textContent = e.message; } };
$('calc').onclick = async () => {
  try {
    $('planerr').textContent = '';
    const body = { loads, supply: supply() }; if ($('elapsed').value !== '') body.elapsed = parseFloat($('elapsed').value);
    const p = await api('/api/plan', body);
    const out = $('planout'); out.hidden = false;
    out.replaceChildren(
      h('h2', {}, 'Plan recommande'),
      h('p', {}, 'Alimenter: ', h('b', {}, p.powered.join(', ') || '(rien)')),
      h('p', {}, 'Laisser eteint: ', p.off.join(', ') || '(rien)'),
      h('div', { class: 'grid' },
        h('div', {}, h('div', { class: 'kpi' }, fcfa(p.expected_loss_without)), h('div', { class: 'mute' }, 'perte attendue sans secours')),
        h('div', {}, h('div', { class: 'kpi' }, fcfa(p.expected_loss_with)), h('div', { class: 'mute' }, 'perte attendue avec ce plan')),
        h('div', {}, h('div', { class: 'kpi' }, p.expected_fuel + ' L'), h('div', { class: 'mute' }, 'carburant attendu (budget ' + p.fuel_budget_l + ' L)')),
        h('div', {}, h('div', { class: 'kpi' }, Math.round(p.prob_tank_empty * 100) + ' %'), h('div', { class: 'mute' }, 'risque de reservoir vide'))),
      h('p', { class: 'mute' }, 'Priorite (dernier a couper en premier): ' + p.ranking.join(' > ')),
      h('p', { class: 'mute' }, 'Coupure deja ecoulee: ' + fmtH(p.elapsed_h) + '. Reste attendu: mediane ' + fmtH(p.remaining_h.median) + ', 90% < ' + fmtH(p.remaining_h.p90) + '. Contexte: heure ' + p.context_hour + (p.gap_h === null ? '' : ', ' + p.gap_h + ' h depuis la coupure precedente') + '. Poids de vos donnees: ' + Math.round(p.learning.weight_data * 100) + ' %.'));
  } catch (e) { $('planerr').textContent = e.message; }
};

/* ---- cold room ---- */
$('cdate').value = new Date().toISOString().slice(0, 10);
$('example').onclick = () => { $('kind').value = 'csv'; $('ctext').value = 'timestamp,temp_c\n' + [[0, 2], [2, 2.5], [4, 3.5], [5, 6], [6, 8], [7, 9], [8, 6], [9, 3], [10, 2]].map(([hr, t]) => `2026-12-01T${String(hr + 8).padStart(2, '0')}:00,${t}`).join('\n'); };
function lineChart(series, limits) {
  const w = 720, hgt = 220, pad = 34, ts = series.map((p) => Date.parse(p[0])), t0 = Math.min(...ts), t1 = Math.max(...ts);
  const vals = series.map((p) => p[1]).concat(Object.values(limits)), lo = Math.min(...vals) - 1, hi = Math.max(...vals) + 1;
  const x = (t) => pad + (t - t0) / Math.max(t1 - t0, 1) * (w - 2 * pad), y = (c) => hgt - pad - (c - lo) / (hi - lo) * (hgt - 2 * pad);
  const s = svg('svg', { viewBox: `0 0 ${w} ${hgt}`, role: 'img', 'aria-label': 'Temperature dans le temps' });
  const seen = {};
  for (const [name, c] of Object.entries(limits)) { (seen[c] = seen[c] || []).push(name); }
  for (const [c, names] of Object.entries(seen)) { s.append(svg('line', { x1: pad, x2: w - pad, y1: y(+c), y2: y(+c), stroke: '#9aa5b1', 'stroke-dasharray': '4 3' }), text(w - pad, y(+c) - 3, names.join(', ') + ' ' + c + ' C', { 'text-anchor': 'end' })); }
  s.append(svg('polyline', { points: series.map((p) => x(Date.parse(p[0])).toFixed(1) + ',' + y(p[1]).toFixed(1)).join(' '), fill: 'none', stroke: '#0b5cad', 'stroke-width': 2 }));
  s.append(text(pad, hgt - 8, series[0][0].replace('T', ' ')), text(w - pad, hgt - 8, series[series.length - 1][0].replace('T', ' '), { 'text-anchor': 'end' }));
  return s;
}
$('analyse').onclick = async () => {
  try {
    $('colderr').textContent = '';
    const r = await api('/api/cold', { text: $('ctext').value, kind: $('kind').value, date: $('cdate').value });
    const out = $('coldout'); out.hidden = false;
    out.replaceChildren(h('h2', {}, 'Resultat'), lineChart(r.series, r.limits),
      ...r.warnings.map((w) => h("p", { class: "err" }, w)),
      table(['Produit', 'Etat', 'Budget', 'Heures > seuil', 'kg', 'FCFA a risque', 'Perte dans'], r.statuses.map((s) => [s.product, h('span', { class: s.state }, s.state), s.used + '/' + s.budget, s.hours_above, s.kg_at_risk, s.value_at_risk_fcfa, s.minutes_to_loss === null ? '-' : s.minutes_to_loss + ' min'])),
      h('h2', { style: 'margin-top:1rem' }, 'Evenements'), table(['Debut', 'Type', 'Duree', 'Pic'], r.events.map((e) => [e.start.replace('T', ' '), e.kind === 'door' ? 'porte ouverte' : 'panne', e.minutes + ' min', e.peak_c + ' C'])),
      h('h2', { style: 'margin-top:1rem' }, 'Plan de transfert'), table(['Produit', 'kg', 'Destination'], r.moves.map((m) => [m.product, m.kg, m.destination])),
      h('h2', { style: 'margin-top:1rem' }, 'Message d\'alerte'), h('pre', {}, r.alert));
  } catch (e) { $('colderr').textContent = e.message; }
};

/* ---- journal ---- */
async function loadLog() {
  const s = await api('/api/state');
  $('logtable').replaceChildren(table(['Debut', 'Fin', 'Duree', 'Source', ''], s.recent.map((o) => [o.start.replace('T', ' '), o.end.replace('T', ' '), fmtH(o.hours), tag(o.source), delBtn(o.id)])));
}
$('oadd').onclick = async () => {
  try { $('logerr').textContent = ''; await api('/api/outage', { start: $('ostart').value, end: $('oend').value }); await loadLog(); await loadDash(); }
  catch (e) { $('logerr').textContent = e.message; }
};

loadConfig().catch(() => {}); loadDash().catch((e) => { $('banner').textContent = 'Erreur: ' + e.message; });
setInterval(() => loadDash().catch(() => {}), 30000);

$('iadd').onclick = async () => { try { $('ierr').textContent = ''; const r = await api('/api/import', { text: $('itext').value }); $('ierr').textContent = r.imported + ' coupures importees.'; await loadLog(); await loadDash(); } catch (e) { $('ierr').textContent = e.message; } };
$('m_go').onclick = async () => {
  try {
    const kwh = $('m_k0').value !== '' || $('m_k1').value !== '';
    const body = kwh ? { kwh_start: parseFloat($('m_k0').value), kwh_end: parseFloat($('m_k1').value), hours: parseFloat($('m_h').value) } : { watts: parseFloat($('m_w').value), duty: parseFloat($('m_d').value) };
    $('m_out').textContent = (await api('/api/measure', body)).kw + ' kW en moyenne';
  } catch (e) { $('m_out').textContent = e.message; }
};
