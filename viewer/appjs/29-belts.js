// A toothed belt runs with its wheels (motion.json "belts", from cadtools/belt.py): every point keeps its place across the belt and moves along the pitch
// line by what the first wheel turns. The belt looks the same after one tooth, so it never moves by more. Called by applyMotion (11-motion.js).
function beltPath(wheels) {   // [[x, y, r]] -> {segs, L}: belt.py path()
  const n = wheels.length, way = [], segs = [], mod = a => ((a % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
  for (let k = 0; k < n; k++) {
    const [x0, y0, r0] = wheels[k], [x1, y1, r1] = wheels[(k + 1) % n], D = Math.hypot(x1 - x0, y1 - y0);
    way.push([Math.atan2(y1 - y0, x1 - x0) + Math.asin((r0 - r1) / D), Math.sqrt(D * D - (r0 - r1) ** 2)]);
  }
  let s = 0;
  for (let k = 0; k < n; k++) {
    const [x, y, r] = wheels[k], a = way[(k + n - 1) % n][0], b = way[k][0];
    let turn = r > 0 ? mod(b - a) : -mod(a - b);
    if (Math.abs(turn) > 2 * Math.PI - 1e-9) turn = 0;
    segs.push({ arc: true, s, x, y, r, a, len: Math.abs(r * turn) });
    s += Math.abs(r * turn);
    segs.push({ s, x: x + r * Math.sin(b), y: y - r * Math.cos(b), a: b, len: way[k][1] });
    s += way[k][1];
  }
  return { segs, L: s };
}
function beltPoint(path, s, off) {
  s = ((s % path.L) + path.L) % path.L;
  let g = path.segs[0];
  for (const q of path.segs) if (q.s <= s + 1e-9) g = q;
  const a = g.arc ? g.a + (s - g.s) / g.r : g.a;
  const x = g.arc ? g.x + g.r * Math.sin(a) : g.x + (s - g.s) * Math.cos(a), y = g.arc ? g.y - g.r * Math.cos(a) : g.y + (s - g.s) * Math.sin(a);
  return [x + off * Math.sin(a), y - off * Math.cos(a)];
}
function beltPlace(path, x, y) {   // [along the pitch line, outwards from it] of a point of the belt: the nearest stretch it stands on
  let best = [0, 0], near = Infinity;
  for (const g of path.segs) {
    if (g.len < 1e-7) continue;
    let s, off;
    if (g.arc) {
      const d = Math.hypot(x - g.x, y - g.y), sg = Math.sign(g.r);
      let t = (Math.atan2((x - g.x) * sg, -(y - g.y) * sg) - g.a) * sg;      // the way's direction there, turned from the way in
      t = ((t % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
      if (t > Math.PI + g.len / Math.abs(g.r) / 2) t -= 2 * Math.PI;
      s = t * Math.abs(g.r); off = sg * (d - Math.abs(g.r));
    } else {
      const c = Math.cos(g.a), n = Math.sin(g.a), dx = x - g.x, dy = y - g.y;
      s = dx * c + dy * n; off = dx * n - dy * c;
    }
    const out = Math.max(0, -s, s - g.len) + Math.abs(off);
    if (out < near) { near = out; best = [g.s + Math.min(g.len, Math.max(0, s)), off]; }
  }
  return best;
}
function applyBelts(cache) {
  for (const b of motion.def?.belts ?? []) {
    const wheel = findPart(b.wheels[0]), rings = partsByName().get(b.part) ?? [];
    if (!wheel || !rings.length) continue;
    const j = motion.def.joints.find(q => (q.parts ?? []).some(r => findPart(r) === wheel));
    const base = j?.parent && motion.byName[j.parent] ? jointMatrix(motion.byName[j.parent], cache) : new THREE.Matrix4();
    const u = new THREE.Vector3(...b.u), n = new THREE.Vector3(...b.axis), v = n.clone().cross(u);
    let run = 0;
    if (b.p) {
      const t = u.clone().transformDirection(wheel.pose.matrix).transformDirection(base.clone().invert());
      run = Math.atan2(t.dot(v), t.dot(u)) * b.r[0] % b.p;
    }
    b._path ??= beltPath(b.c.map((c, k) => [...c, b.r[k]]));
    for (const p of rings) {
      if (b.p) beltRun(b, p, u, v, run);
      p.pose.matrix.copy(base);
    }
  }
}
function beltRun(b, part, u, v, run) {
  if (Math.abs((part._run?.now ?? 0) - run) < 1e-6) return;
  const o = new THREE.Vector3(...b.o), t = new THREE.Vector3(), geos = [part.geo, part.edgesObj?.geometry].filter(Boolean);
  part._run ??= { geos: geos.map(g => {
    const a = g.attributes.position.array, at = new Float32Array(a.length / 3 * 4);
    for (let i = 0; i < a.length / 3; i++) {
      t.set(a[3 * i], a[3 * i + 1], a[3 * i + 2]).sub(o);
      const x = t.dot(u), y = t.dot(v);
      at.set([x, y, ...beltPlace(b._path, x, y)], 4 * i);
    }
    return { home: a.slice(), at };
  }) };
  part._run.now = run;
  geos.forEach((g, k) => {
    const a = g.attributes.position.array, { home, at } = part._run.geos[k];
    for (let i = 0; i < a.length / 3; i++) {
      const q = beltPoint(b._path, at[4 * i + 2] + run, at[4 * i + 3]), dx = q[0] - at[4 * i], dy = q[1] - at[4 * i + 1];
      for (let c = 0; c < 3; c++) a[3 * i + c] = home[3 * i + c] + u.getComponent(c) * dx + v.getComponent(c) * dy;
    }
    g.attributes.position.needsUpdate = true;
  });
}
