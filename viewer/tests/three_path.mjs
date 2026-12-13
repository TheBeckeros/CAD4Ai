// Where the tests find three.js and three-mesh-bvh: the viewer's own copy (viewer/vendor, git-ignored, made by a saved project or
// by a first start) or an npm install (npm ci --prefix viewer/deps, or CAD4AI_NODE_MODULES).
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const nm = process.env.CAD4AI_NODE_MODULES || join(root, 'deps', 'node_modules');
const pick = (...files) => files.find(f => f && existsSync(f)) ?? null;
export const threeFile = pick(join(root, 'vendor', 'three@0.160.0', 'build', 'three.module.js'), nm && join(nm, 'three', 'build', 'three.module.js'));
export const bvhFile = pick(join(root, 'vendor', 'three-mesh-bvh@0.7.6', 'build', 'index.module.js'), nm && join(nm, 'three-mesh-bvh', 'build', 'index.module.js'));
export const have = !!(threeFile && bvhFile);
export function skipUnlessThree(name) {
  if (have) return;
  if (process.env.CI) throw new Error(`${name}: three.js / three-mesh-bvh not found (set CAD4AI_NODE_MODULES)`);
  console.log(`SKIP ${name}: three.js / three-mesh-bvh not available (viewer/vendor or CAD4AI_NODE_MODULES)`);
  process.exit(0);
}
