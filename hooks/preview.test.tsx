import { expect, mock, test } from 'claude-code/testing'

const CUBE = 'U1RMIEV4cG9ydGVkIGJ5IE9wZW4gQ0FTQ0FERSBUZWNobm9sb2d5IFtkZXYub3BlbmNhc2NhZGUub3JnXQAAAAAAAAAAAAAAAAAAAAAAAAAsAAAAAACAvwAAAAAAAAAAAAAgwQAAEMEAAJhBAAAgwQAAEEEAAIA/AAAgwQAAEMEAAIA/AAAAAIC/AAAAAAAAAAAAACDBAAAQwQAAmEEAACDBAAAQQQAAmEEAACDBAAAQQQAAgD8AAPMENb/zBDW/AAAAAAAAEMEAACDBAACYQQAAIMEAABDBAACYQQAAIMEAABDBAACAPwAA8wQ1v/MENb8AAACAAAAQwQAAIMEAAJhBAAAgwQAAEMEAAIA/AAAQwQAAIMEAAIA/AADzBDW/AAAAgPMENb8AABDBAAAQQQAAwCUAABDBAAAQwQAAwCUAACDBAAAQwQAAgD8AAPMENb8AAAAA8wQ1vwAAEMEAABBBAADAJQAAIMEAABDBAACAPwAAIMEAABBBAACAPwAA8wQ1vwAAAADzBDU/AAAgwQAAEEEAAJhBAAAgwQAAEMEAAJhBAAAQwQAAEMEAAKBBAADzBDW/AAAAAPMENT8AABDBAAAQQQAAoEEAACDBAAAQQQAAmEEAABDBAAAQwQAAoEEAAPMENb/zBDU/AAAAAAAAIMEAABBBAACYQQAAEMEAACBBAACAPwAAIMEAABBBAACAPwAA8wQ1v/MENT8AAAAAAAAQwQAAIEEAAJhBAAAQwQAAIEEAAIA/AAAgwQAAEEEAAJhBAAA6zRO/Os0TvzrNE78AABDBAAAgwQAAgD8AACDBAAAQwQAAgD8AABDBAAAQwQAAwCUAADrNE786zRO/Os0TPwAAEMEAACDBAACYQQAAEMEAABDBAACgQQAAIMEAABDBAACYQQAAAAAAgAAAgL8AAAAAAAAQQQAAIMEAAJhBAAAQwQAAIMEAAJhBAAAQwQAAIMEAAIA/AAAAAAAAAACAvwAAAIAAABBBAAAgwQAAmEEAABDBAAAgwQAAgD8AABBBAAAgwQAAgD8AAAAAAIAAAAAAAACAvwAAEEEAABBBAADAJQAAEMEAABDBAADAJQAAEMEAABBBAADAJQAAAAAAAAAAAIAAAIC/AAAQQQAAEEEAAMAlAAAQQQAAEMEAAMAlAAAQwQAAEMEAAMAlAAA6zRO/Os0TPzrNE78AABDBAAAgQQAAgD8AABDBAAAQQQAAwCUAACDBAAAQQQAAgD8AAAAAAAAAAAAAAACAPwAAEEEAABBBAACgQQAAEMEAABBBAACgQQAAEMEAABDBAACgQQAAAAAAAAAAAAAAAIA/AAAQQQAAEEEAAKBBAAAQwQAAEMEAAKBBAAAQQQAAEMEAAKBBAAA6zRO/Os0TPzrNEz8AABDBAAAQQQAAoEEAABDBAAAgQQAAmEEAACDBAAAQQQAAmEEAAAAAAAAAAIA/AAAAAAAAEEEAACBBAACYQQAAEMEAACBBAACAPwAAEMEAACBBAACYQQAAAAAAAAAAgD8AAAAAAAAQQQAAIEEAAJhBAAAQQQAAIEEAAIA/AAAQwQAAIEEAAIA/AAAAAACA8wQ1v/MENb8AABBBAAAQwQAAwCUAABDBAAAgwQAAgD8AABDBAAAQwQAAwCUAAAAAAADzBDW/8wQ1vwAAEEEAABDBAADAJQAAEEEAACDBAACAPwAAEMEAACDBAACAPwAAAAAAAPMENb/zBDU/AAAQQQAAIMEAAJhBAAAQwQAAEMEAAKBBAAAQwQAAIMEAAJhBAAAAAAAA8wQ1v/MENT8AABBBAAAQwQAAoEEAABDBAAAQwQAAoEEAABBBAAAgwQAAmEEAAPMENT/zBDW/AAAAAAAAIEEAABDBAACYQQAAEEEAACDBAACAPwAAIEEAABDBAACAPwAA8wQ1P/MENb8AAAAAAAAQQQAAIMEAAJhBAAAQQQAAIMEAAIA/AAAgQQAAEMEAAJhBAAAAAAAA8wQ1P/MENb8AABBBAAAQQQAAwCUAABDBAAAQQQAAwCUAABDBAAAgQQAAgD8AAAAAAADzBDU/8wQ1vwAAEEEAABBBAADAJQAAEMEAACBBAACAPwAAEEEAACBBAACAPwAA8wQ1PwAAAADzBDW/AAAQQQAAEEEAAMAlAAAgQQAAEMEAAIA/AAAQQQAAEMEAAMAlAADzBDU/AAAAAPMENb8AABBBAAAQQQAAwCUAACBBAAAQQQAAgD8AACBBAAAQwQAAgD8AAAAAAADzBDU/8wQ1PwAAEEEAABBBAACgQQAAEMEAACBBAACYQQAAEMEAABBBAACgQQAAAAAAAPMENT/zBDU/AAAQQQAAEEEAAKBBAAAQQQAAIEEAAJhBAAAQwQAAIEEAAJhBAADzBDU/AAAAAPMENT8AABBBAAAQQQAAoEEAABBBAAAQwQAAoEEAACBBAAAQwQAAmEEAAPMENT8AAAAA8wQ1PwAAEEEAABBBAACgQQAAIEEAABDBAACYQQAAIEEAABBBAACYQQAA8wQ1P/MENT8AAAAAAAAQQQAAIEEAAJhBAAAgQQAAEEEAAJhBAAAgQQAAEEEAAIA/AADzBDU/8wQ1PwAAAAAAABBBAAAgQQAAmEEAACBBAAAQQQAAgD8AABBBAAAgQQAAgD8AADrNEz86zRO/Os0TvwAAEEEAACDBAACAPwAAEEEAABDBAADAJQAAIEEAABDBAACAPwAAOs0TPzrNE786zRM/AAAQQQAAIMEAAJhBAAAgQQAAEMEAAJhBAAAQQQAAEMEAAKBBAAAAAIA/AAAAAAAAAAAAACBBAAAQwQAAmEEAACBBAAAQwQAAgD8AACBBAAAQQQAAgD8AAAAAgD8AAACAAAAAAAAAIEEAABDBAACYQQAAIEEAABBBAACAPwAAIEEAABBBAACYQQAAOs0TPzrNEz86zRO/AAAQQQAAIEEAAIA/AAAgQQAAEEEAAIA/AAAQQQAAEEEAAMAlAAA6zRM/Os0TPzrNEz8AABBBAAAQQQAAoEEAACBBAAAQQQAAmEEAABBBAAAgQQAAmEEAAA=='
const SIZE = 2284

const PANE = {
  plugin: 'CAD4Ai',
  component: 'Pane',
  requestId: 'CAD4Ai',
  props: {
    title: '3D',
    isFocused: false,
    bodyColumns: 60,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 40 },
    view: {},
  },
} as const

test('a new STL updates the viewer model and never opens the old pane', async ($, on) => {
  let written = false
  let opened = 0
  const writes: { path: string; text: string }[] = []
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('ui.open', () => {
    opened += 1
    return { value: { isPlaced: true } }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('store.get', () => ({ value: undefined }))
  on('store.set', () => ({ value: undefined }))
  on('fs.list', (_, e) => ({
    value:
      written && /w$/.test((e as { path: string }).path)
        ? [{ name: 'cube.stl', kind: 'file', size: SIZE, mtimeMs: 2000, isLink: false }]
        : [],
  }))
  on('fs.stat', () => ({ value: { kind: 'file', size: SIZE, mtimeMs: 2000, isLink: false } }))
  on('fs.write', (_, e) => {
    writes.push(e as { path: string; text: string })
    return { value: undefined }
  })
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'x', scope: 'shared' }] }))
  on('tool.call', () => {
    written = true
    return { result: {} }
  })

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  await $.tool.call({ tool: 'Bash', command: 'python cube.py' })
  expect(opened).toBe(0)
  const latest = writes.find(w => /latest\.json$/.test(w.path))
  expect(latest).toBeDefined()
  expect(JSON.parse(latest!.text).name).toBe('cube.stl')

  const composed = await $.prompt.compose({ model: 'claude-opus-5-5', promptModel: 'claude-opus-5-5', surfaces: ['desktop'], tools: [], outputStyle: null, traits: [] })
  expect(composed.sections.some(sec => sec.id === 'CAD4Ai:viewer' && sec.text.includes('/CAD4Ai'))).toBe(true)
})

test('a request from a viewer button is appended to the draft, never sent', async ($, on) => {
  const clock = mock.clock(on)
  const fills: { text: string; mode?: string }[] = []
  let submits = 0
  let draft = 'my text'
  const store = new Map<string, unknown>()
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('store.get', (_, e) => ({ value: store.get((e as { key: string }).key) }))
  on('store.set', (_, e) => {
    store.set((e as { key: string }).key, (e as { value: unknown }).value)
    return { value: undefined }
  })
  on('fs.list', (_, e) =>
    ({
      value: /inbox$/.test((e as { path: string }).path)
        ? [
            { name: 'a.json', kind: 'file', size: 10, mtimeMs: 1, isLink: false },
            { name: 'b.json', kind: 'file', size: 10, mtimeMs: 2, isLink: false },
          ]
        : [],
    }),
  )
  on('fs.read', (_, e) => ({
    value: JSON.stringify({
      kind: 'ask',
      model: '/w/cube.stl',
      name: 'cube.stl',
      comment: /a\.json$/.test((e as { path: string }).path) ? 'remove the chamfer' : 'M5 hole',
      strokes: [],
      id: 'a1',
      features: [{ index: 1, type: 'face', part: 'plate', title: 'plate: Face #9', description: 'cylindrical face (hole) Ø6.40 mm', point: [-22, 0, 4] }],
      measurements: [{ index: 1, text: 'centers 44.00 mm', refs: ['A', 'B'], from: [-22, 0, 4], to: [22, 0, 4] }],
    }),
  }))
  on('prompt.read', () => ({ value: { text: draft, cursor: draft.length } }))
  on('prompt.fill', (_, e) => {
    const a = e as { text: string; mode?: string }
    fills.push(a)
    draft += a.text
    return { isFilled: true, text: draft, cursor: draft.length }
  })
  on('ui.status', () => ({ value: undefined }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', () => {
    submits += 1
    return {}
  })

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  await clock.advance(1600)
  await clock.advance(1600)

  expect(submits).toBe(0)
  expect(fills.length).toBe(2)
  expect(fills[0]?.mode).toBe('append')
  expect(draft).toContain('Note 1: remove the chamfer')
  expect(draft).toContain('Note 2: M5 hole')
  expect(draft.startsWith('my text\n\nNote 1')).toBe(true)
})

// 2026-12-30: the timer that puts notes into the message box did not run in the desktop app; the viewer said "sent" and
// the note never came
test('a comment reaches Claude with the next message although the timer never ran, once, and leaves a receipt', async ($, on) => {
  mock.clock(on) // never advanced: the timer is dead
  const seen: string[][] = []
  const receipts: string[] = []
  const store = new Map<string, unknown>()
  let files = ['20261230-215843-329.json']
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('http.fetch', () => ({ value: { status: 200, ok: true, headers: {}, text: '{"ok": true}' } }))
  on('store.get', (_, e) => ({ value: store.get((e as { key: string }).key) }))
  on('store.set', (_, e) => {
    store.set((e as { key: string }).key, (e as { value: unknown }).value)
    return { value: undefined }
  })
  on('fs.list', (_, e) => ({
    value: /inbox$/.test((e as { path: string }).path) ? files.map(name => ({ name, kind: 'file' as const, size: 10, mtimeMs: 1, isLink: false })) : [],
  }))
  on('fs.read', (_, e) => ({
    value: /inbox/.test((e as { path: string }).path)
      ? JSON.stringify({
          id: '20261230-215843-329', pin: 1, model: '/w/m.cad4ai', name: 'm.cad4ai', comment: 'make it from sheet',
          strokes: [{ index: 1, color: '#ff7a45', closed: true, part: 'BRACKET', pointCount: 2, center: [1, 2, 3], bboxMin: [0, 0, 0], bboxMax: [1, 1, 1], avgNormal: [0, 0, 1],
            points: [[0, 0, 0], [1, 1, 1]], inside: [{ part: 'BRACKET', share: 70, point: [1, 2, 3] }, { part: 'PLATE', share: 30, point: [4, 5, 6] }] }],
        })
      : '{}',
  }))
  on('fs.write', (_, e) => {
    const w = e as { path: string; text: string }
    if (/delivered\.json$/.test(w.path)) receipts.push(w.text)
    return { value: undefined }
  })
  on('prompt.submit', (_, e) => {
    seen.push([...((e as { context?: string[] }).context ?? [])])
    return e
  })

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  await $.prompt.submit({ text: 'udělej to', wait: false })
  expect(seen[0]!.join()).toContain('make it from sheet')
  expect(seen[0]!.join()).toContain('circled; the parts seen in the loop: BRACKET 70 % at [1, 2, 3], PLATE 30 %')
  expect(JSON.parse(receipts.at(-1)!)).toEqual({ '20261230-215843-329': 'claude' })
  await $.prompt.submit({ text: 'díky', wait: false })
  expect(seen[1]!.join()).not.toContain('make it from sheet')
  // one the message box did take: the message itself has it, so it is not added again
  files = ['20261230-220000-001.json']
  await $.prompt.submit({ text: 'Note 1: x\nNote ID: 20261230-220000-001', wait: false })
  expect(seen[2]!.length).toBe(0)
  expect(JSON.parse(receipts.at(-1)!)['20261230-220000-001']).toBe('claude')
})

test('"Send to Claude now" sends the waiting comments once; an old press sends nothing; without it they wait', async ($, on) => {
  const clock = mock.clock(on)
  const sent: string[] = []
  let press: { id: string; time: number } | undefined
  let fills = 0
  let receipt = ''
  const store = new Map<string, unknown>()
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('store.get', (_, e) => ({ value: store.get((e as { key: string }).key) }))
  on('store.set', (_, e) => {
    store.set((e as { key: string }).key, (e as { value: unknown }).value)
    return { value: undefined }
  })
  on('fs.list', (_, e) => ({
    value: /inbox$/.test((e as { path: string }).path) ? [{ name: 'n1.json', kind: 'file' as const, size: 10, mtimeMs: 1, isLink: false }] : [],
  }))
  on('fs.read', (_, e) => {
    const p = (e as { path: string }).path
    return { value: /send\.json$/.test(p) ? (press ? JSON.stringify(press) : '') : /inbox/.test(p) ? JSON.stringify({ id: 'n1', model: '/w/m.cad4ai', name: 'm.cad4ai', comment: 'fold it' }) : '{}' }
  })
  on('fs.write', (_, e) => {
    const w = e as { path: string; text: string }
    if (/delivered\.json$/.test(w.path)) receipt = w.text
    return { value: undefined }
  })
  on('prompt.read', () => ({ value: { text: '', cursor: 0 } }))
  on('prompt.fill', () => {
    fills += 1
    return { isFilled: true, text: '', cursor: 0 }
  })
  on('ui.status', () => ({ value: undefined }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_, e) => {
    sent.push((e as { text: string }).text)
    return e
  })

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  await clock.advance(3200)
  expect(sent.length + fills).toBe(0)
  press = { id: 'old', time: Date.now() / 1000 - 60 }
  await clock.advance(3200)
  expect(sent.length).toBe(0)
  press = { id: 'new', time: Date.now() / 1000 }
  await clock.advance(3200)
  expect(sent.length).toBe(1)
  expect(sent[0]).toContain('fold it')
  expect(JSON.parse(receipt)).toEqual({ n1: 'claude' })
  press = { id: 'again', time: Date.now() / 1000 }
  await clock.advance(3200)
  expect(sent.length).toBe(1)
})

test('a broken inbox file is skipped, the note after it is appended exactly once', async ($, on) => {
  const clock = mock.clock(on)
  let draft = ''
  let fills = 0
  const store = new Map<string, unknown>()
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('store.get', (_, e) => ({ value: store.get((e as { key: string }).key) }))
  on('store.set', (_, e) => {
    store.set((e as { key: string }).key, (e as { value: unknown }).value)
    return { value: undefined }
  })
  on('fs.list', (_, e) =>
    ({
      value: /inbox$/.test((e as { path: string }).path)
        ? [
            { name: '1-old.json', kind: 'file', size: 10, mtimeMs: 1, isLink: false },
            { name: '2-note.json',kind: 'file', size: 10, mtimeMs: 2, isLink: false },
          ]
        : [],
    }),
  )
  on('fs.read', (_, e) => ({
    value: /old\.json$/.test((e as { path: string }).path)
      ? '{"model": "/w/cube.step", broken'
      : JSON.stringify({
          id: '2-note', kind: 'ask', model: '/w/cube.step', name: 'cube.step', comment: 'thinner',
          camera: { viewDir: [0, 0, -1] }, parts: ['cube'],
        }),
  }))
  on('prompt.read', () => ({ value: { text: draft, cursor: draft.length } }))
  on('prompt.fill', (_, e) => {
    fills += 1
    draft += (e as { text: string }).text
    return { isFilled: true, text: draft, cursor: draft.length }
  })
  on('ui.status', () => ({ value: undefined }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', () => ({}))

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  for (let i = 0; i < 5; i++) await clock.advance(1600)

  expect(fills).toBe(1)
  expect(draft.startsWith('Note 1: thinner')).toBe(true)
})

test('a chat that never uses CAD starts no server and makes no .CAD4Ai folder; once used, prompts keep it served', async ($, on) => {
  mock.clock(on)
  const posts: string[] = []
  let runs = 0
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => {
    runs += 1
    return { value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('fs.read', () => ({ value: '{}' }))
  on('store.get', () => ({ value: undefined }))
  on('store.set', () => ({ value: undefined }))
  on('fs.list', () => ({ value: [] }))
  on('http.fetch', (_, e) => {
    const f = e as { url: string; init?: { body?: string } }
    if (/api\/data$/.test(f.url)) posts.push(f.init?.body ?? '')
    return { value: { status: 200, ok: true, headers: {}, text: '{"ok": true}' } }
  })
  on('prompt.submit', (_, e) => e)

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  await $.prompt.submit({ text: 'recept na bábovku', wait: false })
  await new Promise(r => setTimeout(r, 0))
  expect(posts.length).toBe(0)
  expect(runs).toBe(0)

  await $.command.run({ command: 'CAD4Ai', args: '' })
  expect(posts.length).toBe(1)
  await $.prompt.submit({ text: 'hi', wait: false })
  await new Promise(r => setTimeout(r, 0))
  expect(posts.length).toBe(2)
  expect(JSON.parse(posts[0]!).data).toContain('.CAD4Ai')
})

test('a STEP-only export is shown as is, no STL needed', async ($, on) => {
  let written = false
  const writes: { path: string; text: string }[] = []
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('store.get', () => ({ value: undefined }))
  on('store.set', () => ({ value: undefined }))
  on('fs.list', (_, e) => ({
    value: written && /w$/.test((e as { path: string }).path) ? [{ name: 'part.step', kind: 'file', size: 900, mtimeMs: 2000, isLink: false }] : [],
  }))
  on('fs.write', (_, e) => {
    writes.push(e as { path: string; text: string })
    return { value: undefined }
  })
  on('tool.call', () => {
    written = true
    return { result: {} }
  })

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  await $.tool.call({ tool: 'Bash', command: 'python part.py' })
  const latest = writes.find(w => /latest\.json$/.test(w.path))
  expect(JSON.parse(latest!.text).name).toBe('part.step')
})

test('a model the user opened goes with the next message, once', async ($, on) => {
  mock.clock(on)
  let opened: unknown = { id: '1', path: 'C:\\p\\plate.step', script: 'C:\\p\\plate.py' }
  const seen: string[][] = []
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('store.get', () => ({ value: undefined }))
  on('store.set', () => ({ value: undefined }))
  on('http.fetch', () => ({ value: { status: 200, ok: true, headers: {}, text: '{"ok": true}' } }))
  on('fs.read', () => ({ value: JSON.stringify(opened) }))
  on('prompt.submit', (_, e) => {
    seen.push([...(e.context ?? [])])
    return e
  })

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  await $.prompt.submit({ text: 'make it thicker', wait: false })
  await $.prompt.submit({ text: 'and wider', wait: false })
  opened = { id: '2', path: 'C:\\p\\bought.step' }
  await $.prompt.submit({ text: 'add a hole', wait: false })

  expect(seen[0]!.join()).toContain('plate.step')
  expect(seen[0]!.join()).toContain('plate.py')
  expect(seen[1]!.length).toBe(0)
  expect(seen[2]!.join()).toContain('cad4ai retrace')
  expect(seen[2]!.join()).toContain('bought_param.py')
})

test('/CAD4Ai answers with a context list (the host refuses a plain string)', async ($, on) => {
  mock.clock(on)
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('store.get', () => ({ value: undefined }))
  on('store.set', () => ({ value: undefined }))
  on('http.fetch', () => ({ value: { status: 200, ok: true, headers: {}, text: '{"ok": true}' } }))
  on('fs.read', () => ({ value: '{}' }))
  on('fs.stat', () => ({ value: undefined }))

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  const res = await $.command.run({ command: 'CAD4Ai', args: '' })
  expect(Array.isArray(res.context)).toBe(true)
  expect(res.context!.join()).toContain('preview_start')
})

test('what is selected in the viewer goes along with the message, once a note says it itself it does not', async ($, on) => {
  mock.clock(on)
  const seen: string[][] = []
  let text = 'pointing: hole Ø6.6 of PLATE'
  on('command.register', () => ({ value: { command: 'CAD4Ai' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'started', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('store.get', () => ({ value: undefined }))
  on('store.set', () => ({ value: undefined }))
  on('fs.list', () => ({ value: [] }))
  on('http.fetch', () => ({ value: { status: 200, ok: true, headers: {}, text: '{"ok": true}' } }))
  on('fs.read', (_, e) => ({ value: /pointing\.json$/.test((e as { path: string }).path) ? JSON.stringify({ text, time: Date.now() / 1000 }) : '{}' }))
  on('prompt.submit', (_, e) => {
    seen.push([...((e as { context?: string[] }).context ?? [])])
    return e
  })

  await $.session.start({ cwd: '/w', surface: 'desktop', isInteractive: true })
  await $.prompt.submit({ text: 'zvětši to na M8', wait: false })
  await new Promise(r => setTimeout(r, 0))
  expect(seen.at(-1)).toEqual(['pointing: hole Ø6.6 of PLATE'])
  await $.prompt.submit({ text: 'Note 1: bigger\n\n— 3D annotation from CAD4Ai, model m', wait: false })
  await new Promise(r => setTimeout(r, 0))
  expect(seen.at(-1)).toEqual([])
  await $.prompt.submit({ text: 'Reply on pin 7 of m.cad4ai: loose', wait: false })
  await new Promise(r => setTimeout(r, 0))
  expect(seen.at(-1)).toEqual([])
  text = ''
  await $.prompt.submit({ text: 'a teď něco jiného', wait: false })
  await new Promise(r => setTimeout(r, 0))
  expect(seen.at(-1)).toEqual([])
})
