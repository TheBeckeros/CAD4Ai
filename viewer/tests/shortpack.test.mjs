// A pack that only names what the page holds gives the same parts as the whole one, a held mesh is never bent by the scene, and a page
// that lacks one asks for everything. Run by test_shortpack.py (which makes the packs): node tests/shortpack.test.mjs FOLDER
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
const dir = process.argv[2];
if (!dir) { console.log('skipped: test_shortpack.py runs this'); process.exit(0); }
const src = readFileSync(new URL('../appjs/02-model.js', import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const cut = (a, b) => src.slice(src.indexOf(a), src.indexOf(b, src.indexOf(a)));
const buf = n => { const b = readFileSync(join(dir, n)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const asked = [], answers = [];
const fetch = async url => { asked.push(url); return { ok: true, arrayBuffer: async () => buf(answers.shift()) }; };
const { unpackMesh, readNativeParts } = new Function('fetch', 'placeThreads', 'toThreeParts',
  cut('// `held`:', '// The analysis (faces') + cut('const heldMeshes', '// pack colours') + 'return { unpackMesh, readNativeParts };')(fetch, () => null, p => p);
const plain = parts => parts.map(p => { const g = p.place(); return [p.name, p.sig, p.color, p.faceRanges, [...g.positions], [...g.normals], [...g.index]]; });

const held = { tag: '', meshes: new Map() }, want = plain(unpackMesh(buf('full')));
answers.push('first', 'short');
const before = await readNativeParts('m', false, held);
assert(!asked[0].includes('have=') && held.tag && held.meshes.size === 7);
for (const p of before) p.place().positions.fill(99);      // a cable chain bends its part in place
const tag = held.tag;
assert.deepEqual(plain(await readNativeParts('m', false, held)), want);
assert(asked[1].endsWith('have=' + tag) && held.tag !== tag && held.meshes.size === 7, 'it holds the new model now, not both');

held.meshes.clear(); held.tag = tag; answers.push('short', 'full');     // it lacks what it named: everything anew
assert.deepEqual(plain(await readNativeParts('m', false, held)), want);
assert(asked[2].includes('have=') && !asked[3].includes('have='));
console.log('OK');
