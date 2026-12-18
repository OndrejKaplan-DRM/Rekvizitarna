// Kontrola stránky inventáře v Chromiu: načtení, výběr předmětu, akce pohybu, chyby v konzoli, snímky.
// node tools/ui_check.mjs <out_prefix> [id_předmětu …]
import { createRequire } from 'module';
import fs from 'fs';
import path from 'path';
const require = createRequire('/opt/npm-tools/node_modules/');
const { chromium } = require('playwright');

const SITE = path.join(path.dirname(new URL(import.meta.url).pathname), '..', 'site');
const THREE_DIR = '/tmp/cdn/node_modules/three';
const [outPrefix, ...ids] = process.argv.slice(2);
// /_blob/<id> z artefaktu → místní soubor (modely nové v site/, v1 v inventáři)
const blob = {};
const dbu = path.join(SITE, '..', 'db', 'urls.json');
if (fs.existsSync(dbu)) for (const [f, u] of Object.entries(JSON.parse(fs.readFileSync(dbu, 'utf8')))) blob[u] = path.join(SITE, f);
const inv = '/home/claude/inv/log/glb_urls.json';
if (fs.existsSync(inv)) for (const [id, u] of Object.entries(JSON.parse(fs.readFileSync(inv, 'utf8')))) blob[u] = `/home/claude/inv/glb/${id}.glb`;
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png',
  '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary' };

const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1500, height: 880 } });
const errors = [];
page.on('pageerror', (e) => errors.push(String(e)));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
await page.route('**/*', async (route) => {
  const url = route.request().url();
  if (url.startsWith('https://cdn.jsdelivr.net/npm/three@0.170.0/')) {
    return route.fulfill({ body: fs.readFileSync(path.join(THREE_DIR, url.split('three@0.170.0/')[1])), contentType: 'text/javascript' });
  }
  if (url.startsWith('http://rekv.local/_blob/')) {
    const f = blob['/_blob/' + url.split('/_blob/')[1]];
    if (!f || !fs.existsSync(f)) return route.fulfill({ status: 404, body: 'chybí blob' });
    return route.fulfill({ body: fs.readFileSync(f), contentType: 'model/gltf-binary' });
  }
  if (url.startsWith('http://rekv.local/')) {
    const f = path.join(SITE, decodeURIComponent(url.replace('http://rekv.local/', '').split('#')[0]) || 'index.html');
    if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: 'chybí ' + f });
    return route.fulfill({ body: fs.readFileSync(f), contentType: types[path.extname(f)] || 'application/octet-stream' });
  }
  return route.abort();
});
const shots = [];
async function shot(name) {
  const f = `${outPrefix}_${name}.jpg`;
  await page.screenshot({ path: f, type: 'jpeg', quality: 82 });
  shots.push(f);
}
await page.goto('http://rekv.local/index.html');
await page.waitForFunction(() => document.querySelector('#loading')?.style.display === 'none', null, { timeout: 120000 });
await page.waitForTimeout(800);
await shot('start');
for (const id of ids) {
  await page.evaluate((i) => { location.hash = '#' + i; }, id);
  const name = await page.evaluate((i) => {
    const items = [...document.querySelectorAll('.item')];
    const it = items.find((x) => x.querySelector('img')?.getAttribute('src')?.includes(i));
    it?.click();
    return it ? it.querySelector('.n')?.textContent : null;
  }, id);
  await page.waitForFunction(() => document.querySelector('#loading')?.style.display === 'none', null, { timeout: 120000 });
  await page.waitForTimeout(600);
  await shot(id);
  const acts = await page.$$eval('#actions .btn', (b) => b.map((x) => x.textContent));
  if (acts.includes('Otevřít')) {
    await page.evaluate(() => [...document.querySelectorAll('#actions .btn')].find((b) => b.textContent === 'Otevřít').click());
    await page.waitForTimeout(2200);
    await shot(id + '_otevreno');
  }
  console.log(JSON.stringify({ id, name, actions: acts }));
}
fs.writeFileSync(`${outPrefix}_ui.json`, JSON.stringify({ shots, errors }, null, 1));
console.log(JSON.stringify({ errors: errors.slice(0, 8) }));
await browser.close();
