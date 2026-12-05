import { gzipSync } from 'node:zlib';
import { readFileSync, readdirSync } from 'node:fs';
import { resolve, join } from 'node:path';

const appRoot = resolve(import.meta.dirname, '..');
const distRoot = join(appRoot, 'dist');
const html = readFileSync(join(distRoot, 'index.html'), 'utf8');
const budget = JSON.parse(readFileSync(join(appRoot, 'size-budget.json'), 'utf8'));
const assets = readdirSync(join(distRoot, 'assets'));
const referenced = new Set(
  [...html.matchAll(/(?:src|href)="([^"]+\.(?:js|css))"/g)].map((match) =>
    match[1].split('/').at(-1),
  ),
);

const sizes = { js: 0, css: 0 };
for (const filename of referenced) {
  if (!filename || !assets.includes(filename)) continue;
  const kind = filename.endsWith('.js') ? 'js' : 'css';
  sizes[kind] += gzipSync(readFileSync(join(distRoot, 'assets', filename))).byteLength;
}

const jsKb = sizes.js / 1000;
const cssKb = sizes.css / 1000;
console.log(`Initial JS: ${jsKb.toFixed(2)} kB gzip (budget ${budget.initial_js_gzip_kb} kB)`);
console.log(`Initial CSS: ${cssKb.toFixed(2)} kB gzip (budget ${budget.initial_css_gzip_kb} kB)`);

if (jsKb > budget.initial_js_gzip_kb || cssKb > budget.initial_css_gzip_kb) {
  process.exitCode = 1;
}
