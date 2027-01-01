// Statistics: the brake in the last 30 days, as a dot for each session and a list of those that were stopped or came closest.
import {taskAt} from './address.js'
import {shape, step} from './brake.js'
import {stats, statsFailed} from './data.js'
import {el, icon, link, panel, put, several, title} from './dom.js'
import {find, member} from './side.js'
/** @import {Past} from './server.js' */

const DAY = 864e5, CLOSEST = 3
// Rounded down, as everywhere else. Only "never used more than" is rounded up, or it would not be true.
const dollars = v => v === null ? '\u2013' : `$${Math.floor(v)}`
const fine = v => `$${(Math.floor(v * 10) / 10).toFixed(1)}`
const day = ms => new Date(ms).toLocaleDateString('en-GB', {day: 'numeric', month: 'short'})

function says() {
  const all = stats.sessions, n = all.filter(s => s.stopped).length
  return [el('span', {className: 'percent'}, n), el('span', {className: 'soft'}, `of ${several(all.length, 'session')} ${n === 1 ? 'was' : 'were'} stopped.`,
    stats.under === null ? '' : ` Nine in ten never used more than $${Math.ceil(stats.under)} in any 10 minutes.`)]
}

/** @param {Past} s */
function row(s) {
  const over = !s.stopped && s.used >= stats.limit  // it went over and wasn't stopped
  const kids = [el('span', {className: `kind ${s.stopped ? 'red' : over ? 'amber' : 'soft'}`}, s.stopped ? 'Stopped' : over ? 'Over' : 'Close'),
    el('span', {className: 'grow'}, el('b', {dir: 'auto'}, s.name), el('span', {className: 'under small soft'}, [s.task === null ? 'Your session' : 'Task', s.agents ? several(s.agents, 'subagent') : '', s.then].filter(Boolean).join(' \u00b7 '))),
    el('span', {className: 'mono'}, dollars(s.used)), el('span', {className: 'mono soft'}, day(s.at))]
  const there = s.task !== null && (find(s.task) || member(s.task))
  return el('li', {}, there ? link(`past-${s.session}`, taskAt(s.task), {className: 'line'}, ...kids, icon('go')) : el('div', {className: 'line'}, ...kids))
}

// One panel for as long as the page lives, so that the focus and what is pointed at stay through each drawing.
class Screen {
  wide = 0
  picked = null  // the session that is pointed at
  dots = []  // where each is drawn: {s, x, y}, the oldest first

  constructor() {
    this.said = el('div', {className: 'body stack'})
    this.svg = shape('svg', {id: 'past', tabindex: '0', role: 'img'})
    this.tip = el('div', {className: 'tip', ariaLive: 'polite', hidden: true})
    this.box = el('div', {className: 'graph'}, this.svg, this.tip)
    this.list = el('ul', {className: 'lines'})
    this.at = panel('', el('div', {className: 'head'}, el('h2', {}, 'The brake in the last 30 days'), link('stats-live', '#brake', {className: 'push'}, 'See it live')), this.said, this.box, this.list)
    this.svg.addEventListener('pointermove', e => this.point(e))
    this.svg.addEventListener('pointerdown', e => this.point(e))
    this.svg.addEventListener('pointerleave', () => { if (document.activeElement !== this.svg) this.pick(null) })
    this.svg.addEventListener('blur', () => this.pick(null))
    this.svg.addEventListener('keydown', e => this.key(/** @type {KeyboardEvent} */ (e)))
    new ResizeObserver(() => { if (stats && this.box.clientWidth && this.box.clientWidth !== this.wide) this.paint() }).observe(this.box)
  }

  pick(session) {
    if (this.picked === session) return
    this.picked = session
    this.paint()
  }

  // The nearest dot, if one is near.
  point(e) {
    const r = this.svg.getBoundingClientRect(), far = d => Math.hypot(d.x - (e.clientX - r.left), d.y - (e.clientY - r.top))
    const near = this.dots.reduce((best, d) => !best || far(d) < far(best) ? d : best, null)
    this.pick(near && far(near) < 24 ? near.s.session : null)
  }

  // Left and right go from one dot to the next. Escape ends the pointing first, and only the next one goes up.
  key(e) {
    const by = {ArrowLeft: -1, ArrowRight: 1}[e.key]
    if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || !(by || e.key === 'Escape' && this.picked !== null)) return
    e.preventDefault()
    if (!by) return this.pick(null)
    const n = this.dots.findIndex(d => d.s.session === this.picked), all = this.dots.length
    if (all) this.pick(this.dots[n < 0 ? by < 0 ? all - 1 : 0 : Math.max(0, Math.min(all - 1, n + by))].s.session)
  }

  update() {
    const all = stats.sessions, stopped = all.filter(s => s.stopped)
    const closest = all.filter(s => !s.stopped).slice(0, CLOSEST)
    put(this.said, el('p', {className: 'row', style: 'align-items:baseline'}, says()),
      el('p', {className: 'row small soft'}, el('span', {}, el('span', {className: 'dot blue'}), '\u2002The most a session used in any 10 minutes'), el('span', {}, el('b', {className: 'red'}, '\u2715'), '\u2002Stopped')))
    put(this.list, [...stopped, ...closest].map(row))
    queueMicrotask(() => this.paint())  // its width is known once it is on the page
  }

  paint() {
    const wide = this.box.clientWidth - 40
    if (wide <= 0 || !stats) return
    this.wide = this.box.clientWidth
    const drawn = [], high = 240, top = 14, low = high - 26, right = 10, from = stats.at - stats.days * DAY
    const shown = stats.sessions.filter(s => s.used !== null).sort((a, b) => a.at - b.at)
    const most = Math.max(stats.limit * 1.2, ...shown.map(s => s.used * 1.08)), each = step(most, 4)
    const left = 16 + 7.3 * `$${Math.floor(most)}`.length
    const x = ms => +(left + Math.max(0, ms - from) / (stats.days * DAY) * (wide - left - right)).toFixed(1), y = v => +(low - v / most * (low - top)).toFixed(1)
    const label = (at, up, text, more = {}) => shape('text', {x: at, y: up, ...more}, text)
    const across = (v, className) => shape('path', {class: className, d: `M${left} ${y(v)}H${wide - right}`})
    for (let i = 0; i * each <= most; i++) {
      const v = +(i * each).toFixed(6)
      if (Math.abs(y(v) - y(stats.limit)) > 14) drawn.push(across(v, 'grid'), label(left - 8, y(v) + 4, `$${v}`, {'text-anchor': 'end'}))
    }
    drawn.push(across(stats.limit, 'limit'), label(left - 8, y(stats.limit) + 4, dollars(stats.limit), {'text-anchor': 'end'}), label(left + 4, y(stats.limit) - 8, 'The limit', {class: 'limit-is'}))
    for (const ago of wide < 460 ? [30, 15] : [30, 22, 15, 7]) drawn.push(label(x(stats.at - ago * DAY), high - 6, day(stats.at - ago * DAY), {'text-anchor': ago === 30 ? 'start' : 'middle'}))
    drawn.push(label(wide - right, high - 6, 'today', {'text-anchor': 'end'}))
    this.dots = shown.map(s => ({s, x: x(s.at), y: y(s.used)}))
    // The crosses last, so that they lie on top.
    for (const d of [...this.dots].sort((a, b) => Number(a.s.stopped) - Number(b.s.stopped))) {
      drawn.push(d.s.stopped ? shape('path', {class: 'cut', d: `M${d.x - 5} ${d.y - 5}l10 10M${d.x + 5} ${d.y - 5}l-10 10`}) : shape('circle', {class: 'spot', cx: d.x, cy: d.y, r: 4}))
    }
    const on = this.dots.find(d => d.s.session === this.picked)
    if (on) drawn.push(shape('circle', {class: 'picked', cx: on.x, cy: on.y, r: 8}))
    this.svg.setAttribute('viewBox', `0 0 ${wide} ${high}`)
    this.svg.setAttribute('aria-label', `The most each of ${several(shown.length, 'session')} used in any 10 minutes, by day. The arrow keys go from one to the next. Those that were stopped, and those that came closest, are in the list below.`)
    this.svg.replaceChildren(...drawn)
    this.tip.hidden = !on
    if (!on) return
    this.tip.style.left = `${20 + Math.max(0, Math.min(on.x + (on.x > wide / 2 ? -202 : 14), wide - 190))}px`
    this.tip.style.top = `${Math.max(0, on.y - 30)}px`
    put(this.tip, el('p', {className: 'soft'}, `${day(on.s.at)}${on.s.stopped ? ' \u00b7 stopped' : ''}`), el('p', {className: 'on'}, el('span', {className: 'one-line'}, on.s.name), el('span', {className: 'mono'}, fine(on.s.used))))
  }
}

let shown = null
function past() {
  if (!stats?.sessions.length) {
    if (statsFailed || stats?.failed) return el('p', {}, 'This can\u2019t be read now. It is tried again by itself.')
    if (!stats || stats.reading) return el('p', {className: 'soft'}, 'Reading the last 30 days. This takes a moment.')
    return el('p', {}, 'No session used anything in the last 30 days.')
  }
  shown ??= new Screen()
  shown.update()
  return shown.at
}
export const statsScreen = () => [title('Statistics'), past()]

// Below what the Brake screen has at its side.
export const toStats = () => panel('', link('stats-open', '#stats', {className: 'line soft'}, el('span', {className: 'grow'}, 'The last 30 days, in the statistics'), icon('go')))

addEventListener('hashchange', () => { if (shown && location.hash !== '#stats') shown.picked = null })
