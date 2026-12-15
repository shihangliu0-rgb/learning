import { build } from 'esbuild';
import { readFileSync, writeFileSync } from 'node:fs';
const r = await build({ entryPoints: ['./src/test_entry.js'], bundle: true, format: 'iife', write: false, minify: false, target: ['es2020'], logLevel: 'warning' });
const js = r.outputFiles[0].text.replace(/<\/script/gi, '<\\/script');
const tpl = readFileSync('./src/template.html', 'utf8');
writeFileSync('/tmp/test.html', tpl.replace('/*__NEBULA_BUNDLE__*/', () => js));
console.log('ok', (js.length/1024).toFixed(0), 'KB');
