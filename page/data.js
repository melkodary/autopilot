// What the server says, and reading it again.
import {draw} from './deck.js'
import {STOPPED, length, read} from './dom.js'
import {dragging, moves} from './move.js'
import './unsent.js'

export let program = null, queue = null, usage = null, nights = null, settings = null
export let marks = null  // what the owner thinks of each decision: {session: {number: its mark}}
export let old = false  // the queue is the one from last time
export let trouble = '', unread = ''  // why the queue, or the settings, can't be read
export let updated = false  // the server is newer than the page that is open here
let version = null, stale = true, loading = false, loads = 0, pressed = 0

// Whether the queue that is being read may hold what the one shown here doesn't.
export const checking = () => stale && !trouble

// What starts next by itself: paused tasks go on first.
export const upNext = () => queue && (queue.paused.find(t => !t.by_owner && !t.waits) || queue.tonight[0])
// While the next task waits only for you to be away: how long that still takes, in whole minutes. Else nothing.
export const countdown = () => program?.starts ? `in ${length(Math.max(1, Math.ceil((program.starts - Date.now()) / 6e4)) * 6e4)}` : ''

function compare(answer) {
  const now = answer.headers.get('X-Version'), before = updated
  version ??= now
  updated = now !== version
  if (updated !== before) draw()
}

export async function look() {
  try {
    const r = await fetch('/program'), before = JSON.stringify(program)
    compare(r)
    if (!r.ok) return
    program = await r.json()
    // A task started or ended since the queue was read.
    const behind = queue && program.on && (program.kind === 'running') !== !!queue.running
    if (behind && !loading && !dragging) load()
    if (program.starts || before !== JSON.stringify(program)) draw()  // a countdown goes on while the answer stays the same
  } catch {}  // load() says so when the page is gone
}

// Working out the queue takes seconds, most of them for GitHub. Until then the page shows it as it was last time.
function lastTime() {
  if (queue) return
  try {
    const kept = JSON.parse(localStorage.queue || 'null')
    if (kept?.version !== version) return  // another version of the page may have kept it in another form
    queue = kept.queue
    if (program?.kind !== 'running') queue.running = null
    old = true
    draw()
  } catch {}
}
function keep() {
  try { localStorage.queue = JSON.stringify({version, queue}) } catch {}  // no room: the next visit starts blank
}

async function readUsage() {
  try {
    const u = await read('/usage')
    usage = u.ok ? await u.json() : {limits: []}
  } catch { usage ??= {limits: []} }
  draw()
}
async function readSettings() {
  try {
    const r = await read('/settings')
    settings = r.ok ? await r.json() : null
    unread = r.ok ? '' : await r.text()
  } catch { [settings, unread] = [null, STOPPED] }
  draw()
}

async function readMarks() {
  const before = pressed
  try {
    const r = await read('/decisions'), kept = r.ok ? await r.json() : null
    if (kept && before === pressed) marks = kept  // else it may be from before the last press
  } catch {}  // load() says so when the page is gone
  draw()
}
export function marked(session, now) {
  pressed++
  marks = {...marks, [session]: now}
  draw()
}

export async function load() {
  const before = moves, mine = ++loads
  loading = true
  try {
    // Each part shows as soon as it is there.
    const answer = read('/queue')
    answer.catch(() => {})  // said below
    readUsage()
    readSettings()
    readMarks()
    const [n] = await Promise.all([read('/nights'), look().then(lastTime)])
    compare(n)
    if (!n.ok) throw new Error(await n.text())
    nights = await n.json()
    draw()
    const r = await answer
    if (!r.ok) throw new Error(await r.text())
    const fresh = await r.json()
    while (dragging) await new Promise(done => setTimeout(done, 100))  // the drop needs the queue it began with
    if (before !== moves || mine !== loads) return  // worked out before the last change, which loads again
    queue = fresh
    old = stale = false
    trouble = ''
    keep()
    await look()
    draw()
  } catch (err) {
    if (mine !== loads) return
    trouble = `Can\u2019t load the queue${queue ? ', so this is how it was before' : ''}. ${err.message}. Check that \u201cautopilot.py page\u201d is still running, then reload.`
    old = false
    draw()
  } finally {
    if (mine === loads) loading = false
  }
}
export const refresh = () => { if (!loading && !dragging) load() }

// Shows a saved edit at once: working out the queue again takes seconds. Where the task belongs now shows after that.
export function edited(id, said) {
  let now
  try { now = JSON.parse(said) } catch { return }  // the server from before an update says only that it is done
  if (!queue || !now.edit) return
  queue.edit[id] = now.edit
  for (const t of [...queue.tonight, ...queue.waiting]) if (t.id === id) Object.assign(t, now.about)
  keep()
}

// Something was just changed, so what is shown is out of date until it is read again.
export function changed(removed) {
  if (removed && queue) for (const [k, list] of Object.entries(queue)) if (Array.isArray(list)) queue[k] = list.filter(t => (t.id ?? t.task) !== removed)
  stale = true
  return load()
}
