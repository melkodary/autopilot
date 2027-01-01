// What the server says, and reading it again.
import {draw} from './deck.js'
import {STOPPED, length, read} from './dom.js'
import {dragging, moves} from './move.js'
import './unsent.js'

/** @import {Brake, Ideas, Marks, Night, Program, Queue, Run, Sessions, Setting, Stats, Usage} from './server.js' */

/** @type {Program} */
export let program = null
/** @type {Queue} */
export let queue = null
/** @type {Usage} */
export let usage = null
/** @type {Night[]} */
export let nights = null
/** @type {Setting[]} */
export let settings = null
/** @type {Marks} */
export let marks = null  // what the owner thinks of each decision: {session: {number: its mark}}
/** @type {Ideas} */
export let ideas = null  // the specs and research on main
export let noIdeas = ''  // why they can't be read
/** @type {Sessions} */
export let sessions = null  // those that are open in the repos, as autopilot last saw them
export let trouble = '', unread = ''  // why the queue, or the settings, can't be read
export let updated = false  // the server is newer than the page that is open here
let version = null, stale = true, loading = false, loads = 0, pressed = 0, latest = null

// Every task that runs, the longest-running first. An answer from before an update has only one of them.
/** @returns {Run[]} */
export const running = (q = queue) => q?.runs || (q?.running ? [q.running] : [])
const ids = list => list.map(t => t.id).sort().join(' ')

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
    // A task started or ended since the queue was read. The server from before an update says only whether any runs.
    const behind = queue && (program.running ? [...program.running].sort().join(' ') !== ids(running()) : program.on && (program.kind === 'running') !== !!running().length)
    if (behind && !loading && !dragging) load()
    if (program.starts || before !== JSON.stringify(program)) draw()  // a countdown goes on while the answer stays the same
  } catch {}  // load() says so when the page is gone
}

// After 2 minutes nobody knows what the sessions do. One look that failed doesn't count yet.
export const sessionsOld = () => !sessions?.at || Date.now() - sessions.at > 12e4
let asksSessions = 0, shownSessions = ''
export async function readSessions() {
  const mine = ++asksSessions
  try {
    const r = await fetch('/sessions'), said = r.ok ? await r.json() : null  // the server from before an update doesn't know it
    if (mine !== asksSessions) return
    sessions = said || sessions
  } catch {}  // load() says so when the page is gone
  const now = JSON.stringify([sessions && {...sessions, at: 0}, sessionsOld() && sessions?.at])
  if (now === shownSessions) return
  shownSessions = now
  draw()
}

/** @type {Brake} */
export let brake = null  // how close each session is to the brake. Nothing while that can't be read
export let brakeFailed = false, brakeLines = false  // whether the last reading failed, and whether it has the graph's points
let asksBrake = 0, shownBrake = ''
export async function readBrake() {
  const mine = ++asksBrake, lines = location.hash === '#brake'  // only that screen has a use for the points
  let said = null
  try {
    const r = await read(`/brake${lines ? '?lines=1' : ''}`, 5000)  // not so long that the next reading begins first
    said = r.ok ? await r.json() : null  // the server from before an update doesn't know it
  } catch {}  // load() says so when the page is gone
  if (mine !== asksBrake) return
  brake = said
  brakeFailed = !said
  brakeLines = !!said && lines
  const now = JSON.stringify([said && {...said, at: 0}, brakeFailed, lines])
  if (now === shownBrake && !lines) return  // the graph moves on also while the numbers stay
  shownBrake = now
  draw()
}

/** @type {Stats} */
export let stats = null  // the brake in the last 30 days
export let statsFailed = false  // whether the last asking failed
let asksStats = 0
// The server answers with what it has. While it reads for the first time, it is asked again.
export async function readStats() {
  const mine = ++asksStats
  let said = null
  try {
    const r = await read('/stats', 5000)
    said = r.ok ? await r.json() : null  // the server from before an update doesn't know it
  } catch {}  // load() says so when the page is gone
  if (mine !== asksStats) return
  stats = said || stats
  statsFailed = !said
  draw()
  // Soon, as it takes seconds at most, and the screen should follow it.
  if (said?.reading && location.hash === '#stats') setTimeout(() => { if (mine === asksStats) readStats() }, 300)
}

// What git says takes a moment, and seconds on a busy Mac. Until then the page shows the queue as it was last worked out.
async function readSaved(wanted) {
  try {
    const r = await read('/queue-saved'), saved = r.ok ? await r.json() : null
    if (!saved || !stale || dragging || !wanted()) return  // the newer one was faster, or it is from before the last change
    queue = saved
    draw()
  } catch {}  // load() says so when the page is gone
}

async function readUsage() {
  try {
    const u = await read('/usage')
    usage = u.ok ? await u.json() : {limits: []}
  } catch { usage ??= {limits: []} }
  draw()
}
let settles = 0  // how often a setting was saved
async function readSettings() {
  const before = settles
  try {
    const r = await read('/settings'), said = r.ok ? await r.json() : await r.text()
    if (before !== settles) return  // it may be from before the last change, which is followed by a reading of its own
    settings = r.ok ? said : null
    unread = r.ok ? '' : said
  } catch { [settings, unread] = [null, STOPPED] }
  draw()
}

// Shows what was just saved at once.
export function settled(saved) {
  settles++
  settings = settings?.map(s => s.key in saved ? {...s, value: saved[s.key]} : s) || null
}

export async function readMarks(session) {  // of all, or only of this one
  const before = pressed
  try {
    const r = await read(session ? `/decisions?session=${encodeURIComponent(session)}` : '/decisions'), kept = r.ok ? await r.json() : null
    if (kept && before === pressed) marks = session ? {...marks, ...kept} : kept  // else it may be from before the last press
  } catch {}  // load() says so when the page is gone
  draw()
}
export function marked(session, now) {
  pressed++
  marks = {...marks, [session]: now}
  draw()
}

// The server answers with its last reading of the repos. While it makes a new one, it is asked again.
let asksIdeas = 0
export async function readIdeas() {
  const mine = ++asksIdeas
  try {
    const r = await read('/ideas'), said = r.ok ? await r.json() : await r.text()
    if (mine !== asksIdeas) return
    if (r.ok) ideas = said
    noIdeas = r.ok ? '' : said
  } catch { noIdeas = STOPPED }
  if (mine !== asksIdeas) return
  draw()
  if (ideas?.reading && !noIdeas) setTimeout(() => { if (mine === asksIdeas) readIdeas() }, 2000)
}

async function readNights() {
  const n = await read('/nights')
  compare(n)
  if (!n.ok) throw new Error(await n.text())
  nights = await n.json()
  draw()
}

// The queue as autopilot knows it. Nothing comes of it once `wanted` says that something was changed since.
async function readQueue(wanted) {
  const r = await read('/queue')
  if (!r.ok) throw new Error(await r.text())
  const fresh = await r.json()
  while (dragging) await new Promise(done => setTimeout(done, 100))  // the drop needs the queue it began with
  if (!wanted()) return
  queue = fresh
  stale = false
  await look()
  draw()
}

// Done once the newest reading is, also if that began after this one.
export const load = () => latest = readAll()

async function readAll() {
  const before = moves, mine = ++loads, wanted = () => before === moves && mine === loads
  loading = true
  try {
    // Each part shows as soon as it is there.
    readUsage()
    readSettings()
    readMarks()
    look()
    readSessions()
    if (stale) readSaved(wanted)
    await Promise.all([readQueue(wanted), readNights(), readIdeas()])
    if (mine !== loads) return latest
    if (!wanted() || !trouble) return
    trouble = ''
    draw()
  } catch (err) {
    if (mine !== loads) return latest
    trouble = `Can\u2019t load the queue${queue ? ', so this is how it was before' : ''}. ${err.message}. Check that \u201cautopilot.py page\u201d is still running, then reload.`
    draw()
  } finally {
    if (mine === loads) loading = false
  }
}
export const refresh = () => { if (!loading && !dragging) load() }

// The list never asks GitHub. Opening a task does, for that one, and then the queue goes by what it said.
export let asking = '', unasked = ''  // the task that GitHub is asked about, and the one it could not be asked about
let asks = 0
export async function check(id) {
  const mine = ++asks
  asking = id
  unasked = ''
  draw()
  let said = null
  try {
    const r = await read(`/check?task=${encodeURIComponent(id)}`)
    said = r.ok ? await r.json() : null
  } catch {}  // load() says so when the page is gone
  if (mine === asks) {  // else another one was opened since
    asking = ''
    if (!said?.read) unasked = id
  }
  stale = true  // so that what it said shows at once
  draw()
  load()
}

// Shows a saved edit at once: working out the queue again takes seconds. Where the task belongs now shows after that.
export function edited(id, said) {
  let now
  try { now = JSON.parse(said) } catch { return }  // the server from before an update says only that it is done
  if (!queue || !now.edit) return
  queue.edit[id] = now.edit
  for (const t of [...queue.tonight, ...queue.waiting].flatMap(t => [t, ...(t.group || [])])) if (t.id === id) Object.assign(t, now.about)
}

// Something was just changed, so what is shown is out of date until it is read again.
export function changed(removed) {
  if (removed && queue) for (const [k, list] of Object.entries(queue)) if (Array.isArray(list)) queue[k] = list.filter(t => (t.id ?? t.task) !== removed)
  stale = true
  return load()
}
