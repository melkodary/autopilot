// Everything that a worker wrote and ran, or its subagent. New steps are added every 5 seconds while it works. The view keeps the elements it
// made and changes only what differs, so what you unfolded, selected or focused stays. None of it is kept in the browser.
import {here, nightAt, sessionAt, taskAt, up} from './address.js'
import {checking, nights, running} from './data.js'
import {draw} from './deck.js'
import {$, chip, clock, date, el, head, icon, link, panel, put, several, title, wrong} from './dom.js'
import {ASK, SECRETS, lasted, words} from './live.js'
import {copied} from './report.js'
import {find, line, list, member} from './side.js'
import {runs} from './task.js'
/** @import {Agent, Break, Entry, StepHeld, Task, WholeSession} from './server.js' */

const MOST = 200  // how many lines are drawn at first
const KEEP = 8  // views that are kept, so that going back to one shows it as it was
const short = id => id.length > 12 ? `${id.slice(0, 4)}\u2026${id.slice(-4)}` : id
const HOW = {cut: 'didn\u2019t finish', held: 'goes on after the pause', running: '', passed: '', failed: 'failed'}
/** @param {Entry} x */
const ended = x => [HOW[x.how], x.took === null ? '' : lasted(x.took)].filter(Boolean).join(' \u00b7 ')
const time = at => el('time', {className: 'mono soft'}, clock(at))

// What is under a step once it is unfolded.
const CUT = 'This is as much of it as the page shows.'
/** @param {Entry} x @param {StepHeld} said */
function note(x, said) {
  if (said.not_run) return 'It never ran: the task paused before it began.'
  return {running: 'What came back shows when it ends.', held: 'It has no result yet: the task paused at it, and goes on with it.', cut: 'It has no result: it was stopped before it ended.'}[x.how] || ''
}

// A line that unfolds: a step, or what it was told.
class Fold {
  /** @type {StepHeld} */ said
  /** @type {Entry} */ x

  constructor(view, x) {
    this.view = view
    this.parts = {}  // those that were asked for whole, by their place
    this.name = el('span', {className: 'grow', dir: 'auto'})
    this.took = el('span', {className: 'mono soft took'})
    this.runs = chip('Running', 'green live')
    this.inside = el('div', {className: 'inside'})
    this.trouble = el('p', {className: 'small red', role: 'alert', hidden: true})
    this.at = el('details', {className: 'entry', ontoggle: () => { if (this.at.open && !this.said) this.read() }}, el('summary', {}, icon('go', 'turn'), time(x.at), this.name, this.took, this.runs), this.inside)
    this.fill(x)
  }

  fill(x) {
    const ends = this.x && this.x.how !== x.how
    this.x = x
    words(this.name, x.kind === 'step' ? x.line : !this.view.first(x) ? 'What it was told next' : this.view.agent ? 'What it was asked' : 'The task it was given')
    words(this.took, x.kind === 'step' ? ended(x) : '')
    this.took.classList.toggle('red', x.how === 'failed')
    this.runs.hidden = x.how !== 'running'
    if (!ends) return
    this.said = null
    this.reads = (this.reads || 0) + 1  // an answer that is still to come is from before it ended
    if (this.at.open) this.read()
  }

  async read(part) {
    const x = this.x, rest = part !== undefined, asked = rest ? 0 : this.reads = (this.reads || 0) + 1
    if (!this.inside.children.length) put(this.inside, el('p', {className: 'small soft'}, 'Reading it\u2026'))
    /** @type {StepHeld} */
    let said = null
    try {
      const r = await fetch(`/step?${this.view.asks}&n=${x.n}${part === undefined ? '' : '&all=1'}`)
      said = r.ok ? await r.json() : null
    } catch {}  // the page says so when it is gone
    if (rest) {
      if (!said) return words(this.trouble, 'The rest can\u2019t be read now. Try again in a moment.')
      this.parts[part] = said.parts[part]
      if (!this.said) return  // it ended meanwhile, and is being read again
    } else if (asked !== this.reads) return  // it was asked again meanwhile, and that answer is newer
    else this.said = said
    if (!this.said) return put(this.inside, el('p', {className: 'small soft'}, 'This can\u2019t be read now. Fold it and try again in a moment.'))
    this.draw()
    if (rest) this.inside.querySelectorAll('pre')[part]?.focus({preventScroll: true})  // its button is gone
  }

  draw() {
    words(this.trouble, '')
    const text = note(this.x, this.said)
    put(this.inside, this.said.parts.map((p, i) => {
      const shown = this.parts[i] || p
      return [shown.name ? el('p', {className: 'label'}, shown.name) : null,
        shown.text ? el('pre', {className: 'code', tabIndex: 0, dir: 'auto', ariaLabel: shown.name || null}, shown.text) : el('p', {className: 'small soft'}, 'Nothing'),
        shown.more ? this.more(i, shown.lines ? `Show the other ${several(shown.lines, 'line')}` : 'Show the rest') : null,
        shown.cut ? el('p', {className: 'small soft'}, CUT) : null]
    }), text ? el('p', {className: 'small soft'}, text) : null, this.x.report && !this.view.agent ? el('p', {}, el('a', {className: 'link', href: up()}, 'Read it on the task\u2019s screen')) : null, this.trouble)
  }

  more(i, text) {
    const b = el('button', {className: 'key pill'}, text)
    b.onclick = () => this.read(i)
    return b
  }
}

// A step that started a subagent, which opens that one's own view.
class Started {
  constructor(view, x) {
    this.role = el('b', {dir: 'auto'})
    this.about = el('span', {className: 'soft'})
    this.took = el('span', {className: 'mono soft took'})
    this.works = chip('At work', 'green live')
    this.at = link(`agent-${x.agent.id}`, sessionAt(view.id, x.agent.id), {className: 'entry'}, el('span', {className: 'blank'}), time(x.at), el('span', {className: 'grow'}, this.role, this.about), this.took, this.works, icon('go'))
    this.fill(x)
  }

  fill({agent: a}) {
    if (!a) return  // its file can't be read right now
    words(this.role, a.role)
    words(this.about, ` \u00b7 ${['a subagent', a.on, `${several(a.steps, 'step')}${a.how === 'working' ? ' so far' : ''}`].filter(Boolean).join(' \u00b7 ')}`)
    words(this.took, a.how === 'working' ? '' : a.how === 'cut' ? HOW.cut : lasted(a.took))
    this.works.hidden = a.how !== 'working'
  }
}

/** @param {Entry} x */
const wrote = x => ({at: el('div', {className: 'entry wrote'}, el('p', {className: 'mono soft'}, `${clock(x.at)} \u00b7 It wrote`), el('p', {className: 'text', dir: 'auto'}, x.text)), fill() {}})
/** @param {Entry} x */
const thought = x => ({at: el('div', {className: 'entry'}, el('span', {className: 'blank'}), time(x.at), el('span', {className: 'grow soft'}, 'Thought about it'), el('span', {className: 'mono soft took'}, lasted(x.took))), fill() {}})
/** @param {Entry} x */
const make = (view, x) => x.kind === 'text' ? wrote(x) : x.kind === 'thought' ? thought(x) : x.agent ? new Started(view, x) : new Fold(view, x)

// Where the session stood still, in words.
/** @param {Break} b */
function stood(b) {
  const day = at => date(at) === date(b.at ?? b.on) ? '' : `${date(at)}, `, paused = b.how === 'paused', at = b.at ? ` at ${clock(b.at)}` : ''
  const on = b.on ? `It went on at ${day(b.on)}${clock(b.on)}` : ''
  if (b.sent) return `It ended${at}. ${on}${b.sent === 'conflict' ? ', to resolve the conflicts of its PR' : `, with the ${several(b.sent, 'change')} you sent`}.`
  return `${paused ? 'Paused' : 'It stopped'}${at}${b.why ? `, because ${b.why}` : ''}. ${on ? `${on}.` : b.waits ? 'It hasn\u2019t gone on yet.' : 'It didn\u2019t go on in this session.'}`
}

class Whole {
  /** @type {string} */ id
  /** @type {string} */ agent
  /** @type {string} */ asks
  /** @type {Entry[]} */ items
  /** @type {Entry[]} */ news
  /** @type {Agent[]} */ agents
  /** @type {number} */ steps

  constructor(id, agent) {
    Object.assign(this, {id, agent, asks: `id=${encodeURIComponent(id)}&agent=${encodeURIComponent(agent)}`, items: [], from: 0, read: 0, news: [], only: false, state: ''})
    this.rows = new Map()
    this.still = []  // the lines at the pauses
    this.name = title('')
    this.meta = el('p', {className: 'soft'})
    this.every = el('button', {className: 'key pill', id: 'every', onclick: () => this.choose(false)}, 'Everything')
    this.texts = el('button', {className: 'key pill', id: 'only', onclick: () => this.choose(true)}, 'Only what it wrote')
    this.copy = el('button', {className: 'key pill push', id: 'copy-command', onclick: () => copied(this.run.command)}, 'Copy the command to open a copy')
    this.top = el('div', {className: 'stack'}, this.name, this.meta, el('div', {className: 'row'}, this.every, this.texts, this.copy))  // always the same one, so that what is selected there stays
    this.before = el('button', {className: 'earlier', id: 'earlier', onclick: () => this.earlier()})
    this.log = el('div', {className: 'log'})
    this.none = el('p', {className: 'secrets small soft', hidden: true}, 'It wrote nothing yet.')
    this.follows = el('p', {className: 'small soft'})
    this.at = panel('', this.before, this.log, this.none, el('div', {className: 'secrets stack'}, this.follows, el('p', {className: 'small soft'}, `${SECRETS} Claude Code doesn\u2019t keep what it thought, only for how long.`)))
    this.at.ariaLabel = 'The session, oldest first'
    this.at.id = 'log'
    this.fresh = el('button', {className: 'act pill', id: 'news', onclick: () => this.end()})
    this.newer = el('div', {className: 'newer'}, this.fresh)
    this.at.dataset.session = this.newer.dataset.session = this.asks  // so that they never look like those of another one
    this.choose(false)
    this.told()
  }

  first(x) { return !this.items.some(i => i.kind === 'task' && i.n < x.n) }

  async ask() {
    if (this.asking) return
    this.asking = true
    this.asked = Date.now()
    try {
      const r = await fetch(`/session?${this.asks}&after=${this.read}`), said = r.ok ? await r.json() : await r.text()
      if (r.ok && (this.state === 'there' || here === sessionAt(this.id, this.agent))) this.take(said)  // the first answer opens it, so that waits until you are back
      else if (r.status === 500) this.fails()
      else if (r.status === 404 && said !== 'Not found') this.fails('unknown')  // the server from before an update says just that, for some seconds
    } catch (err) {
      if (!(err instanceof TypeError && /fetch|network|load/i.test(err.message))) {  // the page says so when it is gone
        console.error(err)
        this.read = 0  // some of the lines may be missing, so all are made again
      }
    }
    this.asking = false
  }

  // One that was read before stays as it was.
  fails(state = 'unread') {
    if (this.state === 'there') return
    this.state = state
    draw()
  }

  /** @param {WholeSession} said */
  take(said) {
    const shown = this.at.isConnected, opens = this.state !== 'there' && said.state === 'there', follows = shown && this.atEnd(), bottom = this.at.getBoundingClientRect().bottom
    if (said.state !== 'there' && this.state === 'there' && said.state !== 'gone') return
    this.state = said.state
    if (said.state !== 'there') {
      this.live = said.state === 'starting'
      return draw()
    }
    const {live, steps, agents, all, at} = said
    Object.assign(this, {live, steps, agents, all, read: at})
    if (said.anew) {
      this.rows.clear()
      this.log.replaceChildren()
      this.still = []
      this.items = []
      this.news = []
      this.from = Math.max(0, said.items.length - MOST)
    }
    for (const x of said.changed) {
      this.items[x.n] = x
      this.change(x)
    }
    for (const x of said.items) {
      this.items[x.n] = x
      if (x.n >= this.from) this.add(x)
    }
    this.pauses(said.breaks)
    if (!opens && !follows) this.news.push(...said.items)
    this.told()
    draw()
    if (!this.at.isConnected) return
    if (opens && live) this.end(false)
    else if (!opens && follows) scrollBy(0, this.at.getBoundingClientRect().bottom - bottom)
  }

  add(x, before = null) {
    const row = make(this, x)
    this.rows.set(x.n, row)
    this.log.insertBefore(row.at, before)
  }

  change(x) {
    const old = this.rows.get(x.n)
    if (!old) return
    // The subagent it started is there only now. What is unfolded waits with that.
    if (x.agent && old instanceof Fold) {
      if (old.at.open) return old.fill(x)
      const row = make(this, x), focused = old.at.contains(document.activeElement)
      this.rows.set(x.n, row)
      old.at.replaceWith(row.at)
      return focused && row.at.focus({preventScroll: true})
    }
    old.fill(x)
  }

  pauses(all) {
    all.forEach((b, i) => {
      const e = this.still[i] ??= el('p', {className: 'still small soft'}), next = this.rows.get(b.before)?.at || null
      words(e, stood(b))
      if (b.before < this.from) return e.remove()
      if (e.parentNode !== this.log || e.nextElementSibling !== next) this.log.insertBefore(e, next)
    })
    for (const e of this.still.splice(all.length)) e.remove()
    this.stops = all
  }

  // The ones before those that show. What is on the screen stays where it is.
  earlier() {
    const top = this.log.firstElementChild, was = top.getBoundingClientRect().top, first = this.rows.get(this.from).at, to = this.from
    this.from = 0
    for (const x of this.items.slice(0, to)) this.add(x, first)
    this.pauses(this.stops)
    this.told()
    let at = first
    while (this.only && at && !at.matches('.wrote')) at = at.nextElementSibling
    const next = at?.querySelector('summary') || at || $('only')
    if (!next.matches('summary, a, button')) next.tabIndex = -1
    next.focus({preventScroll: true})  // the button is gone
    scrollBy(0, top.getBoundingClientRect().top - was)
  }

  choose(only) {
    this.only = only
    this.every.ariaPressed = String(!only)
    this.texts.ariaPressed = String(only)
    this.log.classList.toggle('only', only)
    this.told()
  }

  told() {
    const hidden = this.items.slice(0, this.from), n = hidden.filter(x => x.kind === 'step').length
    words(this.before, !hidden.length ? '' : this.only || !n ? 'Show what came before these' : `Show the ${several(n, 'step')} before these`)
    this.none.hidden = !this.only || this.items.slice(this.from).some(x => x.kind === 'text')
    words(this.follows, this.live ? 'It looks for new steps every 5 seconds, and follows while you are at the end.' : '')
    const news = this.news.filter(x => !this.only || x.kind === 'text'), steps = news.filter(x => x.kind === 'step').length
    words(this.fresh, !news.length ? '' : steps ? several(steps, 'new step') : 'It wrote more')
  }

  atEnd() { return this.at.getBoundingClientRect().bottom <= innerHeight + 40 }
  seen() {
    if (!this.news.length || !this.atEnd()) return
    this.news = []
    this.told()
  }
  end(press = true) {
    scrollBy(0, this.at.getBoundingClientRect().bottom - innerHeight + 16)
    this.news = []
    if (press) {
      const last = this.log.lastElementChild, to = last?.querySelector('summary') || last
      if (to && !to.matches('summary, a')) to.tabIndex = -1
      to?.focus({preventScroll: true})  // the button is gone
    }
    this.told()
  }

  // What the page knows of the run that this is of.
  about(run) {
    this.run = run
    this.copy.hidden = !run?.command
    const its = this.agents?.find(a => a.id === this.agent), name = run?.name
    words(this.meta, (this.agent ? [name ? `A subagent of ${name}` : 'A subagent', its?.on] : [name, short(this.id)])
      .concat(`${several(this.steps ?? 0, 'step')}${this.live ? ' so far' : ''}`, !this.agent && run?.kept ? `kept until about ${date(run.kept)}` : '').filter(Boolean).join(' \u00b7 '))
    return its
  }
}

const views = new Map()
let shown = null
function view(id, agent) {
  const key = sessionAt(id, agent), found = views.get(key) || new Whole(id, agent)
  views.delete(key)
  views.set(key, found)  // the latest at the end
  if (views.size > KEEP) views.delete(views.keys().next().value)
  const comes = shown !== found || !found.at.isConnected && Date.now() - found.asked >= ASK
  shown = found
  if (comes) found.ask()
  return found
}

// The runs of this session, the latest first, and where that is on the page: under its task while the queue shows that, else under its night.
function place(id) {
  const all = (nights || []).flatMap(night => night.tasks.map((t, i) => ({t, night, n: i + 1}))).filter(r => r.t.session === id).sort((a, b) => b.t.from - a.t.from)
  const now = running().find(t => t.session === id), run = /** @type {Task} */ (all[0]?.t || now), task = run && (run.task ?? run.id)
  const part = task && !find(task) && member(task), name = find(task)?.t.name
  return {run: run && {...run, command: now?.command || run.command, kept: now?.kept || run.kept}, task, trail: !run ? [['Queue', '#queue']] : name ? [['Queue', '#queue'], [name, taskAt(task)]]
    : part ? [['Queue', '#queue'], [part.t.name, taskAt(part.t.id)], [part.m.name, taskAt(task)]]
      : all.length ? [[all[0].night.label, nightAt(all[0].night)], [`Task ${all[0].n} of ${all[0].night.tasks.length}`, nightAt(all[0].night, all[0].n)]] : [['Queue', '#queue']]}
}

export function sessionScreen(id, agent = '') {
  const v = view(id, agent), {run, task, trail} = place(id), its = v.about(run), agents = v.agents || []
  // All sessions of the task, the latest first, so that the arrow keys go through them in the same order from each.
  const sessions = [...new Map((task ? runs(task) : []).filter(t => t.session).map(t => [t.session, t])).values()], others = sessions.filter(t => t.session !== id)
  const mine = [sessionAt(id), ...agents.map(a => sessionAt(id, a.id))], all = sessions.length ? sessions.flatMap(t => t.session === id ? mine : [sessionAt(t.session)]) : mine
  const side = [v.state === 'there' ? list('Who worked in it', null,
    line('who-worker', sessionAt(id), !agent, el('span', {className: 'grow'}, 'The worker'), el('span', {className: 'mono soft'}, several(v.all, 'step'))),
    agents.map(a => line(`who-${a.id}`, sessionAt(id, a.id), a.id === agent, el('span', {className: 'grow', dir: 'auto'}, a.role, el('span', {className: 'soft'}, [a.on, {ended: 'ended', cut: 'cut off', working: ''}[a.how]].filter(Boolean).map(w => ` \u00b7 ${w}`))), el('span', {className: 'mono soft'}, a.steps, el('span', {className: 'sr'}, a.steps === 1 ? ' step' : ' steps'))))) : null,
  run?.command ? panel('', head('Open a copy in Claude Code'), el('div', {className: 'body stack'}, el('pre', {className: 'code', tabIndex: 0, ariaLabel: 'The command'}, run.command),
    el('p', {className: 'small soft'}, 'It opens a copy in plan mode, never the session itself, so the task can still go on.'))) : null,
  run ? others.length ? list('This task\u2019s other sessions', null, others.map(t => line(`other-${t.session}`, sessionAt(t.session), false, el('span', {className: 'grow'}, `${date(t.from)}, ${clock(t.from)}`), el('span', {className: 'small soft'}, t.status))))
    : panel('', head('This task\u2019s other sessions'), el('p', {className: 'body small soft'}, 'None. A retry would have one of its own.')) : null]
  const levels = [...trail, ['Session', sessionAt(id)], ...(agent ? [[its?.role || 'A subagent', sessionAt(id, agent)]] : [])]
  return {trail: levels, side, lines: {all, at: all.indexOf(sessionAt(id, agent))}, main: main(v, agent, its, run, trail)}
}

function main(v, agent, its, run, trail) {
  const back = trail.length > 1 ? link('back', trail.at(-1)[1], {className: 'key'}, 'Back to the task') : null, says = (name, ...kids) => [el('div', {className: 'stack'}, title(name), ...kids)]
  if (v.state === 'unknown') return wrong(agent ? 'This session has no such subagent.' : 'No worker had a session with this ID. Your own sessions can\u2019t be opened here.', back)
  if (v.state === 'gone') return says('This session is gone', el('p', {}, 'Claude Code deleted it. It keeps a session for 30 days, unless you set another time. The task\u2019s report and its PR are still there.'), back ? el('div', {className: 'row'}, back) : null)
  if (v.state === 'unread') return [says('This session can\u2019t be read'), panel('body stack', el('p', {}, 'Claude Code may have changed how it keeps its sessions.', run?.command ? ' You can still open a copy of it there.' : ''),
    run?.command ? el('div', {className: 'row'}, el('button', {className: 'key pill', id: 'copy-command', onclick: () => copied(run.command)}, 'Copy the command to open a copy')) : null)]
  if (v.state !== 'there') return says(v.state === 'starting' ? 'It is starting' : 'Reading the session\u2026', el('p', {className: 'soft'}, v.state === 'starting' ? 'Its first steps show here soon.' : checking() ? 'Reading the queue\u2026' : ''))
  words(v.name, agent ? its?.role || 'A subagent' : 'Everything it wrote and ran')
  return [v.top, v.at, v.newer]
}

const open = () => shown && here.startsWith('#session/') && !document.hidden
// A task that paused goes on in the same session, so one that ended is asked for again once it runs.
const works = () => shown.live || ['', 'starting'].includes(shown.state) || running().some(t => t.session === shown.id)
setInterval(() => { if (open() && works() && Date.now() - shown.asked >= ASK - 500) shown.ask() }, 1000)
document.addEventListener('visibilitychange', () => { if (open() && works()) shown.ask() })
addEventListener('scroll', () => { if (open()) shown.seen() }, {passive: true})
