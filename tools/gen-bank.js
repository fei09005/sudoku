// 重新產生 index.html 裡的內建題庫（BANK）。
// 用法：node tools/gen-bank.js [每個難度幾題，預設 24] > bank.txt
// 再把輸出貼到 index.html 的 `const BANK = ...;` 位置。
const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const src = html.slice(html.indexOf('// ==ENGINE START=='), html.indexOf('// ==ENGINE END=='));
const E = new Function(src + '\nreturn SudokuEngine;')()();

const per = Number(process.argv[2] || 24);
const rand = E.mulberry32(Date.now() >>> 0);
const out = {};
for (const diff of ['easy', 'medium', 'hard', 'expert']) {
  out[diff] = [];
  while (out[diff].length < per) {
    const r = E.generate(diff, rand);
    if (!r || r.fallback) continue;
    out[diff].push(E.toStr(r.puzzle));
    process.stderr.write(`${diff} ${out[diff].length}/${per}\r`);
  }
  process.stderr.write('\n');
}
console.log('{\n' + Object.entries(out).map(([k, v]) =>
  `  ${k}: [\n` + v.map(s => `    '${s}',`).join('\n') + '\n  ],').join('\n') + '\n}');
