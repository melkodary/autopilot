// The overview: what runs, what needs you and what is next.
import {brakePanel} from './brake.js'
import {queue, trouble} from './data.js'
import {HOW_TO_ADD, ago, count, el, head, icon, label, link, panel, several, title} from './dom.js'
import {lateOnes} from './ideas.js'
import {grip} from './move.js'
import {quickPanel} from './quick.js'
import {blank, runningPanel, turn, underNeed} from './queue.js'
import {roomPanel} from './room.js'
import {donePanel, rows} from './side.js'
import {needRows} from './stack.js'
import {row} from './unfold.js'

export const MOST = 3
const more = (kind, text) => link(`more-${kind}`, '#queue', {'data-aim': kind}, text)
const all = (kind, n) => link(`open-${kind}`, '#queue', {'data-aim': kind}, n > MOST ? `All ${n}` : 'In the queue')

// One line for the ideas that have waited long.
function old() {
  const n = lateOnes()
  return n ? link('late-ideas', '#ideas', {className: 'line'}, el('span', {className: 'grow soft'}, `${several(n, 'idea')} ${n === 1 ? 'has' : 'have'} waited more than a week to be built`), 'See the ideas', icon('go')) : null
}

function needs(list) {
  const ideas = old()
  if (!list.length) return ideas && panel('', ideas)
  return panel('alert', head('Needs you', count(list.length), el('span', {className: 'push'}, all('needs', list.length))),
    el('ul', {className: 'lines short'}, needRows(list, n => row('needs', n, {first: label(n.kind), under: n.on ? underNeed(n) : null, last: n.at ? ago(n.at) : ''}), {most: MOST}), ideas ? el('li', {}, ideas) : null))
}

function next({next: list, paused, waiting, ready, ...rest}) {
  const others = [paused.length ? more('paused', `${paused.length} paused`) : null, waiting.length ? more('waiting', `${waiting.length} waiting`) : null, ready.length ? more('ready', `${ready.length} to spec or build`) : null].filter(Boolean)
  const empty = !others.length && !list.length && !Object.values(rest).flat().length
  return panel('', head('Next', count(list.length), el('span', {className: 'push'}, others, all('next', list.length))),
    list.length ? el('ol', {className: 'lines short', id: 'tonight'}, list.slice(0, MOST).map((t, i) => row('next', t, {first: el('span', {className: 'n'}, i + 1), last: turn(t, true), grip: grip(t)})))
      : el('p', {className: 'body'}, 'Nothing is ready to run.', empty ? el('span', {className: 'soft'}, ` The queue is empty. ${HOW_TO_ADD}`) : null))
}

export function home() {
  const q = queue && rows(queue)
  return {main: [title('Overview', 'sr'), ...(q ? [runningPanel(q.running, true), needs(q.needs), next(q)] : trouble ? [] : [blank()])],
    side: [quickPanel(), roomPanel(), brakePanel(), donePanel()]}
}
