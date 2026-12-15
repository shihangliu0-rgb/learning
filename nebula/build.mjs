// Build: bundles src/main.js (+ three.js) into a single self-contained index.html
// Usage: node build.mjs [outFile]
import { build } from 'esbuild';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = resolve(here, process.argv[2] || '../index.html');

const result = await build({
  entryPoints: [resolve(here, 'src/main.js')],
  bundle: true,
  format: 'iife',
  write: false,
  minify: true,
  target: ['es2020'],
  legalComments: 'none',
  logLevel: 'warning',
});

const js = result.outputFiles[0].text.replace(/<\/script/gi, '<\\/script');
const template = readFileSync(resolve(here, 'src/template.html'), 'utf8');
const html = template.replace('/*__NEBULA_BUNDLE__*/', () => js);
writeFileSync(outFile, html);
console.log(`built ${outFile} (${(html.length / 1024).toFixed(0)} KB)`);
