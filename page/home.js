// The overview: what runs, what needs you and what is next.
import {taskAt} from './address.js'
import {queue, trouble} from './data.js'
import {HOW_TO_ADD, ago, count, el, head, icon, label, link, panel, title} from './dom.js'
import {blank, meta, runningPanel, turn} from './queue.js'
import {roomPanel} from './room.js'
import {donePanel, quickPanel, rows} from './side.js'
import {tag} from './types.js'

const MOST = 3
const row = (t, first, last) => el('li', {}, link(`row-${t.id}`, taskAt(t.id), {className: 'line short'}, first, el('span', {className: 'grow name'}, el('b', {}, t.name), tag(t.type)), meta(t, last), icon('go')))
const more = (kind, text) => link(`more-${kind}`, '#queue', {'data-aim': kind}, text)
const all = (kind, n) => link(`open-${kind}`, '#queue', {'data-aim': kind}, n > MOST ? `All ${n}` : 'In the queue')

function needs(list) {
  return list.length ? panel('alert', head('Needs you', count(list.length), el('span', {className: 'push'}, all('needs', list.length))),
    el('ul', {className: 'lines'}, list.slice(0, MOST).map(n => row(n, label(n.kind), n.at ? ago(n.at) : '')))) : null
}

function next({next: list, paused, waiting, ready, ...rest}) {
  const others = [paused.length ? more('paused', `${paused.length} paused`) : null, waiting.length ? more('waiting', `${waiting.length} waiting`) : null, ready.length ? more('ready', `${ready.length} to spec or build`) : null].filter(Boolean)
  const empty = !others.length && !list.length && !Object.values(rest).flat().length
  return panel('', head('Next', count(list.length), el('span', {className: 'push'}, others, all('next', list.length))),
    list.length ? el('ol', {className: 'lines'}, list.slice(0, MOST).map((t, i) => row(t, el('span', {className: 'n'}, i + 1), turn(t, true))))
      : el('p', {className: 'body'}, 'Nothing is ready to run.', empty ? el('span', {className: 'soft'}, ` The queue is empty. ${HOW_TO_ADD}`) : null))
}

export function home() {
  const q = queue && rows(queue)
  return {main: [title('Overview', 'sr'), ...(q ? [runningPanel(q.running, true), needs(q.needs), next(q)] : trouble ? [] : [blank()])],
    side: [quickPanel(), roomPanel(), donePanel()]}
}
