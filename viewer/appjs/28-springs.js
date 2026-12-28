// Springs squeeze with the mechanism (motion.json "springs", from cadtools/spring.py): one end rides on one part, the other end on another.
// The wire keeps its thickness: every point moves with the middle of its own turn. Loaded after 11-motion.js, which calls applySprings.
const springSmooth = (u, a, h) => { const t = (u - a) / h; return t <= 0 ? 0 : t < 1 ? h * (t ** 3 - t ** 4 / 2) : h / 2 + (u - a - h); };
// height of the wire's middle after u turns at the length L: spring.py rise() and _path()
function springRise(s, u, L) {
  if (s.kind === 'extension') return s.hook + s.d / 2 + (L - 2 * s.hook - s.d) / s.nt * u;
  if (s.kind === 'torsion') return s.d / 2 + 1.01 * s.d * u;
  const z0 = s.ground ? 0 : s.d / 2, H = s.ground ? L : L - s.d, lay = Math.min(1.01 * s.d, H / s.nt);
  const W = x => springSmooth(x, 0.75, 0.5) - springSmooth(x, s.nt - 1.25, 0.5);
  return z0 + lay * u + (H - lay * s.nt) * W(u) / W(s.nt);
}
// the turn a point of the drawn spring belongs to: p in the spring's own frame, L the length it is drawn at
function springTurn(s, p, L) {
  const th = Math.atan2(p[1], p[0]) / (2 * Math.PI), far = Math.hypot(p[0], p[1]) > s.D / 2 + 0.8 * s.d;
  if (s.kind === 'torsion' && far) return p[2] < springRise(s, s.nt / 2, L) ? 0 : s.nt;       // a leg turns with its end
  if (s.kind === 'extension' && p[2] < s.hook) return 0;
  if (s.kind === 'extension' && p[2] > L - s.hook) return s.nt;
  let best = 0, off = Infinity;
  for (let k = -1; k <= s.nt + 1; k++) {
    const d = Math.abs(p[2] - springRise(s, k + th, L));
    if (d < off) { off = d; best = k + th; }
  }
  return Math.min(s.nt, Math.max(0, best));
}
function springFrame(s) {
  const o = new THREE.Vector3(...s.at), z = new THREE.Vector3(...s.to).sub(o), L = z.length(), x = new THREE.Vector3(...s.x);
  z.normalize();
  return { o, x, y: z.clone().cross(x), z, L };
}
function applySprings() {
  for (const s of motion.def?.springs ?? []) {
    const [pa, pb] = (s.ends ?? []).map(findPart), wires = partsByName().get(s.part) ?? [];
    if (!pa || !pb || !wires.length) continue;
    const f = s._f ??= springFrame(s), A = pa.pose.matrix, B = pb.pose.matrix, m = new THREE.Matrix4();
    let grow = 0, turn = 0;
    if (s.kind === 'torsion') {                                // what the far leg turns against the near one, about the axis
      const v = f.x.clone().transformDirection(B).transformDirection(A.clone().invert());
      turn = Math.atan2(v.dot(f.y), v.dot(f.x));
      const was = s._turn ?? 0;                                // past half a turn it goes on, it does not jump back
      turn += 2 * Math.PI * Math.round((was - turn) / (2 * Math.PI));
      s._turn = Math.abs(turn) < 1e-9 ? 0 : turn;
      m.copy(A);
    } else {
      const a = f.o.clone().applyMatrix4(A), way = new THREE.Vector3(...s.to).applyMatrix4(B).sub(a), len = way.length();
      if (len < 1e-6) continue;
      grow = Math.max(len, s.Lc ?? 0) - f.L;
      const q = new THREE.Quaternion().setFromUnitVectors(f.z, way.divideScalar(len));
      m.makeTranslation(a.x, a.y, a.z).multiply(new THREE.Matrix4().makeRotationFromQuaternion(q)).multiply(new THREE.Matrix4().makeTranslation(-f.o.x, -f.o.y, -f.o.z));
    }
    if (s.kind === 'gas') {                                    // tube and rod keep their shape: each stays with its own end, both on the line between them
      const e = new THREE.Vector3(...s.to), g = m.clone();
      const at = e.clone().applyMatrix4(B).sub(e.clone().applyMatrix4(m));
      g.premultiply(new THREE.Matrix4().makeTranslation(at.x, at.y, at.z));
      for (const p of partsByName().get(s.rod) ?? []) p.pose.matrix.copy(g);
    }
    for (const p of wires) {
      if (s.kind !== 'gas') springBend(s, f, p, grow, turn);
      p.pose.matrix.copy(m);
    }
  }
}
function springBend(s, f, part, grow, turn) {
  const now = `${grow.toFixed(5)}|${turn.toFixed(6)}`;
  if ((part._coil?.now ?? '0.00000|0.000000') === now) return;
  const geos = [part.geo, part.edgesObj?.geometry].filter(Boolean), t = new THREE.Vector3();
  if (!part._coil) part._coil = { geos: geos.map(g => {
    const a = g.attributes.position.array, u = new Float32Array(a.length / 3);
    for (let i = 0; i < u.length; i++) {
      t.set(a[3 * i], a[3 * i + 1], a[3 * i + 2]).sub(f.o);
      u[i] = springTurn(s, [t.dot(f.x), t.dot(f.y), t.dot(f.z)], f.L);
    }
    return { home: a.slice(), u };
  }) };
  part._coil.now = now;
  geos.forEach((g, k) => {
    const a = g.attributes.position.array, { home, u } = part._coil.geos[k];
    for (let i = 0; i < u.length; i++) {
      t.set(home[3 * i], home[3 * i + 1], home[3 * i + 2]);
      if (grow) t.addScaledVector(f.z, springRise(s, u[i], f.L + grow) - springRise(s, u[i], f.L));
      if (turn) t.sub(f.o).applyAxisAngle(f.z, turn * u[i] / s.nt).add(f.o);
      a[3 * i] = t.x; a[3 * i + 1] = t.y; a[3 * i + 2] = t.z;
    }
    g.attributes.position.needsUpdate = true;
    g.computeBoundingSphere();
    g.computeBoundingBox?.();
  });
}
