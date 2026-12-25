// From the start of the script to the picture, by sections, over several runs (README.md; the time line is viewer/cadtools/timeline.py).
//   node measure.mjs CASE [runs] [--hidden] [--checks] [--off]     CASE: cube | window | wall | cold | small
// cube: one part that nothing depends on; window: a wider window; wall: a partition moved (many parts); cold: cube, the warm process
// gone before each run; small: a model of a few parts. --hidden: the page is in a hidden tab. --checks: the hook runs after every
// export, so the checks of the one before still compute. --off: without the time line's cost in the page and script (wall clock only).
// --busy: do not wait for a quiet PC (something runs that will not end): good for a ratio of two versions measured in turn, not for a time.
// Everything happens in %TEMP%/cad4ai-speed: a home of its own (caches, warm processes, tools copied from THIS repository) and a copy of
// the house. The caches are built first: node measure.mjs cube --prepare (minutes, once), then a case takes about a minute. Nothing of the person's is read or written but the original of the model.
import { spawn, execFileSync, spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { cpus, tmpdir } from 'node:os'; import { join, dirname } from 'node:path'; import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, '..', '..'), viewer = join(repo, 'viewer');
// --against NAME=VALUE: every second run with this set (CAD4AI_LATER=0): before and after under the same conditions, two tables.
// Each run waits until the PC is quiet (another session's work tripled the numbers of 2026-12-25); the load it started under is printed.
const args = process.argv.slice(2), flag = f => args.includes(f), AGAINST = flag('--against') ? args.splice(args.indexOf('--against'), 2)[1] : '', [CASE = 'cube', RUNS = '5'] = args.filter(a => !a.startsWith('--'));
const base = join(tmpdir(), 'cad4ai-speed'), home = join(base, '.CAD4Ai'), house = join(base, 'dum'), small = join(base, 'small');
const env = { ...process.env, USERPROFILE: base, HOME: base, CAD4AI_HOME: home, CAD4AI_WARM: '1', CAD4AI_SC_SERVE: '0', CAD4AI_SC_SYNC: '0', DUM_VARIANTA: '1',
  PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1', ...(flag('--off') ? { CAD4AI_TIMELINE: '0' } : {}) };
const py = (code, ...a) => { const r = spawnSync('python', ['-B', '-c', code, ...a], { cwd: viewer, env, encoding: 'utf8' }); if (r.status) throw Error(r.stderr); return r.stdout; };
const wait = ms => new Promise(r => setTimeout(r, ms));
const load = async () => { const f = () => cpus().reduce((a, c) => { for (const k in c.times) a[k === 'idle' ? 0 : 1] += c.times[k]; return a; }, [0, 0]); const a = f(); await wait(700); const b = f(); return 100 * (b[1] - a[1]) / (b[0] + b[1] - a[0] - a[1]); };
let waited = 0;
const quiet = async () => { for (;;) { const l = await load(); if (l < 15 || waited > 240 || flag('--busy')) return l; waited += 0.7; } };

mkdirSync(home, { recursive: true });
py('from cadtools import install; install.sync()');
if (!existsSync(house)) {
  mkdirSync(house);
  const from = join(repo, 'benchmark', 'models', 'dum');
  for (const f of readdirSync(from)) if (/^(dum|lib_).*\.(py|json)$/.test(f) || f === 'dum@V1-vnejsi.cad4ai') cpSync(join(from, f), join(house, f), { recursive: true });
}
if (!existsSync(small)) {
  mkdirSync(small);
  writeFileSync(join(small, 'small.py'), `import os, sys
sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools
import cadquery as cq
LENGTH = 80  # length [mm] 40..160
a = cq.Assembly(name="small")
a.add(cq.Workplane("XY").box(LENGTH, 50, 8).edges("|Z").fillet(5).faces(">Z").workplane().rarray(30, 30, 2, 1).hole(6.6), name="PLATE")
a.add(cq.Workplane("XY").box(20, 30, 40).translate((0, 0, 24)).edges("|Y").chamfer(2), name="BLOCK")
for i, x in enumerate((-15, 15)):
    a.add(cq.Workplane("XY").circle(3).extrude(20).translate((x, 0, -30)), name=f"PIN_{i + 1}")
a.export(os.path.join(os.path.dirname(os.path.abspath(__file__)), "small.cad4ai"))
`);
}
const any = (a, b) => (a + Math.random() * (b - a)).toFixed(2);   // a value not used before: a used one is remembered geometry (whole numbers ran out: 180 widths)
const cases = {
  cube: [house, 'dum.py', 'dum@V1-vnejsi.cad4ai', 'dum.py', /(\nKRYCHLE_A = )[\d.]+/, () => any(100, 1200)],
  window: [house, 'dum.py', 'dum@V1-vnejsi.cad4ai', 'lib_layout.py', /("OKNO_POKOJ_B_JIH", "S", 1400, )[\d.]+/, () => any(2420, 2600)],   // (2684 fails in the script of the house itself: a console 0 mm long)
  wall: [house, 'dum.py', 'dum@V1-vnejsi.cad4ai', 'dum.py', /(\nX_LIVING = )[\d.]+/, () => any(8200, 8500)],
  small: [small, 'small.py', 'small.cad4ai', 'small.py', /(\nLENGTH = )[\d.]+/, () => any(70, 160)],
};
cases.cold = cases.cube;
const [dir, script, modelName, file, regex, value] = cases[CASE], model = join(dir, modelName);
const build = other => new Promise(r => {
  const t = Date.now(), p = spawn('python', [join(dir, script)], { cwd: dir, env: other ? { ...env, ...Object.fromEntries([AGAINST.split('=')]) } : env }); let out = '';
  p.stdout.on('data', d => out += d); p.stderr.on('data', d => out += d);
  p.on('exit', code => r({ code, out, t, end: Date.now() }));
});
const daemonFile = join(home, 'cache', 'buildd.json');
const daemon = () => { try { return JSON.parse(readFileSync(daemonFile, 'utf8')); } catch { return null; } };
const ready = async () => { for (let i = 0; i < 300 && !daemon(); i++) await wait(100); await wait(500); };

// builds before the measurement: the first may fill the caches and start the warm process, the second fills its memory
const fresh = () => { try { return daemon() && Date.now() - statSync(join(model, 'manifest.json')).mtimeMs < 600000; } catch { return false; } };
for (let i = flag('--prepare') ? 0 : fresh() ? 2 : daemon() ? 1 : 0; i < 2; i++) { const b = await build(); if (b.code) throw Error(b.out.slice(-1500)); console.log('prepare', ((b.end - b.t) / 1000).toFixed(1), 's'); await ready(); }
if (flag('--prepare')) process.exit(0);

const port = 9400 + Math.floor(Math.random() * 300), dbg = port + 400;
const srv = spawn('python', ['-B', join(here, 'serve.py'), model, port], { env, stdio: ['ignore', 'pipe', 'pipe'] });
let err = ''; srv.stderr.on('data', d => err += d);
const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--use-angle=d3d11', '--window-size=1600,1000', '--remote-debugging-port=' + dbg,
  '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'cb-')), '--no-first-run', '--user-agent=Mozilla/5.0 Chrome/140', 'about:blank'], { stdio: 'ignore' });
const checker = join(home, 'cache', 'checkd.json');
const quit = c => {
  srv.kill(); chrome.kill();
  try { spawnSync('taskkill', ['/F', '/T', '/PID', String(JSON.parse(readFileSync(checker, 'utf8')).pid)]); } catch { /* no checks were started */ }   // this home's own
  process.exit(c);
};
setTimeout(() => { console.log('TIMEOUT', err.slice(-800)); quit(1); }, 540000);
try {
  await new Promise((r, j) => { srv.stdout.on('data', r); srv.on('exit', () => j(Error('server ' + err.slice(-800)))); });
  let page; for (let i = 0; i < 60 && !page; i++) { try { page = (await (await fetch(`http://127.0.0.1:${dbg}/json`)).json()).find(t => t.type === 'page'); } catch { await wait(200); } }
  const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  let id = 0; const wq = new Map();
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) wq.get(d.id)?.(d); };
  const send = (method, params = {}) => new Promise(r => { wq.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
  const ev = async expression => { const r = (await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })).result; if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  await send('Runtime.enable'); await send('Page.enable');
  await send('Page.navigate', { url: `http://127.0.0.1:${port}/` });
  while (!(await ev('typeof model!=="undefined" && model.parts.length>0 && !!model.info').catch(() => false))) await wait(100);
  await wait(1500);
  if (flag('--hidden')) await ev('Object.defineProperty(document, "hidden", { configurable: true, get: () => true }); 1');
  const wall = [], loads = [], sets = AGAINST ? [0, 1] : [0], N = RUNS * sets.length;
  for (let i = 0; i < N; i++) {
    if (CASE === 'cold') { for (let k = 0; k < 150 && !daemon()?.pid; k++) await wait(100); /* the one the run before started may still be on its way */ const d = daemon(); if (d) { try { process.kill(d.pid); } catch { /* gone */ } writeFileSync(daemonFile, '{}'); await wait(1000); } }
    const v = value(), text = readFileSync(join(dir, file), 'utf8');
    writeFileSync(join(dir, file), text.replace(regex, (_, a) => a + v));
    loads.push(await quiet());
    const before = await ev('model.info.mtimeMs'), running = build(AGAINST && i % 2);
    let done = null; running.then(b => done = b);
    while (!(await ev(`model.info.mtimeMs !== ${before} && !model.info.live`))) { if (done?.code) throw Error(done.out.slice(-1500)); await wait(15); }
    await ev('new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))');
    const shown = Date.now(), b = await running;
    wall.push([(shown - b.t) / 1000, (b.end - b.t) / 1000]);
    if (flag('--checks')) {   // the job the hook starts (called directly: the hook itself passes over variants, name@label)
      py('import sys, cc_hook; cc_hook._start_job(sys.argv[1], sys.argv[2])', dir, model);
      await wait(3000);
    } else await wait(800);
  }
  const med = a => { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; }, f = x => x.toFixed(2).padStart(7);
  const line = (name, a) => console.log(name.padEnd(34), f(med(a)), '  ', f(Math.min(...a)), '..', f(Math.max(...a)));
  console.log('load of the PC before each run [%]:', loads.map(l => l.toFixed(0)).join(' '), waited > 240 ? '- NOT QUIET, do not use' : '');
  const allRows = flag('--off') ? [] : JSON.parse(py('import json,sys; from cadtools import timeline; print(json.dumps(timeline.read(sys.argv[1], int(sys.argv[2]))))', model, N));
  for (const set of sets) {
  const rows = allRows.filter((_, i) => i % sets.length === set), walls = wall.filter((_, i) => i % sets.length === set);
  if (set) console.log('\n=== with ' + AGAINST);
  console.log(`\n${CASE}${flag('--hidden') ? ', hidden page' : ''}${flag('--checks') ? ', checks running' : ''}, ${RUNS} runs [s]`.padEnd(35), ' median      min ..   max');
  if (!flag('--off')) {
    const way = [['Python starts, hands over', 'go'], ['script builds', 'built'], ['parts listed', 'leaves'], ['shapes compared, written', 'shapes'], ['new shapes meshed', 'meshes'],
      ['manifest written', 'saved'], ['page is told', 'page.told'], ['page fetches', 'page.fetched'], ['page makes parts', 'page.staged'], ['page places them', 'page.placed'], ['first frame', flag('--hidden') ? 'page.hidden' : 'page.frame']];
    let prev = null;
    for (const [name, to] of way) { const p = prev; line('  ' + name, rows.map(r => (r.ev[to] ?? NaN) - (p ? r.ev[p] : 0))); prev = to; }
    line('START TO PICTURE', rows.map(r => r.ev[prev]));
    line('  after the save: export ends', rows.map(r => r.ev.exported - r.ev.saved)); line('  after the save: script ends', rows.map(r => r.ev.end - r.ev.saved));
    const files = {}; for (const r of rows) for (const [k, v] of Object.entries(r.files)) (files[k] ??= []).push(v);
    console.log('  builds, by file: ' + Object.entries(files).map(([k, v]) => [k, med(v)]).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${v.toFixed(2)}`).join(', '));
    if (rows.some(r => !r.warm)) console.log('  in its own process:', rows.filter(r => !r.warm).length, 'of', rows.length);
  }
  line('wall clock: to the picture', walls.map(w => w[0])); line('wall clock: command ends', walls.map(w => w[1]));
  }
  quit(0);
} catch (e) { console.log('FAIL', e.message, err.slice(-800)); quit(1); }
