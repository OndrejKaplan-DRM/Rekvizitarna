// Snímky ke kritice: stejný prohlížeč jako pro Ondřeje, několik pohledů do jedné montáže.
// node review.mjs <model.glb> <views.json> <out_prefix> [meta.json]
// views.json: [{name, yaw, pitch, dist, target?, clay?, wire?, w?, h?, wait?}]
import { createRequire } from 'module';
import fs from 'fs';
import path from 'path';
const require = createRequire('/opt/npm-tools/node_modules/');
const { chromium } = require('playwright');

const [glbPath, viewsPath, outPrefix, metaPath] = process.argv.slice(2);
const views = JSON.parse(fs.readFileSync(viewsPath, 'utf8'));
const meta = metaPath ? JSON.parse(fs.readFileSync(metaPath, 'utf8')) : {};
const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), '..');
const THREE_DIR = '/tmp/cdn/node_modules/three';
const page_html = `<!doctype html><html><head><meta charset="utf-8">
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js",
"three/addons/":"https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/"}}</script></head>
<body style="margin:0;background:#000"><canvas id="c" width="900" height="900"></canvas>
<script type="module">
import { createViewer } from 'http://atelier.local/viewer/core.js';
const v = createViewer(document.getElementById('c'), { shots: true, hideWaterInClay: true });
window.__v = v;
window.__ready = (async () => { await v.load('http://atelier.local/model.glb', ${JSON.stringify(meta)}); return true; })();
</script></body></html>`;

const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 900, height: 900 } });
const errors = [];
page.on('pageerror', (e) => errors.push(String(e)));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
await page.route('**/*', async (route) => {
  const url = route.request().url();
  if (url.startsWith('https://cdn.jsdelivr.net/npm/three@0.170.0/')) {
    const f = path.join(THREE_DIR, url.replace('https://cdn.jsdelivr.net/npm/three@0.170.0/', ''));
    return route.fulfill({ body: fs.readFileSync(f), contentType: 'text/javascript' });
  }
  if (url === 'http://atelier.local/page.html') return route.fulfill({ body: page_html, contentType: 'text/html' });
  if (url === 'http://atelier.local/model.glb') return route.fulfill({ body: fs.readFileSync(glbPath), contentType: 'model/gltf-binary' });
  if (url.startsWith('http://atelier.local/')) {
    const f = path.join(ROOT, url.replace('http://atelier.local/', ''));
    return route.fulfill({ body: fs.readFileSync(f), contentType: f.endsWith('.js') ? 'text/javascript' : 'application/octet-stream' });
  }
  return route.abort();
});
await page.goto('http://atelier.local/page.html');
await page.waitForFunction(() => window.__ready, null, { timeout: 120000 });
await page.evaluate(() => window.__ready);
const shots = [];
for (const view of views) {
  const t0 = Date.now();
  const data = await page.evaluate(async (vw) => {
    const v = window.__v;
    const w = vw.w || 900, h = vw.h || 900;
    v.resize(w, h);
    v.setClay(!!vw.clay); v.setWire(!!vw.wire);
    for (const [id, r] of Object.entries(v.rigs)) { const x = (vw.rig || {})[id] ?? 0; r.x = x; r.target = x; r.v = 0; }
    v.setView(vw.yaw, vw.pitch, vw.dist ?? 2.4, vw.target ?? null);
    for (let i = 0; i < (vw.frames || 2); i++) v.tick(vw.dt ?? 1 / 30);
    const info = v.info().render;
    return { url: v.renderer.domElement.toDataURL('image/jpeg', 0.9), calls: info.calls, tris: info.triangles };
  }, view);
  const file = `${outPrefix}_${view.name}.jpg`;
  fs.writeFileSync(file, Buffer.from(data.url.split(',')[1], 'base64'));
  shots.push({ name: view.name, file, calls: data.calls, tris: data.tris, ms: Date.now() - t0 });
}
fs.writeFileSync(`${outPrefix}_shots.json`, JSON.stringify({ shots, errors }, null, 1));
console.log(JSON.stringify({ n: shots.length, errors: errors.slice(0, 5), calls: shots.map((s) => s.calls) }));
await browser.close();
