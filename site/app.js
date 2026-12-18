// Rekvizitárna – stránka pro Ondřeje: seznam předmětů, 3D náhled, iterace, čísla, práce, pohyb, vzhledy.
// Data: catalog.json (generuje tools/catalog.py). Model: GLB z úložiště artefaktu (/_blob/…).
import { createViewer } from './core.js';

const $ = (s) => document.querySelector(s);
function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
}
const nf = (x, d = 0) => (x ?? 0).toLocaleString('cs-CZ', { maximumFractionDigits: d, minimumFractionDigits: d });
const mb = (b) => (b >= 1e6 ? `${nf(b / 1e6, 2)} MB` : `${nf(b / 1e3, 0)} kB`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const v = createViewer($('#c'), { bg: 0x161a1f });
const st = { cat: null, obj: null, it: null, skin: null, tier: 'mid', mode: 'tex', filter: 'vse', q: '', loadId: 0 };
const TIER_NAMES = { hi: 'vysoký (2048 px)', mid: 'střední (1024 px)', low: 'nízký (512 px, T460)', one: 'jediný' };

function resize() {
  const r = $('#stage').getBoundingClientRect();
  v.resize(Math.max(200, r.width), Math.max(200, r.height));
}
new ResizeObserver(resize).observe($('#stage'));
(function loop() { v.tick(); requestAnimationFrame(loop); })();

const cat = await (await fetch('./catalog.json')).json();
st.cat = cat;
const all = cat.objects;
$('#sum').textContent = `${all.length} předmětů · ${all.reduce((a, o) => a + o.iterations.length, 0)} iterací · ` +
  `${all.filter((o) => o.iterations.length > 1).length} přepracovaných · data ${cat.generated.slice(0, 10)}`;
$('#q').addEventListener('input', (e) => { st.q = e.target.value.toLowerCase(); renderList(); });

function latest(o) { return o.iterations[o.iterations.length - 1]; }

function renderList() {
  const box = $('#list');
  box.replaceChildren();
  const f = h('div', { class: 'filters' });
  for (const [id, name] of [['vse', 'Vše'], ['nove', 'Přepracované'], ['stare', 'Jen v1']]) {
    f.append(h('button', { class: 'chip' + (st.filter === id ? ' on' : ''), onclick: () => { st.filter = id; renderList(); } }, name));
  }
  box.append(f);
  const groups = {};
  for (const o of all) {
    const reworked = o.iterations.length > 1;
    if (st.filter === 'nove' && !reworked) continue;
    if (st.filter === 'stare' && reworked) continue;
    if (st.q && !(o.name + ' ' + o.category + ' ' + o.id).toLowerCase().includes(st.q)) continue;
    (groups[o.category] ||= []).push(o);
  }
  const order = Object.keys(groups).sort((a, b) => (groups[b].some((o) => o.iterations.length > 1) - groups[a].some((o) => o.iterations.length > 1)) || a.localeCompare(b, 'cs'));
  for (const g of order) {
    box.append(h('div', { class: 'group' }, g));
    for (const o of groups[g]) {
      const it = latest(o);
      box.append(h('div', { class: 'item' + (st.obj === o ? ' sel' : ''), onclick: () => select(o), role: 'button', tabindex: 0 },
        h('img', { src: o.thumb, alt: '', loading: 'lazy' }),
        h('div', {}, h('div', { class: 'n' }, o.name, h('span', { class: 'badge' + (o.iterations.length > 1 ? '' : ' old') }, `v${it.v}`)),
          h('div', { class: 'm' }, `${nf(it.tris)} △ · ${it.skins.length} ${it.skins.length === 1 ? 'vzhled' : 'vzhledy'}`))));
    }
  }
}

function select(o, vIt = null) {
  st.obj = o;
  st.it = vIt ? o.iterations.find((i) => i.v === vIt) : latest(o);
  st.skin = st.it.skins[0];
  st.tier = st.skin.tiers.mid ? 'mid' : Object.keys(st.skin.tiers)[0];
  renderList(); load(); renderCard();
  try { history.replaceState(null, '', `#${o.id.replace(/_/g, '-')}-v${st.it.v}`); } catch (e) { /* rámec artefaktu může adresu nepustit */ }
}

async function load() {
  const id = ++st.loadId;
  const file = st.skin.tiers[st.tier];
  $('#loading').style.display = 'grid';
  $('#loading').textContent = `Načítám ${st.obj.name} v${st.it.v} (${mb(file.bytes)})…`;
  const meta = { ...st.obj, joints: st.it.joints ?? st.obj.joints, staging: st.obj.staging };
  await v.load(file.url, meta);
  if (id !== st.loadId) return;
  v.setClay(st.mode === 'clay'); v.setWire(st.mode === 'wire');
  for (const s of st.obj.states || []) if (s.default) applyState(s);
  v.setView(0.45, 0.12, st.obj.view_dist ?? 2.3);
  $('#loading').style.display = 'none';
  renderTools(); renderActions();
}

function renderTools() {
  const t = $('#tools');
  t.replaceChildren();
  for (const [id, name] of [['tex', 'Textura'], ['clay', 'Hlína'], ['wire', 'Drát']]) {
    t.append(h('button', { class: 'btn' + (st.mode === id ? ' on' : ''), onclick: () => { st.mode = id; v.setClay(id === 'clay'); v.setWire(id === 'wire'); renderTools(); } }, name));
  }
  const tiers = Object.keys(st.skin.tiers);
  if (tiers.length > 1) {
    t.append(h('span', { class: 'lab' }, 'Stupeň'));
    for (const k of tiers) t.append(h('button', { class: 'btn' + (st.tier === k ? ' on' : ''), title: TIER_NAMES[k], onclick: () => { st.tier = k; load(); renderCard(); } }, k));
  }
  t.append(h('span', { class: 'lab' }, 'Slunce'));
  const sl = h('input', { type: 'range', min: -3.1, max: 3.1, step: 0.01, value: 0.6, class: 'slider', 'aria-label': 'Směr slunce' });
  sl.addEventListener('input', () => v.setSun(+sl.value));
  t.append(sl);
  const rot = h('button', { class: 'btn', onclick: () => { const on = !rot.classList.contains('on'); rot.classList.toggle('on', on); v.setAutoRotate(on); } }, 'Otáčet');
  t.append(rot);
}

function applyState(s) {
  if (s.hide) v.setVisible(s.hide, false);
  if (s.show) v.setVisible(s.show, true);
  for (const [j, x] of Object.entries(s.joints || {})) { const r = v.rigs[j]; if (r) r.target = x; }
}

async function runAction(a, btn) {
  btn?.classList.add('act');
  for (const step of a.seq) {
    if (typeof step === 'number') { await sleep(step); continue; }
    const [j, x, o = {}] = step;
    const r = v.rigs[j];
    if (!r) continue;
    Object.assign(r, o);
    r.target = x;
  }
  await sleep(600);
  btn?.classList.remove('act');
}

function renderActions() {
  const a = $('#actions');
  a.replaceChildren();
  const o = st.obj;
  if (o.states?.length) {
    a.append(h('span', { class: 'lab' }, 'Stav'));
    for (const s of o.states) a.append(h('button', { class: 'btn', onclick: () => applyState(s) }, s.name));
  }
  if (o.actions?.length) {
    a.append(h('span', { class: 'lab' }, 'Pohyb'));
    for (const x of o.actions) { const b = h('button', { class: 'btn', onclick: () => runAction(x, b) }, x.name); a.append(b); }
  }
  for (const j of o.joints || []) {
    if (!v.rigs[j.id]) continue;
    a.append(h('span', { class: 'lab' }, j.name || j.id));
    const s = h('input', { type: 'range', min: j.limits[0], max: j.limits[1], step: 0.5, value: 0, class: 'slider', 'aria-label': j.name || j.id });
    s.addEventListener('input', () => { v.rigs[j.id].target = +s.value; });
    a.append(s);
  }
  if (st.it.skins.length > 1) {
    a.append(h('span', { class: 'lab' }, 'Vzhled'));
    for (const sk of st.it.skins) {
      a.append(h('button', { class: 'btn' + (sk === st.skin ? ' on' : ''), onclick: () => { st.skin = sk; if (!sk.tiers[st.tier]) st.tier = Object.keys(sk.tiers)[0]; load(); renderCard(); } },
        h('span', { class: 'sw', style: `background:${sk.swatch || '#888'}` }), sk.name));
    }
  }
}

function row(k, val, num = true) { return h('tr', {}, h('td', {}, k), h('td', { class: num ? 'num' : '' }, val)); }

function renderCard() {
  const o = st.obj, it = st.it, sk = st.skin, f = sk.tiers[st.tier];
  const c = $('#card');
  c.replaceChildren();
  c.append(h('h2', {}, o.name), h('div', { class: 'cat' }, `${o.category} · ${o.id}`), h('p', {}, o.description || ''));
  c.append(h('h3', {}, 'Iterace'));
  const iters = h('div', { class: 'iters' });
  for (const i of o.iterations) iters.append(h('button', { class: 'chip' + (i === it ? ' on' : ''), onclick: () => select(o, i.v) }, `v${i.v} · ${i.date}`));
  c.append(iters, h('p', { class: 'note' }, it.label || ''));
  const g = f.gpu_textures + f.gpu_geometry, cpu = f.cpu_decoded + f.gpu_geometry;
  c.append(h('h3', {}, 'Čísla'), h('table', {},
    row('Rozměr (š × v × h)', o.size_m ? `${o.size_m.map((x) => nf(x, 2)).join(' × ')} m` : '–'),
    row('Trojúhelníky', `${nf(it.tris)}${it.tris_by_material ? ' (' + Object.entries(it.tris_by_material).map(([k, x]) => `${k} ${nf(x)}`).join(', ') + ')' : ''}`),
    row('Vrcholy', nf(it.verts)),
    row('Volání kreslení', nf(it.draws)),
    row('Textury', it.atlas ? `atlas ${it.atlas} px, texel ${nf(it.texel_mm, 1)} mm, pokrytí UV ${nf(it.coverage * 100)} %` : 'žádné (barvy materiálů)', false),
    row(`Soubor (${TIER_NAMES[st.tier] || st.tier})`, `${mb(f.bytes)}${f.gzip ? ` · gzip ${mb(f.gzip)}` : ''}`),
    row('Paměť grafiky (odhad)', `${mb(g)} (textury ${mb(f.gpu_textures)} vč. mipmap)`),
    row('Paměť procesoru po načtení (odhad)', mb(cpu))));
  const w = it.work || {};
  c.append(h('h3', {}, 'Práce'), h('table', {},
    row('Kolikátá iterace', `${it.v}.`),
    row('Čas práce', w.minutes != null ? `${nf(w.minutes)} min${w.estimate ? ' (odhad)' : ''}` : '–'),
    row('Běhů sestavení', w.runs != null ? nf(w.runs) : '–'),
    row('Délka zdrojů', w.source_chars ? `${nf(w.source_chars)} znaků` : '–'),
    row('Sestavení (stroj)', w.build_s != null ? `${nf(w.build_s, 1)} s${w.steps ? ' (' + Object.entries(w.steps).map(([k, x]) => `${k} ${nf(x, 1)} s`).join(', ') + ')' : ''}` : '–', false)),
    ...(w.note ? [h('p', { class: 'note' }, w.note)] : []));
  c.append(h('p', { class: 'note' }, h('a', { href: `https://github.com/OndrejKaplan-DRM/Rekvizitarna/tree/main/objects/${o.id}/v${String(it.v).padStart(2, '0')}`, target: '_blank', style: 'color:var(--acc2)' }, 'Zdroje této iterace na GitHubu')));
  const ins = o.inspiration || {};
  c.append(h('h3', {}, 'Odkud'), h('p', { class: 'note' }, h('b', {}, (ins.kind || 'vlastní nápad') + '. '), ins.note || ''));
  c.append(h('h3', {}, 'Pohyb a stavy'), h('p', { class: 'note' }, h('b', {}, o.dynamic ? 'Dynamický. ' : 'Statický. '), o.motion || 'Nehýbe se.'));
  if (o.joints?.length) c.append(h('table', {}, ...o.joints.map((j) => row(j.name || j.id, `${j.type === 'hinge' ? 'pant' : 'posuv'} ${j.limits[0]}–${j.limits[1]}${j.type === 'hinge' ? '°' : ' m'}, pružina k=${j.k ?? 40}, tlumení ${j.zeta ?? 0.55}`, false))));
  c.append(h('h3', {}, 'Vzhledy'));
  for (const s of it.skins) {
    const t = Object.entries(s.tiers).map(([k, x]) => `${k} ${mb(x.bytes)} / GPU ${mb(x.gpu_textures + x.gpu_geometry)}`).join(' · ');
    c.append(h('p', { class: 'note' }, h('span', { class: 'sw', style: `background:${s.swatch || '#888'}` }), h('b', {}, s.name), h('br'), t,
      s.compose_s ? ` · složení vzhledu ${nf(s.compose_s, 1)} s` : ''));
  }
  if (it.critique) {
    const cr = it.critique;
    c.append(h('h3', {}, `Kritika (moje sebehodnocení${cr.by ? ', ' + cr.by : ''})`));
    for (const [k, x] of Object.entries(cr.scores || {})) {
      c.append(h('div', { class: 'score' }, h('span', {}, k), h('div', { class: 'track' }, h('div', { class: 'fill', style: `width:${(x / 5) * 100}%` })), h('span', {}, x)));
    }
    for (const n of cr.notes || []) c.append(h('p', { class: 'note' }, '• ' + n));
    if (cr.next?.length) c.append(h('p', { class: 'note' }, h('b', {}, 'Příště: '), cr.next.join('; ')));
  }
  if (it.sheet) {
    c.append(h('h3', {}, 'Snímky ke kritice'), h('a', { href: it.sheet, target: '_blank' }, h('img', { class: 'sheet', src: it.sheet, alt: 'Montáž snímků ke kritice' })));
  }
  const prev = o.iterations.find((i) => i.v === 1);
  if (prev && it.v > 1 && prev.thumb_big && it.thumb_big) {
    c.append(h('h3', {}, 'Před a po'), h('div', { class: 'cmp' }, h('img', { src: prev.thumb_big, alt: 'v1' }), h('img', { src: it.thumb_big, alt: `v${it.v}` })));
  }
}

const m = location.hash.match(/^#(.+?)(?:-v(\d+))?$/);
const want = m ? m[1].replace(/-/g, '_') : null;
const first = (want && all.find((o) => o.id === want)) || all.find((o) => o.iterations.length > 1) || all[0];
select(first, m && m[2] ? +m[2] : null);
resize();
