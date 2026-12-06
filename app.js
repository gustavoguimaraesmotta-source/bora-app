{
const CATS = {
  burger: ['Hambúrguer', '#f2442e'], bar: ['Bar', '#c77700'], jap: ['Japonês', '#1f6f8b'], pizza: ['Pizza', '#a8321f'],
  mex: ['Mexicano', '#2e7d4f'], cafe: ['Café', '#7a4e2d'], brunch: ['Brunch', '#c2185b'], doce: ['Doces', '#d14f93']
};
const CFG = window.BORA_CFG || {};
const DB = CFG.supabaseUrl && CFG.supabaseAnonKey;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const cifr = n => '$'.repeat(n);
const norm = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem('bora.' + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem('bora.' + k, JSON.stringify(v)); } catch {} }
};
const safeUrl = u => /^https?:\/\//i.test(u || '') ? u : null;

let P = [], BYK = new Map(), H = {}, R = {}, hypeAt = null;
const S = { cat: 'all', price: 0, hot: false, rank: 'top', q: '', sel: null, saved: new Set(store.get('saved', [])), pick: false, me: null };
const hy = p => H[p.k];
const hasHype = () => Object.keys(H).length > 0;

/* ---------- Supabase (REST direto, sem biblioteca) ---------- */
async function sb(path, opt = {}) {
  const r = await fetch(`${CFG.supabaseUrl}/rest/v1/${path}`, {
    ...opt, headers: { apikey: CFG.supabaseAnonKey, Authorization: 'Bearer ' + CFG.supabaseAnonKey,
      'Content-Type': 'application/json', ...(opt.headers || {}) }
  });
  if (!r.ok) throw new Error(await r.text());
  const txt = await r.text();
  return txt ? JSON.parse(txt) : null;
}

/* ---------- filtros ---------- */
const filtered = () => P.filter(p =>
  (S.cat === 'all' || p.cat === S.cat || (p.cats || []).includes(S.cat) || (hy(p)?.cats || []).includes(S.cat)) &&
  (!S.price || (R[p.k]?.preco && R[p.k].preco <= S.price)) &&
  (!S.hot || (hy(p)?.hype || 0) >= 50));

function renderFilters() {
  const cats = [['all', 'Tudo', null], ...Object.entries(CATS).map(([k, [n, c]]) => [k, n, c])];
  const anyPrice = Object.values(R).some(r => r.preco);
  $('#filters').innerHTML =
    cats.map(([k, n, c]) => `<button class="chip ${S.cat === k ? 'on' : ''}" data-cat="${k}">${c ? `<span class="dot" style="--c:${c}"></span>` : ''}${n}</button>`).join('') +
    (anyPrice ? '<span class="sep"></span>' + [1, 2, 3].map(n => `<button class="chip ${S.price === n ? 'on' : ''}" data-price="${n}">até ${cifr(n)}</button>`).join('') : '') +
    (hasHype() ? `<span class="sep"></span><button class="chip ${S.hot ? 'on' : ''}" data-t="hot">Viralizando</button>` : '');
}
$('#filters').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.cat) S.cat = b.dataset.cat;
  if (b.dataset.price) S.price = S.price === +b.dataset.price ? 0 : +b.dataset.price;
  if (b.dataset.t) S[b.dataset.t] = !S[b.dataset.t];
  renderAll();
});

/* ---------- mapa ---------- */
const map = L.map('map', { zoomControl: false, preferCanvas: true }).setView([-19.932, -43.938], 14);
L.control.zoom({ position: 'topright' }).addTo(map);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · lugares: <a href="https://overturemaps.org">Overture Maps</a>'
}).addTo(map);
const dots = L.layerGroup().addTo(map), pins = L.layerGroup().addTo(map);
let meMarker = null;

function renderMap() {
  dots.clearLayers(); pins.clearLayers();
  for (const p of filtered()) {
    const h = hy(p), c = CATS[p.cat][1];
    if (h && h.hype > 0) {
      const cls = ['pin', h.hype >= 80 ? 'hot' : '', S.sel === p.k ? 'sel' : ''].join(' ');
      const icon = L.divIcon({ className: '', html: `<div class="${cls}" style="--c:${c}"><b>${h.hype}</b></div>`, iconSize: [38, 48], iconAnchor: [19, 46] });
      L.marker([p.lat, p.lng], { icon, title: p.n, zIndexOffset: S.sel === p.k ? 1000 : h.hype }).on('click', () => open(p.k)).addTo(pins);
    } else {
      L.circleMarker([p.lat, p.lng], { radius: S.sel === p.k ? 9 : 6, color: '#fff', weight: 1.5, fillColor: S.sel === p.k ? '#1b1512' : c, fillOpacity: .95 })
        .bindTooltip(p.n, { direction: 'top', offset: [0, -6] }).on('click', ev => { L.DomEvent.stop(ev); open(p.k); }).addTo(dots);
    }
  }
}

$('#locate').onclick = () => {
  if (!navigator.geolocation) return toast('Seu navegador não informa a localização.');
  navigator.geolocation.getCurrentPosition(pos => {
    S.me = [pos.coords.latitude, pos.coords.longitude];
    if (meMarker) meMarker.remove();
    meMarker = L.circleMarker(S.me, { radius: 8, color: '#fff', weight: 3, fillColor: '#2a7de1', fillOpacity: 1 }).addTo(map);
    map.flyTo(S.me, 16, { duration: .6 }); renderLists();
  }, () => toast('Não deu pra pegar sua localização. Verifique a permissão.'), { enableHighAccuracy: true, timeout: 10000 });
};
const dist = p => {
  if (!S.me) return null;
  const R0 = 6371, r = x => x * Math.PI / 180, dLa = r(p.lat - S.me[0]), dLo = r(p.lng - S.me[1]);
  const a = Math.sin(dLa / 2) ** 2 + Math.cos(r(S.me[0])) * Math.cos(r(p.lat)) * Math.sin(dLo / 2) ** 2;
  return 2 * R0 * Math.asin(Math.sqrt(a));
};
const km = d => d == null ? '' : d < 1 ? Math.round(d * 1000) + ' m' : d.toFixed(1).replace('.', ',') + ' km';

/* ---------- listas ---------- */
function row(p, i) {
  const h = hy(p), r = R[p.k];
  let right = '';
  if (S.rankMode === 'valeu' && r?.valeu != null) right = `${r.valeu}%<small class="meta">valeu</small>`;
  else if (h) right = `${h.hype}${h.delta > 0 ? `<small class="up">▲ ${h.delta}</small>` : h.delta < 0 ? `<small class="down">▼ ${-h.delta}</small>` : '<small class="meta">=</small>'}`;
  else if (S.me) right = `<small class="meta">${km(dist(p))}</small>`;
  const meta = [CATS[p.cat][0], r?.preco ? cifr(r.preco) : '', S.me && h ? km(dist(p)) : '', p.addr ? p.addr.split(',')[0] : ''].filter(Boolean).join(' · ');
  return `<button class="row" data-k="${p.k}"><span class="n">${i == null ? '' : i + 1}</span>
    <span><b>${esc(p.n)}</b><span class="meta">${esc(meta)}</span></span><span class="score">${right}</span></button>`;
}

const RANKS = [['top', 'Mais falados'], ['up', 'Subindo agora'], ['valeu', 'Valeu o hype']];
function renderRank() {
  $('#rankSeg').innerHTML = RANKS.map(([k, n]) => `<button class="chip ${S.rank === k ? 'on' : ''}" data-r="${k}">${n}</button>`).join('');
  S.rankMode = S.rank;
  let a = filtered();
  if (S.rank === 'up') a = a.filter(p => hy(p)?.delta > 0).sort((x, y) => hy(y).delta - hy(x).delta);
  if (S.rank === 'top') a = a.filter(p => hy(p)?.hype > 0).sort((x, y) => hy(y).hype - hy(x).hype);
  if (S.rank === 'valeu') a = a.filter(p => R[p.k]?.n_valeu >= 3).sort((x, y) => R[y.k].valeu - R[x.k].valeu);
  // a mesma casa com 2 ou 3 unidades aparece uma vez só (a mais perto, se a localização estiver ligada)
  const vistos = new Map();
  for (const p of a) {
    const n = norm(p.n);
    const ja = vistos.get(n);
    if (!ja) vistos.set(n, p);
    else if (S.me && dist(p) < dist(ja)) vistos.set(n, p);
  }
  a = [...vistos.values()];
  let msg = 'Nenhum lugar com esses filtros.';
  if (S.rank !== 'valeu' && !hasHype()) msg = 'O robô de tendências ainda não começou a coletar. Quando ele estiver ligado, o ranking do que está viralizando aparece aqui.';
  if (S.rank === 'valeu' && !Object.keys(R).length) msg = 'Ainda ninguém contou se valeu o hype. Abra um lugar em que você foi e conte!';
  $('#rankList').innerHTML = a.length ? a.slice(0, 50).map(row).join('') : `<p class="empty">${msg}</p>`;
  $('#rankNote').textContent = hypeAt ? `Hype atualizado em ${new Date(hypeAt).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}.` : '';
}
$('#rankSeg').addEventListener('click', e => { const b = e.target.closest('[data-r]'); if (b) { S.rank = b.dataset.r; renderRank(); } });

const SUGG = ['hamburgueria', 'cerveja', 'sushi', 'café', 'pizza', 'Savassi', 'Lourdes'];
function renderSearch() {
  $('#sugg').innerHTML = SUGG.map(s => `<button class="chip" data-s="${esc(s)}">${esc(s)}</button>`).join('');
  const q = norm(S.q.trim());
  S.rankMode = 'search';
  if (!q) {
    if (S.me) {
      const a = filtered().map(p => [p, dist(p)]).sort((x, y) => x[1] - y[1]).slice(0, 30).map(x => x[0]);
      $('#searchList').innerHTML = '<p class="meta">Perto de você</p>' + a.map(p => row(p)).join('');
    } else $('#searchList').innerHTML = '<p class="empty">Busque pelo nome, rua, bairro ou tipo de lugar. Toque no botão de localização no mapa pra ver o que está perto.</p>';
    return;
  }
  const a = filtered().filter(p => norm([p.n, CATS[p.cat][0], p.addr].join(' ')).includes(q))
    .sort((x, y) => ((hy(y)?.hype || 0) - (hy(x)?.hype || 0)) || ((dist(x) ?? 0) - (dist(y) ?? 0)));
  $('#searchList').innerHTML = a.length ? `<p class="meta">${a.length} lugar${a.length > 1 ? 'es' : ''}</p>` + a.slice(0, 60).map(p => row(p)).join('') : `<p class="empty">Nada encontrado para "${esc(S.q)}".</p>`;
}
$('#q').addEventListener('input', e => { S.q = e.target.value; renderSearch(); });

/* ---------- sugerir lugar que não está no mapa ---------- */
$('#sugCat').innerHTML = Object.entries(CATS).map(([k, [n]]) =>
  `<label class="chip"><input type="radio" name="cat" value="${k}">${n}</label>`).join('');
$('#sug').addEventListener('toggle', e => { if (e.target.open && S.q && !$('#sugForm').nome.value) $('#sugForm').nome.value = S.q; });
$('#sugForm').addEventListener('submit', async e => {
  e.preventDefault();
  const f = e.target, nome = f.nome.value.trim();
  if (nome.length < 3) return toast('Escreve o nome do lugar.');
  if (!DB) return toast('Sugestões ainda não estão ligadas.');
  const body = { nome, ig: f.ig.value.trim().replace(/^@/, '') || null, bairro: f.bairro.value.trim() || null, cat: f.cat.value || null };
  const btn = f.querySelector('button'); btn.disabled = true;
  try {
    await sb('sugestoes', { method: 'POST', body: JSON.stringify(body), headers: { Prefer: 'return=minimal' } });
    toast('Valeu! O robô confere e põe no mapa amanhã.'); f.reset(); $('#sug').open = false;
  } catch { toast('Não deu pra mandar agora. Tenta de novo daqui a pouco.'); }
  btn.disabled = false;
});
$('#sugg').addEventListener('click', e => { const b = e.target.closest('[data-s]'); if (b) { S.q = $('#q').value = b.dataset.s; renderSearch(); } });

function renderSaved() {
  S.rankMode = 'saved';
  const a = [...S.saved].map(k => BYK.get(k)).filter(Boolean);
  $('#savedList').innerHTML = a.length
    ? a.map(p => row(p)).join('') + (DB && a.length >= 2 ? '<button class="big-btn" id="voteSaved">Votar com os amigos entre os salvos</button>' : '')
    : '<p class="empty">Toque em "Quero ir" na ficha de um lugar pra guardar aqui.</p>';
  const vb = $('#voteSaved'); if (vb) vb.onclick = () => createVote(a.slice(0, 8).map(p => p.k));
}
function renderLists() { renderRank(); renderSearch(); renderSaved(); }
document.addEventListener('click', e => { const r = e.target.closest('.row[data-k]'); if (r) open(+r.dataset.k, true); });

/* ---------- ficha ---------- */
function spark(a) {
  const mn = Math.min(...a) - 2, mx = Math.max(...a) + 2;
  const pts = a.map((v, i) => `${(i / (a.length - 1) * 200).toFixed(1)},${(40 - (v - mn) / (mx - mn) * 36 - 2).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 200 40" preserveAspectRatio="none"><polyline points="${pts}" fill="none" stroke="#fff" stroke-width="2.5" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>`;
}
function open(k, fly) {
  const p = BYK.get(k); if (!p) return;
  S.sel = k; renderMap();
  if (fly) { if (!desk.matches) setView('map'); setTimeout(() => { map.invalidateSize(); map.flyTo([p.lat, p.lng], Math.max(map.getZoom(), 16), { duration: .6 }); }, 50); }
  const h = hy(p), r = R[p.k] || {}, c = CATS[p.cat][1], saved = S.saved.has(k);
  const ig = p.ig ? `https://instagram.com/${encodeURIComponent(p.ig)}` : null, site = safeUrl(p.site);
  const d = h ? (h.delta > 0 ? `subiu ${h.delta} pontos esta semana` : h.delta < 0 ? `caiu ${-h.delta} pontos esta semana` : 'estável esta semana') : '';
  const mx = h ? Math.max(h.ig, h.yt, h.tt, h.nw || 0, h.ls || 0, h.pf || 0, 1) : 1;
  $('#sheet').innerHTML = `
    <div class="grab"><span></span></div>
    <button class="x" id="close" aria-label="Fechar">×</button>
    ${S.pick ? `<div class="pick">Sugestão pra agora <button id="again">Outra</button></div>` : ''}
    <div class="cat" style="--c:${c}">${CATS[p.cat][0]}${S.me ? ' · ' + km(dist(p)) : ''}</div>
    <h2 class="sheet-h">${esc(p.n)}</h2>
    ${p.addr ? `<p class="meta" style="margin:0">${esc(p.addr)}</p>` : ''}
    <div class="links">${ig ? `<a href="${ig}" target="_blank" rel="noopener">@${esc(p.ig)}</a>` : ''}${site && !site.includes('instagram.com') ? `<a href="${esc(site)}" target="_blank" rel="noopener">Site</a>` : ''}${p.tel ? `<span>${esc(p.tel)}</span>` : ''}</div>
    <div class="facts">
      <div><b>${r.preco ? cifr(r.preco) : '?'}</b><span>faixa de preço</span></div>
      <div><b>${r.gasto ? 'R$ ' + r.gasto : '?'}</b><span>gasto médio/pessoa</span></div>
      <div><b>${r.fila_agora != null ? (r.fila_agora ? r.fila_agora + ' min' : 'sem fila') : '?'}</b><span>fila agora</span></div>
    </div>
    ${h ? `<div class="hype"><div class="big">${h.hype}</div>
      <div><p><b>Índice de hype</b>, ${d}.${r.valeu != null && r.n_valeu >= 3 ? ` ${r.valeu}% disseram que valeu o hype.` : ''}</p>${h.serie && h.serie.length > 1 ? spark(h.serie) + '<p style="opacity:.8;font-size:12px">últimas 4 semanas</p>' : ''}</div></div>
      <h3>De onde vem o hype (30 dias)</h3>
      ${(h.listas || []).length ? `<p class="meta" style="margin:0 0 8px"><b>Está em:</b> ${h.listas.map(esc).join(' · ')}</p>` : ''}
      ${[['Rankings e matérias', h.ls || 0], ['Posts do próprio lugar no Instagram (30 dias)', h.pf || 0], ['Posts no Instagram', h.ig], ['Vídeos no YouTube', h.yt], ['Notícias e blogs', h.nw || 0], ['Vídeos do TikTok enviados', h.tt]].map(([n, v]) => `<div class="bar"><span>${n}</span><i style="width:${Math.max(3, v / mx * 100)}%"></i><em>${v}</em></div>`).join('')}
      ${h.cr ? `<p class="meta" style="margin:6px 0 0">${h.cr} perfis diferentes falaram do lugar.</p>` : ''}
      ${(h.posts || []).length ? `<div class="links">${h.posts.map((u, i) => safeUrl(u) ? `<a href="${esc(u)}" target="_blank" rel="noopener">${/instagram\.com|youtu|tiktok\.com\/@/.test(u) ? 'Post ' + (i + 1) : /tiktok\.com\/search/.test(u) ? 'Ver no TikTok' : 'Matéria ' + (i + 1)}</a>` : '').join('')}</div>` : ''}`
    : `<div class="nohype">Ainda sem dados de hype pra este lugar.${r.valeu != null && r.n_valeu >= 3 ? ` ${r.valeu}% disseram que valeu a pena.` : ''}</div>`}
    ${h?.fotos?.length ? `<h3>No Instagram do lugar</h3><div class="menu">${h.fotos.filter(f => safeUrl(f.u) && safeUrl(f.l)).map(f => `<a class="dish" href="${esc(f.l)}" target="_blank" rel="noopener"><img src="${esc(f.u)}" alt="" loading="lazy" referrerpolicy="no-referrer"></a>`).join('')}</div>` : ''}
    <div class="acts">
      <button class="pri" id="save">${saved ? 'Salvo' : 'Quero ir'}</button>
      <a href="https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lng}" target="_blank" rel="noopener">Como chegar</a>
    </div>
    ${DB ? `
    <h3>Você foi? Conta pra galera</h3>
    <form id="rate" class="form">
      <div class="q">Valeu o hype?</div>
      <div class="seg"><label class="chip"><input type="radio" name="valeu" value="1">Valeu</label><label class="chip"><input type="radio" name="valeu" value="0">Não valeu</label></div>
      <div class="q">Faixa de preço</div>
      <div class="seg">${[1, 2, 3, 4].map(n => `<label class="chip"><input type="radio" name="preco" value="${n}">${cifr(n)}</label>`).join('')}</div>
      <div class="two"><label>Gasto por pessoa (R$)<input name="gasto" type="number" min="1" max="2000" inputmode="numeric"></label>
      <label>Fila agora (min)<input name="fila" type="number" min="0" max="180" inputmode="numeric"></label></div>
      <button class="big-btn">Enviar</button>
    </form>
    <h3>Viu um vídeo sobre esse lugar?</h3>
    <form id="linkf" class="form"><input name="url" type="url" placeholder="Cole o link do TikTok ou Reels" required><button class="big-btn">Mandar vídeo</button></form>`
    : '<p class="note">Em breve: contar se valeu o hype, informar preço e fila e mandar vídeos do TikTok sobre o lugar.</p>'}`;
  $('#sheet').classList.add('open'); $('#sheet').scrollTop = 0;
  $('#close').onclick = close;
  $('#save').onclick = () => { saved ? S.saved.delete(k) : S.saved.add(k); store.set('saved', [...S.saved]); renderSaved(); open(k); };
  const ag = $('#again'); if (ag) ag.onclick = decide;
  const rf = $('#rate');
  if (rf) rf.onsubmit = async e => {
    e.preventDefault();
    const f = new FormData(rf), num = n => f.get(n) === null || f.get(n) === '' ? null : +f.get(n);
    const body = { place_k: k, valeu: f.get('valeu') === null ? null : f.get('valeu') === '1', preco: num('preco'), gasto: num('gasto'), fila: num('fila') };
    if (Object.values(body).filter(v => v !== null).length < 2) return toast('Preencha pelo menos um campo.');
    try { await sb('avaliacoes', { method: 'POST', body: JSON.stringify(body), headers: { Prefer: 'return=minimal' } }); toast('Valeu! Sua avaliação foi enviada.'); rf.reset(); loadResumo(); }
    catch { toast('Não deu pra enviar agora. Tente de novo.'); }
  };
  const lf = $('#linkf');
  if (lf) lf.onsubmit = async e => {
    e.preventDefault();
    const url = new FormData(lf).get('url').trim();
    if (!/^https:\/\/(www\.|vm\.|vt\.)?(tiktok\.com|instagram\.com)\//i.test(url)) return toast('Cole um link do TikTok ou do Instagram.');
    try { await sb('links', { method: 'POST', body: JSON.stringify({ place_k: k, url }), headers: { Prefer: 'return=minimal' } }); toast('Vídeo enviado! Ele entra no hype na próxima rodada do robô.'); lf.reset(); }
    catch { toast('Não deu pra enviar agora. Tente de novo.'); }
  };
}
function close() { $('#sheet').classList.remove('open'); S.sel = null; S.pick = false; renderMap(); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') { close(); closeVote(); } });
map.on('click', close);

/* ---------- decide pra mim (entre os lugares visíveis no mapa) ---------- */
function decide() {
  if (!desk.matches) setView('map');
  const b = map.getBounds();
  let a = filtered().filter(p => b.contains([p.lat, p.lng]));
  if (!a.length) return toast('Nenhum lugar nesta parte do mapa. Afaste o zoom ou mude o filtro.');
  if (a.length > 1) a = a.filter(p => p.k !== S.sel);
  const w = p => 1 + (hy(p)?.hype || 0) ** 2 / 50 + (R[p.k]?.valeu || 0) / 20;
  let r = Math.random() * a.reduce((t, p) => t + w(p), 0);
  const p = a.find(x => (r -= w(x)) <= 0) || a[0];
  S.pick = true; open(p.k, true);
}
$('#decide').onclick = decide;

/* ---------- votação em grupo ---------- */
async function createVote(ks) {
  try {
    const [g] = await sb('grupos', { method: 'POST', body: JSON.stringify({ opcoes: ks }), headers: { Prefer: 'return=representation' } });
    location.hash = 'g-' + g.id;
  } catch { toast('Não deu pra criar a votação agora.'); }
}
async function showVote(id) {
  const box = $('#vote'); box.classList.add('open');
  box.innerHTML = '<div class="vote-card"><p>Carregando votação…</p></div>';
  try {
    const [g] = await sb(`grupos?id=eq.${encodeURIComponent(id)}&select=opcoes`);
    if (!g) throw 0;
    const votos = await sb(`votos?grupo=eq.${encodeURIComponent(id)}&select=quem,place_k,voto`);
    const opts = g.opcoes.map(k => BYK.get(k)).filter(Boolean);
    const quem = store.get('nome', '');
    const tally = k => votos.filter(v => v.place_k === k && v.voto).length;
    const people = new Set(votos.map(v => v.quem));
    const mine = new Set(votos.filter(v => v.quem === quem).map(v => v.place_k));
    const link = location.href.split('#')[0] + '#g-' + id;
    box.innerHTML = `<div class="vote-card">
      <button class="x" id="vclose" aria-label="Fechar">×</button>
      <h2>Onde a gente vai?</h2>
      <p class="meta">${people.size === 1 ? '1 pessoa votou' : people.size + ' pessoas votaram'}. Mande o link pros amigos.</p>
      <div class="share"><input readonly value="${esc(link)}" id="vlink"><button id="vcopy">${navigator.share ? 'Compartilhar' : 'Copiar'}</button></div>
      <form id="vform">
        <label class="q">Seu nome<input name="quem" value="${esc(quem)}" maxlength="40" required></label>
        ${opts.map(p => `<div class="vopt"><span><b>${esc(p.n)}</b><span class="meta">${CATS[p.cat][0]}${hy(p) ? ' · hype ' + hy(p).hype : ''} · ${tally(p.k)} quer${tally(p.k) === 1 ? '' : 'em'}</span></span>
          <label class="chip"><input type="checkbox" name="k" value="${p.k}" ${mine.has(p.k) ? 'checked' : ''}>Topo</label></div>`).join('')}
        <button class="big-btn">${mine.size ? 'Atualizar meu voto' : 'Votar'}</button>
      </form>
      ${votos.length ? `<p class="meta">Mais votado até agora: <b>${esc(opts.slice().sort((a, b) => tally(b.k) - tally(a.k))[0].n)}</b></p>` : ''}
    </div>`;
    $('#vclose').onclick = () => { history.replaceState(null, '', location.pathname); closeVote(); };
    $('#vcopy').onclick = async () => {
      try { if (navigator.share) await navigator.share({ title: 'Onde a gente vai?', url: link }); else { await navigator.clipboard.writeText(link); toast('Link copiado!'); } } catch {}
    };
    $('#vform').onsubmit = async e => {
      e.preventDefault();
      const f = new FormData(e.target), nome = f.get('quem').trim(); if (!nome) return;
      store.set('nome', nome);
      const yes = new Set(f.getAll('k').map(Number));
      const rows = opts.map(p => ({ grupo: id, quem: nome, place_k: p.k, voto: yes.has(p.k) }));
      try {
        await sb('votos?on_conflict=grupo,quem,place_k', { method: 'POST', body: JSON.stringify(rows), headers: { Prefer: 'resolution=merge-duplicates,return=minimal' } });
        toast(mine.size ? 'Voto atualizado!' : 'Voto registrado!'); showVote(id);
      } catch { toast('Não deu pra votar agora.'); }
    };
  } catch { box.innerHTML = '<div class="vote-card"><button class="x" id="vclose">×</button><p>Votação não encontrada.</p></div>'; $('#vclose').onclick = closeVote; }
}
function closeVote() { $('#vote').classList.remove('open'); }
function route() { const m = location.hash.match(/^#g-([0-9a-f-]{36})$/); if (m && DB) showVote(m[1]); else closeVote(); }
addEventListener('hashchange', route);

/* ---------- abas ---------- */
const desk = matchMedia('(min-width: 900px)');
function setView(v) {
  document.body.dataset.v = v;
  if (v !== 'map') document.body.dataset.p = v;
  store.set('view', v); markNav();
  if (v === 'map') setTimeout(() => map.invalidateSize(), 30);
}
function markNav() {
  const cur = desk.matches ? document.body.dataset.p : document.body.dataset.v;
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('on', b.dataset.v === cur));
}
$('#nav').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { if (!desk.matches) close(); setView(b.dataset.v); } });
desk.addEventListener('change', () => { markNav(); map.invalidateSize(); });

let tt;
function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(tt); tt = setTimeout(() => t.classList.remove('on'), 3500); }

function renderAll() { renderFilters(); renderMap(); renderLists(); }

/* ---------- carregar dados ---------- */
async function loadResumo() {
  if (!DB) return;
  try { R = Object.fromEntries((await sb('resumo?select=*')).map(r => [r.place_k, r])); renderAll(); } catch {}
}
(async () => {
  setView(store.get('view', 'map'));
  try {
    P = await (await fetch('data/places.json', { cache: 'no-cache' })).json();
    // lugares novos que a base aberta ainda não tem (o robô acha pelos posts e põe aqui)
    try { P = P.concat(await (await fetch('data/extras.json', { cache: 'no-cache' })).json()); } catch {}
    BYK = new Map(P.map(p => [p.k, p]));
    S.saved = new Set([...S.saved].filter(k => BYK.has(k)));
  } catch { toast('Não deu pra carregar os lugares. Verifique a internet.'); }
  try { const h = await (await fetch('data/hype.json', { cache: 'no-cache' })).json(); H = h.lugares || {}; hypeAt = h.atualizado; } catch {}
  $('#loading').remove();
  $('.legend').hidden = !hasHype();
  renderAll(); loadResumo(); route();
})();

/* ---------- instalar como app (PWA) ---------- */
let installEvt = null;
addEventListener('beforeinstallprompt', e => { e.preventDefault(); installEvt = e; $('#install').style.display = 'block'; });
$('#install').onclick = async () => { if (!installEvt) return; installEvt.prompt(); await installEvt.userChoice; installEvt = null; $('#install').style.display = 'none'; };
if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol)) navigator.serviceWorker.register('sw.js').catch(() => {});
}
