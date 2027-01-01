// What the running worker does now. It asks every 5 seconds while this is on the screen, and changes only the words that differ, so that
// what is selected stays. None of it is kept in the browser.
import {sessionAt} from './address.js'
import {chip, clock, count, el, head, icon, link} from './dom.js'
/** @import {Live, Now as Doing} from './server.js' */

export const ASK = 5000

// A length of time, to the second while it is short.
export function lasted(ms) {
  const s = Math.max(0, Math.round(ms / 1000)), m = Math.floor(s / 60)
  return s < 60 ? `${s} s` : m < 10 ? `${m} min${s % 60 ? ` ${s % 60} s` : ''}` : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`
}
const sofar = from => `for ${lasted(Date.now() - from)}`

export function words(e, text) {
  if (e.textContent !== text) e.textContent = text
  if (e.hidden !== !text) e.hidden = !text
}

// The same row for the same thing each time. A new one goes to its place, and one that is over goes.
function rows(list, items, make, fill) {
  const old = list.rows ??= new Map(), ids = items.map(i => String(i.id))
  for (const [id, row] of old) if (!ids.includes(id)) { row.at.remove(); old.delete(id) }
  items.forEach((item, i) => {
    const id = ids[i]
    if (!old.has(id)) old.set(id, make(item))
    if (list.children[i] !== old.get(id).at) list.insertBefore(old.get(id).at, list.children[i] || null)
    fill(old.get(id), item)
  })
}

export const SECRETS = 'Known kinds of keys are hidden. Others can still show.'
const QUIET = 'A long command or a long answer is quiet too, so this can be fine. What a command prints shows when it ends.'
const UNREAD = 'What it does now can\u2019t be read. Claude Code may have changed how it keeps its sessions. The task goes on as usual.'

class Now {
  /** @type {Live} */ said

  constructor(session) {
    this.session = session
    this.parts = {quiet: el('span', {className: 'soft push'}), line: el('span', {className: 'big', dir: 'auto'}), long: el('span', {className: 'mono soft'}), code: el('pre', {className: 'code', tabIndex: 0}),
      more: el('p', {className: 'small soft'}), note: el('p', {className: 'small soft'}), count: count(''), agents: el('ul', {className: 'lines'}), steps: el('ol', {className: 'lines'})}
    const {quiet, line, long, code, more, note, count: n, agents, steps} = this.parts
    this.busy = el('div', {}, head('Subagents at work', n), agents)
    this.past = el('div', {}, head('Its last five steps'), steps)
    this.at = el('section', {className: 'now-panel'}, el('div', {className: 'body stack'}, el('p', {className: 'doing'}, line, long, quiet), code, more, note), this.busy, this.past,
      el('div', {className: 'secrets row'}, link('now-whole', sessionAt(session), {className: 'key'}, 'Everything it wrote and ran', icon('go')), el('p', {className: 'grow small soft'}, SECRETS)))
    this.at.ariaLabel = 'What it does now'
    this.at.id = 'now-panel'
    this.at.dataset.session = session  // so that it never looks like the panel of another one
    this.draw()
  }

  async ask() {
    if (this.asking) return
    this.asking = true
    this.asked = Date.now()
    try {
      const r = await fetch(`/live?session=${encodeURIComponent(this.session)}`)
      if (r.ok) this.said = await r.json()
      else if (r.status === 500) this.said = {state: 'unread'}  // after an update the old server says 404 for some seconds, and then nothing changes
    } catch {}  // the page says so when it is gone
    this.asking = false
    this.draw()
  }

  draw() {
    const {quiet, line, long, code, more, note, count: n, agents, steps} = this.parts, s = /** @type {Doing} */ (this.said), state = this.said?.state, now = state === 'now'
    words(line, now ? s.line : state === 'starting' ? 'It is starting' : s ? '' : 'Reading what it does\u2026')
    words(long, now ? sofar(s.from) : '')
    words(code, now ? s.code : '')
    words(more, now && s.more ? `${s.more} more after it` : '')
    const still = now ? Date.now() - s.newest : 0
    words(quiet, !now ? '' : still >= 60000 ? `Nothing new for ${Math.floor(still / 60000)} min` : s.ended ? `${s.by_agent ? 'A subagent\u2019s last step' : 'Last step'} ended ${lasted(Date.now() - s.ended)} ago` : `It ${s.again ? 'went on' : 'started'} a moment ago`)
    words(note, state === 'unread' ? UNREAD : still >= 300000 ? QUIET : s?.unsure ? 'It may also be thinking, which can\u2019t be seen.' : '')
    const beside = now ? [...s.agents, ...s.commands.map(c => ({...c, role: 'A command', on: ''}))] : []
    this.busy.hidden = !beside.length
    words(this.busy.querySelector('h2'), s?.commands?.length ? 'At work in the background' : 'Subagents at work')
    words(n, String(beside.length))
    rows(agents, beside, () => {
      const role = el('b', {dir: 'auto'}), on = el('span', {className: 'mono soft'}), does = el('span', {className: 'does', dir: 'auto'}), code = el('span', {className: 'under mono soft'}), long = el('span', {className: 'mono soft took'})
      return {at: el('li', {className: 'step'}, el('span', {className: 'who'}, role, on), el('span', {className: 'grow'}, does, code), long), role, on, does, code, long}
    }, (row, a) => {
      words(row.role, a.role)
      words(row.on, a.on)
      words(row.does, a.line)
      words(row.code, a.code)
      words(row.long, sofar(a.from))
    })
    words(this.past.querySelector('h2'), s?.steps?.length < 5 ? 'Its steps so far' : 'Its last five steps')
    this.past.hidden = !now || !s.steps.length
    rows(steps, now ? s.steps.map(x => ({...x, id: x.n})) : [], () => {
      const time = el('time', {className: 'mono soft'}), line = el('span', {dir: 'auto'}), code = el('span', {className: 'under mono soft'}), took = el('span', {className: 'mono soft took'}), runs = chip('Running')
      return {at: el('li', {className: 'step'}, time, el('span', {className: 'grow'}, line, code), took, runs), time, line, code, took, runs}
    }, (row, x) => {
      words(row.time, clock(x.at))
      words(row.line, x.line)
      words(row.code, x.code)
      words(row.took, x.how === 'cut' ? 'didn\u2019t finish' : x.how === 'running' ? '' : `${x.how === 'failed' ? 'failed \u00b7 ' : ''}${lasted(x.took)}`)
      row.took.classList.toggle('red', x.how === 'failed')
      row.runs.hidden = x.how !== 'running'
    })
  }
}

let shown = null
// The panel of this session: always the same one, so that drawing the page again leaves it as it is.
/** @param {{session?: string}} run */
export function livePanel({session}) {
  if (!session) return null  // the server from before an update doesn't say it
  if (shown?.session !== session) shown = new Now(session)
  // Asked once it is on the screen. While the other tab is open, it isn't.
  if (!shown.at.isConnected) queueMicrotask(() => {
    if (!shown.at.isConnected) return
    shown.draw()
    shown.ask()
  })
  return shown.at
}

const open = () => shown?.at.isConnected && !document.hidden
setInterval(() => {
  if (!open()) return
  shown.draw()
  if (Date.now() - shown.asked >= ASK - 500) shown.ask()
}, 1000)
document.addEventListener('visibilitychange', () => { if (open()) shown.ask() })
