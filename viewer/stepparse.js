// What the viewer takes from occt-import-js's ReadStepFile result: one entry per mesh with its name, assembly path,
// typed arrays and per-face ranges. Shared by the page (fallback) and stepworker.js (normal case), so both give the
// same parts. Colours stay plain [r, g, b] arrays (linear, as the reader gives them).
// eslint-disable-next-line no-unused-vars
function cad4aiParseStep(res) {
  if (!res || !res.success || !res.meshes.length) throw new Error('Could not load the STEP file');
  // names and the assembly chain above every mesh (["testasm", "podsestava_vika"] for the lid in a sub-assembly)
  const names = new Map(), chains = new Map();
  (function walk(node, prefix, chain) {
    const nm = node.name || prefix;
    const here = node.name ? [...chain, node.name] : chain;
    for (const mi of node.meshes || []) { names.set(mi, nm); chains.set(mi, here); }
    for (const ch of node.children || []) walk(ch, ch.name || nm, here);
  })(res.root, '', []);
  const partName = (m, i) => m.name || names.get(i) || `Part ${i + 1}`;
  const paths = res.meshes.map((m, i) => {
    const c = [...(chains.get(i) || [])];
    if (c[c.length - 1] === partName(m, i)) c.pop();   // the part's own node is not a group
    return c;
  });
  // the top assembly every part sits in is no group either: drop the prefix all parts share
  while (paths.length > 1 && paths.every(p => p.length && p[0] === paths[0][0])) paths.forEach(p => p.shift());
  if (paths.length === 1) paths[0] = [];
  const rgb = c => (c ? [c[0], c[1], c[2]] : null);
  return res.meshes.map((m, i) => ({
    name: partName(m, i), path: paths[i],
    positions: Float32Array.from(m.attributes.position.array),
    normals: m.attributes.normal ? Float32Array.from(m.attributes.normal.array) : null,
    index: Uint32Array.from(m.index.array),
    // per-face STEP colours (SolidWorks and others often colour faces, not bodies)
    faceRanges: m.brep_faces.map(f => ({ first: f.first, last: f.last, color: rgb(f.color) })),
    color: rgb(m.color),
  }));
}
// the reader settings the viewer uses (part of the mesh cache key on the server: change both together)
const CAD4AI_STEP_PARAMS = { linearUnit: 'millimeter', linearDeflectionType: 'bounding_box_ratio', linearDeflection: 0.0015, angularDeflection: 0.3 };
self.cad4aiParseStep = cad4aiParseStep;
self.CAD4AI_STEP_PARAMS = CAD4AI_STEP_PARAMS;
