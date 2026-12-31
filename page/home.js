// The home screen: everything briefly.
import {taskAt} from './address.js'
import {queue, trouble} from './data.js'
import {COLOUR, el, head, link, panel, title} from './dom.js'
import {blank, runningPanel} from './queue.js'
import {roomPanel} from './room.js'
import {doneTile, nightsList, rows} from './side.js'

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

export function home() {
  const q = queue && rows(queue)
  return {main: [title('Everything in brief', 'sr'), ...(q ? [runningPanel(), needs(q.needs), next(q, !q.needs.length)] : trouble ? [] : [blank()])],
    side: [roomPanel(), nightsList(), doneTile()]}
}
