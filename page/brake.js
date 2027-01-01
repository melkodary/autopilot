// The brake: how close each session is to it, and the last hour of each as a graph.
import {here} from './address.js'
import {brake, brakeFailed, brakeLines} from './data.js'
import {draw} from './deck.js'
import {clock, el, head, icon, link, panel, put, several, title} from './dom.js'
/** @import {Brake, Braking} from './server.js' */

const HOUR = 36e5, MINUTE = 6e4, ROOM = 6, NAMES = 6
// Rounded down, or a session that goes on would read as one that is stopped.
const dollars = v => `$${Math.floor(v)}`
const fine = v => v === null ? '\u2013' : `$${(Math.floor(v * 10) / 10).toFixed(1)}`

/** @param {Braking} s */
const isStopped = s => s.stopped !== null
/** @param {Braking} s */
const isClose = s => !isStopped(s) && s.used >= brake.close
/** @param {Braking} s */
const tone = s => isStopped(s) ? 'red' : isClose(s) ? 'amber' : 'blue'
/** @param {Braking} s */
const word = s => !isStopped(s) ? dollars(s.used) : s.used === null ? 'Stopped' : `Stopped at ${dollars(s.used)}`
const lately = () => brake.sessions.filter(s => s.lately)

// Full at the limit, where the red mark is. A stopped one is full whatever it used.
/** @param {Braking} s */
const bar = (s, thick = '') => el('div', {className: `meter brake ${thick} ${isStopped(s) ? 'hit' : isClose(s) ? 'near' : ''}`, ariaHidden: 'true'},
  el('i', {style: `width:${isStopped(s) ? 100 : Math.min(100, s.used / brake.limit * 100)}%`}), el('b'))
const name = (tag, s) => el(tag, {className: 'grow', title: s.name, dir: 'auto'}, s.name)

// Why your own sessions aren't protected, if they aren't.
const own = () => !brake.watching ? 'Your own sessions aren\u2019t watched, because autopilot isn\u2019t running.' : !brake.hook ? 'Your own sessions: you\u2019re only notified, because the hook is off.' : ''
const note = text => text ? el('p', {className: 'small soft'}, text) : null
const see = id => link(id, '#brake', {className: 'link'}, 'See the last hour')

// Beside the overview, the queue and the nights: one line, until a session is close.
export function brakePanel() {
  if (!brake) return null
  const all = lately(), loud = all.some(s => isStopped(s) || isClose(s)), shown = all.slice(0, 2), rest = all.length - shown.length
  return panel('', head('Brake', link('brake-open', '#brake', {className: 'push', ariaLabel: 'Open the brake, live'}, icon('go'))), el('div', {className: 'body stack'},
    loud ? [shown.map(s => el('div', {}, el('p', {className: 'braked'}, name('span', s), s.task === null ? el('span', {className: 'small soft'}, 'yours') : null, el('span', {className: `mono ${tone(s)}`}, word(s))), bar(s))),
      el('p', {className: 'small soft'}, `${rest ? `And ${rest} quieter. ` : ''}Stops a session at ${dollars(brake.limit)} in 10 min. `, see('brake-see'))]
      : el('p', {}, el('span', {className: 'dot green'}), `\u2002Nothing is close to ${dollars(brake.limit)} in 10 min`),
    note(own())))
}

let every = false  // whether "Room to run" lists all of them
// In "Room to run": what the brake does, and a bar for each session.
export function brakeBars() {
  if (!brake) return null
  const all = lately(), [chip, says] = all.some(isStopped) ? ['red', 'Stopped a session'] : all.some(isClose) ? ['amber', 'One is close'] : ['green', 'Nothing is close']
  return panel('', el('div', {className: 'lead stack'}, el('div', {className: 'row'}, el('h2', {className: 'grow'}, 'Brake'), el('span', {className: `chip ${chip}`}, says)),
    el('p', {className: 'soft'}, `Stops a session that uses ${dollars(brake.limit)} of tokens within 10 minutes, at API prices and with its subagents. It is for a runaway, and looks at each session alone.`),
    el('div', {}, link('brake-hour', '#brake', {className: 'key'}, 'See the last hour', icon('go')))),
  all.length ? el('ul', {className: 'brakes'}, all.slice(0, every ? all.length : ROOM).map(s => el('li', {},
    el('p', {className: 'braked'}, name('b', s), el('span', {className: 'small soft'}, [s.task === null ? 'Your session' : 'Task', s.agents ? several(s.agents, 'subagent') : ''].filter(Boolean).join(' \u00b7 ')),
      el('span', {className: `mono ${tone(s)}`}, isStopped(s) ? word(s) : `${word(s)} of ${dollars(brake.limit)}`)),
    bar(s, 'thick')))) : el('p', {className: 'foot-note soft'}, 'No session used anything in the last 10 minutes.'),
  all.length > ROOM ? el('p', {className: 'foot-note'}, el('button', {className: 'link', id: 'brake-all', ariaExpanded: String(every), onclick: () => { every = !every; draw() }}, every ? 'Show fewer' : `Show ${all.length - ROOM} quieter`)) : null)
}

// What becomes of a session that is stopped.
export function brakeDoes() {
  if (!brake) return null
  return panel('', head('When the brake stops a session'), el('div', {className: 'body'}, el('dl', {},
    el('dt', {}, 'A task'), el('dd', {}, 'Is ended, and waits until you try it again. Its commits stay.'),
    el('dt', {}, 'Yours'), el('dd', {}, !brake.watching ? own() : !brake.hook ? ['You\u2019re only notified. To have it stopped, switch the hook on:', el('span', {className: 'mono under'}, 'python3 autopilot.py hook on')] : 'Ends at its next step, and waits until you let it go on.'))))
}

// On a running task that is close. Else nothing.
/** @param {{session?: string}} [run] */
export function brakeMeter(run) {
  const s = run?.session && brake?.sessions.find(s => s.session === run.session)
  if (!s || !isClose(s)) return null
  return el('div', {className: 'ruled'}, el('p', {className: 'braked'}, el('b', {className: 'grow'}, 'Close to the brake'), el('span', {className: 'mono amber'}, `${dollars(s.used)} of ${dollars(brake.limit)}`)), bar(s),
    el('p', {className: 'small soft', style: 'margin-top:8px'}, `Used in the last 10 minutes${s.agents ? `, with ${several(s.agents, 'subagent')}` : ''}. At ${dollars(brake.limit)} it is stopped and waits for you. Its commits stay. `, see('brake-meter-see')))
}

// The Brake screen. What was chosen and pointed at holds until it is left.
let chosen = null, pointed = null  // the session in colour, and the time that is pointed at
let names = false  // whether all the names show
let shown = null

// What a session had used at this time: what the last point at or before it says.
function valueAt(points, time) {
  let value = null
  for (const [ms, v] of points) {
    if (ms > time) break
    value = v
  }
  return value
}
// The sessions that have a line, and the one in colour.
const lined = () => brake.sessions.filter(s => s.points?.length)
const coloured = all => all.find(s => s.session === chosen) || all[0]

// A step between round numbers, for about `most` lines up to `top`.
export function step(top, most) {
  const rough = top / most, ten = 10 ** Math.floor(Math.log10(rough))
  return ten * [1, 2, 5, 10].find(n => n * ten >= rough)
}

// Only numbers and fixed words go into these, and names only as attributes and text.
export function shape(tag, props, text) {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [k, v] of Object.entries(props)) e.setAttribute(k, v)
  if (text !== undefined) e.textContent = text
  return e
}

// One panel for as long as the page lives, so that the focus, the open table and the graph stay through each drawing.
class Screen {
  wide = 0

  constructor() {
    this.said = el('div', {className: 'body stack'})
    this.svg = shape('svg', {id: 'plot', tabindex: '0', role: 'img'})
    this.tip = el('div', {className: 'tip', ariaLive: 'polite', hidden: true})
    this.box = el('div', {className: 'graph'}, this.svg, this.tip)
    this.keys = el('div', {className: 'keys', role: 'group', ariaLabel: 'Which session is in colour'})
    this.scroll = el('div', {className: 'wide', id: 'brake-rows', tabIndex: 0, role: 'group', ariaLabel: 'The last hour as a table'})
    this.table = el('details', {className: 'part'}, el('summary', {className: 'fold', id: 'brake-table'}, el('h2', {}, 'The last hour as a table'), icon('fold')), this.scroll)
    this.at = panel('', head('The last hour', el('span', {className: 'push soft'}, 'Live')), this.said, this.box, this.keys, this.table)
    this.svg.addEventListener('pointermove', e => this.point(e))
    this.svg.addEventListener('pointerdown', e => this.point(e))
    this.svg.addEventListener('pointerleave', () => { if (document.activeElement !== this.svg) this.end() })
    this.svg.addEventListener('blur', e => { if (/** @type {FocusEvent} */ (e).relatedTarget) this.end() })
    this.svg.addEventListener('keydown', e => this.key(/** @type {KeyboardEvent} */ (e)))
    new ResizeObserver(() => { if (brake && this.box.clientWidth && this.box.clientWidth !== this.wide) this.paint() }).observe(this.box)
  }

  end() {
    if (pointed === null) return
    pointed = null
    this.paint()
  }

  point(e) {
    const r = this.svg.getBoundingClientRect(), share = (e.clientX - r.left - this.left) / (r.width - this.left - 10)
    pointed = brake.at - HOUR + Math.max(0, Math.min(1, share)) * HOUR
    this.paint()
  }

  // Left and right move by a minute. Escape ends the pointing first, and only the next one goes up.
  key(e) {
    const by = {ArrowLeft: -MINUTE, ArrowRight: MINUTE}[e.key]
    if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || !(by || e.key === 'Escape' && pointed !== null)) return
    e.preventDefault()
    if (!by) return this.end()
    pointed = Math.max(brake.at - HOUR, Math.min(brake.at, (pointed ?? brake.at) + by))
    this.paint()
  }

  update() {
    const all = lined(), s = coloured(all), stopped = isStopped(s)
    const from = s.helped !== null && s.used >= 1 ? s.agents && s.helped > s.used / 2 ? `Most of it came from its ${several(s.agents, 'subagent')}: ${dollars(s.helped)} of the ${dollars(s.used)}` : 'Most of it came from the session itself' : ''
    put(this.said, el('div', {className: 'row'}, name('h2', s), el('span', {className: `chip ${stopped ? 'red' : isClose(s) ? 'amber' : 'green'}`}, stopped ? 'Stopped' : isClose(s) ? 'Close' : 'Not close')),
      el('p', {className: 'row', style: 'align-items:baseline'}, s.used === null ? null : el('span', {className: 'percent'}, dollars(s.used)),
        el('span', {className: 'soft'}, !stopped ? `of ${dollars(brake.limit)} in the last 10 minutes` : `${s.used === null ? 'It' : 'in 10 minutes, when it'} was stopped at ${clock(s.stopped)}`)),
      from ? el('p', {}, from) : null,
      el('p', {className: 'small soft'}, 'A line shows what a session used in the 10 minutes before each moment, at API prices. It falls again once that is more than 10 minutes ago.'))
    // The first six, and the one in colour wherever it is.
    const some = names ? all : all.filter((x, i) => i < NAMES || x === s)
    put(this.keys, some.map(x => el('button', {type: 'button', id: `of-${x.session}`, ariaPressed: String(x === s), onclick: () => { chosen = x.session; draw() }},
      el('i'), el('span', {dir: 'auto'}, x.name), el('span', {className: `mono ${tone(x)}`}, isStopped(x) ? 'Stopped' : dollars(x.used)))),
    all.length > NAMES ? el('button', {type: 'button', id: 'quieter', ariaExpanded: String(names), onclick: () => { names = !names; draw() }}, names ? 'Show fewer' : `${all.length - some.length} quieter`) : null)
    const times = [0, 1, 2, 3, 4, 5, 6].map(i => brake.at - HOUR + i * 10 * MINUTE)
    put(this.scroll, el('table', {}, el('thead', {}, el('tr', {}, el('th', {scope: 'col'}, 'Time'), all.map(x => el('th', {scope: 'col'}, el('span', {className: 'clamp', title: x.name, dir: 'auto'}, x.name))))),
      el('tbody', {}, times.map(t => el('tr', {}, el('td', {}, clock(t)), all.map(x => el('td', {}, fine(valueAt(x.points, t)))))))))
    queueMicrotask(() => this.paint())  // its width is known once it is on the page
  }

  paint() {
    const wide = this.box.clientWidth - 40, all = brake && brakeLines ? lined() : []
    if (wide <= 0 || !all.length) return
    this.wide = this.box.clientWidth
    const on = coloured(all), to = brake.at, from = to - HOUR, high = wide < 500 ? 240 : 300, top = 22, low = high - 26, right = 10
    const values = all.flatMap(s => [...s.points.map(p => p[1] || 0), ...s.stops.map(p => p[1])])
    const most = Math.max(brake.limit * 1.2, ...values.map(v => v * 1.08)), each = step(most, 5)
    const left = this.left = 16 + 7.3 * `$${Math.floor(most)}`.length
    const x = ms => +(left + (ms - from) / HOUR * (wide - left - right)).toFixed(1), y = v => +(low - v / most * (low - top)).toFixed(1)
    const label = (at, up, text, more = {}) => shape('text', {x: at, y: up, ...more}, text)
    const across = (v, className) => shape('path', {class: className, d: `M${left} ${y(v)}H${wide - right}`})
    const drawn = []
    for (let i = 0; i * each <= most; i++) {
      const v = +(i * each).toFixed(6)
      if (Math.abs(y(v) - y(brake.limit)) > 14) drawn.push(across(v, 'grid'), label(left - 8, y(v) + 4, `$${v}`, {'text-anchor': 'end'}))
    }
    const notified = !brake.hook && on.task === null
    drawn.push(across(brake.limit, 'limit'), label(left - 8, y(brake.limit) + 4, dollars(brake.limit), {'text-anchor': 'end'}), label(left + 4, y(brake.limit) - 8, `Here ${notified ? 'you\u2019re notified' : 'it\u2019s stopped'}`, {class: 'limit-is'}))
    const quarter = 15 * MINUTE
    for (let t = Math.ceil(from / quarter) * quarter; t < to; t += quarter) if (x(t) > left + 16 && x(t) < wide - right - 48) drawn.push(label(x(t), high - 6, clock(t), {'text-anchor': 'middle'}))
    drawn.push(label(wide - right, high - 6, 'now', {'text-anchor': 'end'}))
    // The one in colour last, so that it lies on top.
    for (const s of [...all.filter(s => s !== on), on]) {
      const own = s === on ? ' on' : '', first = valueAt(s.points, from)
      let d = first === null ? '' : `M${x(from)} ${y(first)}`, open = first !== null, last = first
      for (const [ms, v] of s.points) {
        if (ms <= from || ms > to) continue
        if (v === null) d += open ? `H${x(ms)}` : ''
        else d += open ? `H${x(ms)}V${y(v)}` : `M${x(ms)} ${y(v)}`
        open = v !== null
        last = v
      }
      if (open) d += `H${x(to)}`
      if (d) drawn.push(shape('path', {class: `run${own}`, d}))
      if (open) drawn.push(shape('circle', {class: `end${own}`, cx: x(to), cy: y(last), r: 5}))
      for (const [ms, v] of s.stops) if (ms >= from) drawn.push(shape('path', {class: 'cut', d: `M${x(ms) - 5} ${y(v) - 5}l10 10M${x(ms) + 5} ${y(v) - 5}l-10 10`}))
    }
    const at = pointed === null ? null : Math.max(from, Math.min(to, pointed))
    if (at !== null) drawn.push(shape('path', {class: 'hair', d: `M${x(at)} ${top}V${low}`}))
    this.svg.setAttribute('viewBox', `0 0 ${wide} ${high}`)
    this.svg.setAttribute('aria-label', `What each session used in the 10 minutes before each moment of the last hour. ${on.name} is ${isStopped(on) ? 'stopped' : `at ${dollars(on.used)} of ${dollars(brake.limit)}`}. The arrow keys move through it.`)
    this.svg.replaceChildren(...drawn)
    this.tip.hidden = at === null
    if (at === null) return
    this.tip.style.left = `${20 + Math.max(0, Math.min(x(at) + (x(at) > wide / 2 ? -202 : 12), wide - 190))}px`
    put(this.tip, el('p', {className: 'soft'}, clock(at)), all.map(s => el('p', {className: s === on ? 'on' : ''}, el('span', {className: 'one-line'}, s.name), el('span', {className: 'mono'}, fine(valueAt(s.points, at))))))
  }
}

function shownScreen() {
  if (!brake) return el('p', {}, brakeFailed ? 'This can\u2019t be read now. It is tried again by itself.' : 'Reading the brake\u2026')
  if (!brakeLines) return el('p', {className: 'soft'}, 'Reading the last hour\u2026')
  if (!lined().length) return el('p', {}, `No ${brake.watching ? 'session' : 'task'} used anything in the last hour.`)
  shown ??= new Screen()
  shown.update()
  return shown.at
}
export const brakeScreen = () => [title('Brake'), shownScreen()]

addEventListener('hashchange', () => {
  if (here === '#brake') return
  chosen = pointed = null
  every = here === '#room' && every
  names = false
  if (shown) shown.table.open = false
})
