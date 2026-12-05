{
const P = window.PLACES, C = window.CATS;
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = v => 'R$ ' + v;
const cifr = n => '$'.repeat(n);
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem('bora.' + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem('bora.' + k, JSON.stringify(v)); } catch {} }
};

const S = { cat: 'all', price: 0, openNow: false, hot: false, rank: 'up', q: '', sel: null, saved: new Set(store.get('saved', [])), pick: false };

const isOpen = p => {
  const d = new Date(), h = d.getHours() + d.getMinutes() / 60;
  return (h >= p.open && h < p.close) || (h + 24 >= p.open && h + 24 < p.close);
};
const hours = p => `${String(p.open).padStart(2, '0')}h–${String(p.close % 24).padStart(2, '0')}h`;
const filtered = () => P.filter(p =>
  (S.cat === 'all' || p.cat === S.cat) && (!S.price || p.price <= S.price) &&
  (!S.openNow || isOpen(p)) && (!S.hot || p.hype >= 80));

// sinais "coletados pelo robô" (derivados dos dados de exemplo)
const signals = p => ({
  ig: Math.max(1, Math.round(p.hype / 4 + p.delta * 0.6)),
  yt: Math.max(0, Math.round(p.hype / 18 + p.delta / 8)),
  web: Math.max(0, Math.round(p.hype / 25 + p.delta / 10)),
  g: Math.max(3, Math.round(p.hype * 1.2 + p.delta * 4)),
  cr: Math.max(1, Math.round(p.delta / 3 + p.hype / 20))
});
const trend = p => {
  const a = [], drift = p.delta > 0 ? p.delta * 0.2 : -1.5;
  for (let i = 0; i < 8; i++) a.push(Math.round(p.hype - p.delta - (6 - i) * drift + Math.sin(p.id * 3 + i) * 2));
  a[7] = p.hype; return a;
};

/* ---------- filtros ---------- */
function renderFilters() {
  const cats = [['all', 'Tudo', null], ...Object.entries(C).map(([k, [n, c]]) => [k, n, c])];
  $('#filters').innerHTML =
    cats.map(([k, n, c]) => `<button class="chip ${S.cat === k ? 'on' : ''}" data-cat="${k}">${c ? `<span class="dot" style="--c:${c}"></span>` : ''}${n}</button>`).join('') +
    '<span class="sep"></span>' +
    [1, 2, 3].map(n => `<button class="chip ${S.price === n ? 'on' : ''}" data-price="${n}">até ${cifr(n)}</button>`).join('') +
    '<span class="sep"></span>' +
    `<button class="chip ${S.openNow ? 'on' : ''}" data-t="openNow">Aberto agora</button>` +
    `<button class="chip ${S.hot ? 'on' : ''}" data-t="hot">Viralizando</button>`;
}
$('#filters').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.cat) S.cat = b.dataset.cat;
  if (b.dataset.price) S.price = S.price === +b.dataset.price ? 0 : +b.dataset.price;
  if (b.dataset.t) S[b.dataset.t] = !S[b.dataset.t];
  renderAll();
});

/* ---------- mapa ---------- */
const map = L.map('map', { zoomControl: false, attributionControl: true }).setView([-19.932, -43.938], 14);
L.control.zoom({ position: 'topright' }).addTo(map);
// Mapa base do OpenStreetMap (grátis, uso leve). Com muitos usuários: trocar por MapTiler/Mapbox/Stadia com chave.
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
}).addTo(map);
const layer = L.layerGroup().addTo(map);

function renderPins() {
  layer.clearLayers();
  filtered().forEach(p => {
    const cls = ['pin', p.hype >= 85 ? 'hot' : '', S.sel === p.id ? 'sel' : ''].join(' ');
    const icon = L.divIcon({ className: '', html: `<div class="${cls}" style="--c:${C[p.cat][1]}"><b>${p.hype}</b></div>`, iconSize: [38, 48], iconAnchor: [19, 46] });
    L.marker([p.lat, p.lng], { icon, title: p.n, zIndexOffset: S.sel === p.id ? 1000 : p.hype })
      .on('click', () => open(p.id)).addTo(layer);
  });
}

/* ---------- listas ---------- */
const row = (p, i) => {
  const d = p.delta > 0 ? `<small class="up">▲ ${p.delta}</small>` : p.delta < 0 ? `<small class="down">▼ ${-p.delta}</small>` : '<small class="meta">=</small>';
  return `<button class="row" data-id="${p.id}"><span class="n">${i + 1}</span>
    <span><b>${esc(p.n)}</b><span class="meta">${C[p.cat][0]} · ${esc(p.b)} · ${cifr(p.price)}${isOpen(p) ? ' · aberto' : ''}</span></span>
    <span class="score">${S.rank === 'valeu' ? p.valeu + '%' : p.hype}${S.rank === 'valeu' ? '<small class="meta">valeu</small>' : d}</span></button>`;
};
const list = (arr, msg) => arr.length ? arr.map(row).join('') : `<p class="empty">${msg}</p>`;

const RANKS = [['up', 'Subindo agora'], ['top', 'Mais falados'], ['valeu', 'Valeu o hype']];
function renderRank() {
  $('#rankSeg').innerHTML = RANKS.map(([k, n]) => `<button class="chip ${S.rank === k ? 'on' : ''}" data-r="${k}">${n}</button>`).join('');
  let a = filtered();
  if (S.rank === 'up') a = a.filter(p => p.delta > 0).sort((x, y) => y.delta - x.delta);
  if (S.rank === 'top') a = a.sort((x, y) => y.hype - x.hype);
  if (S.rank === 'valeu') a = a.filter(p => p.hype >= 60).sort((x, y) => y.valeu - x.valeu);
  $('#rankList').innerHTML = list(a, 'Nenhum lugar com esses filtros.');
}
$('#rankSeg').addEventListener('click', e => { const b = e.target.closest('[data-r]'); if (b) { S.rank = b.dataset.r; renderRank(); } });

const SUGG = ['smash', 'drinks', 'pet friendly', 'música ao vivo', 'date', 'barato', 'Savassi'];
const norm = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
function renderSearch() {
  $('#sugg').innerHTML = SUGG.map(s => `<button class="chip" data-s="${esc(s)}">${esc(s)}</button>`).join('');
  const q = norm(S.q.trim());
  if (!q) { $('#searchList').innerHTML = '<p class="empty">Busque por prato, lugar, bairro ou vibe.</p>'; return; }
  const a = filtered().filter(p => norm([p.n, C[p.cat][0], p.b, ...p.tags, ...p.menu.map(m => m[0])].join(' ')).includes(q)).sort((x, y) => y.hype - x.hype);
  $('#searchList').innerHTML = list(a, `Nada encontrado para "${esc(S.q)}".`);
}
$('#q').addEventListener('input', e => { S.q = e.target.value; renderSearch(); });
$('#sugg').addEventListener('click', e => { const b = e.target.closest('[data-s]'); if (b) { S.q = $('#q').value = b.dataset.s; renderSearch(); } });

function renderSaved() {
  const a = P.filter(p => S.saved.has(p.id)).sort((x, y) => y.hype - x.hype);
  $('#savedList').innerHTML = a.length ? a.map(row).join('') : '<p class="empty">Toque em "Quero ir" na ficha de um lugar pra guardar aqui.</p>';
}

document.addEventListener('click', e => {
  const r = e.target.closest('.row[data-id]'); if (r) open(+r.dataset.id, true);
});

/* ---------- ficha ---------- */
function spark(a) {
  const mn = Math.min(...a) - 2, mx = Math.max(...a) + 2;
  const pts = a.map((v, i) => `${(i / 7 * 200).toFixed(1)},${(40 - (v - mn) / (mx - mn) * 36 - 2).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 200 40" preserveAspectRatio="none"><polyline points="${pts}" fill="none" stroke="#fff" stroke-width="2.5" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>`;
}
function open(id, fly) {
  const p = P.find(x => x.id === id); if (!p) return;
  S.sel = id; renderPins();
  if (fly) { if (!desk.matches) setView('map'); setTimeout(() => { map.invalidateSize(); map.flyTo([p.lat, p.lng], 16, { duration: .6 }); }, 50); }
  const s = signals(p), mx = Math.max(s.ig, s.g / 10, 1);
  const bars = [['Posts no Instagram', s.ig, s.ig], ['Vídeos YouTube/Shorts', s.yt, s.yt], ['Matérias e blogs', s.web, s.web], ['Avaliações novas no Google', s.g, s.g / 10]];
  const d = p.delta > 0 ? `subiu ${p.delta} pontos esta semana` : p.delta < 0 ? `caiu ${-p.delta} pontos esta semana` : 'estável esta semana';
  const c = C[p.cat][1], saved = S.saved.has(p.id);
  $('#sheet').innerHTML = `
    <div class="grab"><span></span></div>
    <button class="x" id="close" aria-label="Fechar">×</button>
    ${S.pick ? `<div class="pick">Sugestão pra hoje <button id="again">Outra</button></div>` : ''}
    <div class="cat" style="--c:${c}">${C[p.cat][0]} · ${esc(p.b)}</div>
    <h2 class="sheet-h">${esc(p.n)}</h2>
    <div>${p.tags.map(t => `<span class="tag">${esc(t)}</span>`).join('')}</div>
    <div class="facts">
      <div><b>${cifr(p.price)}</b><span>faixa de preço</span></div>
      <div><b>${money(p.gasto)}</b><span>gasto médio/pessoa</span></div>
      <div><b class="${isOpen(p) ? 'up' : 'down'}">${isOpen(p) ? 'Aberto' : 'Fechado'}</b><span>${hours(p)}</span></div>
    </div>
    <div class="hype"><div class="big">${p.hype}</div>
      <div><p><b>Índice de hype</b>, ${d}. ${p.valeu}% disseram que valeu o hype.</p>${spark(trend(p))}<p style="opacity:.8;font-size:12px">últimas 8 semanas</p></div></div>
    <h3>Por que está em alta</h3>
    <p style="margin:0">${esc(p.why)}</p>
    <h3>De onde vem o hype (7 dias)</h3>
    ${bars.map(([n, v, w]) => `<div class="bar"><span>${n}</span><i style="width:${Math.max(4, w / mx * 100)}%"></i><em>${v}</em></div>`).join('')}
    <p class="meta" style="margin:6px 0 0">${s.cr} criadores diferentes falaram do lugar. Dados de exemplo.</p>
    <h3>Cardápio</h3>
    <div class="menu">${p.menu.map(([n, v]) => `<div class="dish" style="--c:${c}"><div class="ph">foto do prato</div><b>${esc(n)}</b><span>${money(v)}</span></div>`).join('')}</div>
    <div class="acts">
      <button class="pri" id="save">${saved ? 'Salvo' : 'Quero ir'}</button>
      <a href="https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lng}" target="_blank" rel="noopener">Como chegar</a>
    </div>`;
  $('#sheet').classList.add('open');
  $('#sheet').scrollTop = 0;
  $('#close').onclick = close;
  $('#save').onclick = () => { saved ? S.saved.delete(p.id) : S.saved.add(p.id); store.set('saved', [...S.saved]); renderSaved(); open(p.id); };
  const ag = $('#again'); if (ag) ag.onclick = decide;
}
function close() { $('#sheet').classList.remove('open'); S.sel = null; S.pick = false; renderPins(); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
map.on('click', close);

/* ---------- decide pra mim ---------- */
function decide() {
  let a = filtered(); const o = a.filter(isOpen); if (o.length) a = o;
  if (!a.length) { S.pick = false; return; }
  const others = a.length > 1 ? a.filter(p => p.id !== S.sel) : a;
  const tot = others.reduce((t, p) => t + p.hype ** 2, 0); let r = Math.random() * tot;
  const p = others.find(x => (r -= x.hype ** 2) <= 0) || others[0];
  S.pick = true; open(p.id, true);
}
$('#decide').onclick = decide;

/* ---------- abas ---------- */
const desk = matchMedia('(min-width: 900px)');
function setView(v) {
  document.body.dataset.v = v;
  if (v !== 'map') document.body.dataset.p = v;
  store.set('view', v);
  markNav();
  if (v === 'map') setTimeout(() => map.invalidateSize(), 30);
  if (v === 'search' && desk.matches === false) setTimeout(() => $('#q').focus(), 50);
}
function markNav() {
  const cur = desk.matches ? document.body.dataset.p : document.body.dataset.v;
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('on', b.dataset.v === cur));
}
$('#nav').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { if (!desk.matches) close(); setView(b.dataset.v); } });
desk.addEventListener('change', () => { markNav(); map.invalidateSize(); });

function renderAll() { renderFilters(); renderPins(); renderRank(); renderSearch(); renderSaved(); }
renderAll();
setView(store.get('view', 'map'));

/* ---------- instalar como app (PWA) ---------- */
let installEvt = null;
addEventListener('beforeinstallprompt', e => { e.preventDefault(); installEvt = e; $('#install').style.display = 'block'; });
$('#install').onclick = async () => { if (!installEvt) return; installEvt.prompt(); await installEvt.userChoice; installEvt = null; $('#install').style.display = 'none'; };
if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol)) navigator.serviceWorker.register('sw.js').catch(() => {});
}
