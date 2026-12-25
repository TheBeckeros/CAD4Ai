// The viewer in a headless Chrome on the real graphics card (a server and a home of its own; see README.md).
//   node page.mjs MODEL section.js [shot]                       runs the measurements of the file in the page, saves shot.png
//   node page.mjs MODEL --change SCRIPT FILE REGEX VALUE ...    writes each VALUE where REGEX's group ends, runs SCRIPT, times save and picture
import { spawn } from 'node:child_process'; import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'; import { tmpdir } from 'node:os'; import { join, dirname } from 'node:path'; import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url)), port = 9400 + Math.floor(Math.random() * 300), dbg = port + 400;
const srv = spawn('python', ['-B', join(here, 'serve.py'), process.argv[2], port], { stdio: ['ignore', 'pipe', 'pipe'] });
let err = ''; srv.stderr.on('data', d => err += d);
const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--use-angle=d3d11', '--window-size=1600,1000', '--remote-debugging-port=' + dbg, '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'cb-')), '--no-first-run', '--user-agent=Mozilla/5.0 Chrome/140',   // the page polls slowly for a browser that says Headless
    'about:blank'], { stdio: 'ignore' });
const wait = ms => new Promise(r => setTimeout(r, ms));
const kill = c => { srv.kill(); chrome.kill(); process.exit(c); };
setTimeout(() => { console.log('TIMEOUT', err.slice(-800)); kill(1); }, 100000);
try {
  await new Promise((r, j) => { srv.stdout.on('data', r); srv.on('exit', () => j(Error('server ' + err.slice(-800)))); });
  let page; for (let i = 0; i < 60 && !page; i++) { try { page = (await (await fetch(`http://127.0.0.1:${dbg}/json`)).json()).find(t => t.type === 'page'); } catch { await wait(200); } }
  const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  let id = 0; const wq = new Map(), logs = [];
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) wq.get(d.id)?.(d); else if (d.method === 'Runtime.exceptionThrown') logs.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text); };
  const send = (method, params = {}) => new Promise(r => { wq.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
  const ev = async expression => { const r = (await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })).result; if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  await send('Runtime.enable'); await send('Page.enable');
  await send('Page.navigate', { url: `http://127.0.0.1:${port}/` });
  const t0 = Date.now(); while (!(await ev('typeof model!=="undefined" && model.parts.length>0 && !!model.info').catch(() => false))) await wait(150);
  console.log('load', Date.now() - t0, 'ms', await ev('model.parts.length'), 'parts');
  if (process.argv[3] === '--change') {
    const [script, file, regex, ...values] = process.argv.slice(4);
    await wait(3000);
    for (const v of values) {
      writeFileSync(file, readFileSync(file, 'utf8').replace(new RegExp(regex), (_, a) => a + v));
      const m0 = await ev('model.info.mtimeMs'), t = Date.now(); let saved = 0, end = 0;
      const p = spawn('python', [script], { cwd: dirname(script) });
      p.stdout.on('data', d => { if (!saved && String(d).includes('] saved ')) saved = Date.now() - t; }); p.on('exit', () => end = Date.now() - t);
      while (!(await ev(`model.info.mtimeMs !== ${m0} && !model.info.live`))) await wait(15);
      await ev('new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))');
      const shown = Date.now() - t; while (!end) await wait(20);
      console.log(v, 'saved', saved, 'ms, on the screen', shown, 'ms, script', end, 'ms, parts taken over', await ev('model.reused'), 'of', await ev('model.parts.length'));
      await wait(1500);
    }
    kill(0);
  }
  const code = readFileSync(process.argv[3], 'utf8');
  console.log(JSON.stringify(await ev(`(async()=>{${code}})()`), null, 1));
  const shot = async n => writeFileSync(join(here, n), Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).result.data, 'base64'));
  await wait(300); await shot((process.argv[4] || 'shot') + '.png');
  if (logs.length) console.log('ERRORS', logs.slice(0, 5));
  kill(0);
} catch (e) { console.log('FAIL', e.message, err.slice(-800)); kill(1); }
