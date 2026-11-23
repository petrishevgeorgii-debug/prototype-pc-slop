// SPDX-License-Identifier: GPL-2.0-or-later
// Writes texts.h (the native window's texts) from launcher/web/app.js's TEXT and RELEASES:
//   node launcher/native/make_texts.js
const fs = require('fs');
const path = require('path');
const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'app.js'), 'utf8');
const cut = (from, to) => src.slice(src.indexOf(from), src.indexOf(to));
const { TEXT, RELEASES } = new Function(cut('const TEXT = {', 'let L = TEXT.ru;') +
    cut('const RELEASES = {', '// ---------------------------------------------------------------- api') +
    'return { TEXT, RELEASES };')();
const all = {};
for (const lang of Object.keys(TEXT)) all[lang] = { ...TEXT[lang], releases: RELEASES[lang] };
const json = JSON.stringify(all);
// String literals stay under MSVC's 16 KB: cut at 4000 UTF-8 bytes, never inside a character.
const bytes = Buffer.from(json, 'utf8'), parts = [];
for (let at = 0; at < bytes.length;) {
    let end = Math.min(at + 4000, bytes.length);
    while (end < bytes.length && (bytes[end] & 0xc0) === 0x80) end--;
    parts.push(bytes.slice(at, end).toString('utf8'));
    at = end;
}
const out = '// SPDX-License-Identifier: GPL-2.0-or-later\n' +
    '// The launcher texts (Russian and English), the same as launcher/web/app.js. Generated from it.\n' +
    '#pragma once\nstatic const char kTexts[] =\n' + parts.map(p => 'R"j(' + p + ')j"\n').join('') + ';\n';
fs.writeFileSync(path.join(__dirname, 'texts.h'), out);
