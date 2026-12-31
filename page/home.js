// The home screen: everything briefly.
import {nightAt, taskAt} from './address.js'
import {nights, queue, trouble} from './data.js'
import {COLOUR, el, head, link, panel, title} from './dom.js'
import {bar, sums, span} from './nights.js'
import {blank, runningPanel} from './queue.js'
import {roomPanel} from './room.js'
import {doneTile, nightName, nightsList, rows} from './side.js'

const MOST = 3
const row = (t, ...first) => el('li', {}, link(`row-${t.id}`, taskAt(t.id), {className: 'line'}, ...first, el('span', {className: 'grow'}, t.name)))
const count = (n, tone = '') => el('span', {className: `count ${tone}`}, n)
const more = (kind, text) => link(`more-${kind}`, '#queue', {'data-aim': kind}, text)

function needs(list) {
  return list.length ? panel('alert', head('open-needs', '#queue', 'Needs you', {'data-aim': 'needs'}, count(list.length, 'amber')),
    el('ul', {className: 'lines'}, list.slice(0, MOST).map(n => row(n, el('span', {className: 'kind', style: `color:var(${COLOUR[n.kind]})`}, n.kind)))),
    list.length > MOST ? el('p', {className: 'more'}, more('needs', `${list.length - MOST} more`)) : null) : null
}

function next({next: list, paused, waiting, ...rest}, wide) {
  const others = [list.length > MOST ? more('next', `${list.length - MOST} more`) : null, paused.length ? more('paused', `${paused.length} paused`) : null, waiting.length ? more('waiting', `${waiting.length} waiting`) : null].filter(Boolean)
  const empty = !others.length && !list.length && !Object.values(rest).flat().length
  return panel(wide ? 'wide' : '', head('open-next', '#queue', 'Next', {'data-aim': 'next'}, count(list.length)),
    list.length ? el('ol', {className: 'lines'}, list.slice(0, MOST).map((t, i) => row(t, el('span', {className: 'n'}, i + 1))))
      : el('p', {className: 'body'}, 'Nothing is ready to run.', empty ? el('span', {className: 'soft'}, ' The queue is empty. Add a task, or say \u201cqueue it\u201d about an idea or a spec in any of your repos.') : null),
    others.length ? el('p', {className: 'more'}, others) : null)
}

function lastNight() {
  const night = nights?.[0]
  if (!nights) return null
  return panel('wide', head('open-night', night ? nightAt(night) : '#nights', night ? nightName(night) : 'Last night', {}, night?.tasks.length ? el('span', {className: 'mono small soft'}, span(night)) : null),
    el('div', {className: 'body stack'}, el('p', {className: 'big'}, night ? night.headline : 'No nights yet'),
      night?.tasks.length ? [bar(night), el('p', {className: 'small soft'}, sums(night))] : null))
}

export function home() {
  const q = queue && rows(queue)
  return {main: [title('Everything in brief', 'sr'), ...(q ? [runningPanel(), needs(q.needs), next(q, !q.needs.length)] : trouble ? [] : [blank()]), lastNight()],
    side: [roomPanel(), nightsList(), doneTile()]}
}
