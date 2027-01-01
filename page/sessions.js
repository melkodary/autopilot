// The sessions of Claude Code that are open in your repos, as autopilot last saw them.
import {nightAt, taskAt} from './address.js'
import {checking, nights, queue, sessions, sessionsOld} from './data.js'
import {age, clock, count, date, el, head, link, panel, several, title} from './dom.js'
import {roomPanel} from './room.js'
import {find} from './side.js'
/** @import {OpenSession} from './server.js' */

const TONE = {Working: 'green live', 'Waits for you': 'amber', Idle: 'soft', Open: 'soft'}

// Where its task is: in the queue, else its latest run in the nights. Nothing if it is in neither.
function whereIs(task) {
  if (find(task) || find(queue?.inside?.[task])) return taskAt(task)
  for (const night of nights || []) {
    const n = night.tasks.findLastIndex(t => t.task === task || t.tasks_of?.includes(task))
    if (n >= 0) return nightAt(night, n + 1)
  }
  return !queue || checking() ? taskAt(task) : null
}

/** @param {OpenSession} s */
function whose(s) {
  if (!s.task) return el('span', {className: 'chip soft'}, 'Yours')
  const to = whereIs(s.task)
  return to ? link(`task-of-${s.id}`, to, {className: 'chip green'}, 'Autopilot task') : el('span', {className: 'chip green'}, 'Autopilot task')
}

/** @param {OpenSession} s */
const row = (s, old) => el('li', {className: 'line open-session'}, old ? null : el('span', {className: `kind ${TONE[s.state]}`}, s.state),
  el('span', {className: 'grow'}, el('b', {className: s.name ? '' : 'mono', dir: 'auto'}, s.name || s.id || `A session in ${s.folder}`)),
  el('span', {className: 'meta'}, el('span', {className: 'mono repo'}, s.repo), el('span', {className: 'mono last'}, old || !s.since ? '' : `open ${age(s.since)}`)),
  el('span', {className: 'whose'}, whose(s)))

// Why the list is old, and from when it is.
function notice({at, failed, watching}) {
  const today = at && date(at) === date(Date.now()), why = !watching ? 'Autopilot isn\u2019t running, so this list isn\u2019t kept up to date.'
    : failed ? `Claude Code\u2019s list of sessions can\u2019t be read now: \u201c${failed}\u201d.` : ''
  const text = at ? [why, `This is how it was ${today ? '' : `on ${date(at)} `}at ${clock(at)}.`] : ['The sessions haven\u2019t been read yet.', why]
  return el('div', {className: `notice ${watching && failed ? 'bad' : ''}`, role: 'status'}, el('span', {className: 'grow'}, text.filter(Boolean).join(' ')))
}

function list({sessions: all, others, unread}, old) {
  return panel('', head('Open sessions', count(all.length)),
    all.length ? el('ul', {className: 'lines'}, all.map(s => row(s, old))) : el('p', {className: 'body'}, `No session ${old ? 'was' : 'is'} open in your repos.`),
    el('p', {className: 'foot-note small soft'}, [others ? `${several(others, 'other is', 'others are')} open outside your repos.` : '', unread ? `${several(unread, 'session')} couldn\u2019t be read.` : '',
      'Only open sessions are listed. One that you close goes from this list.'].filter(Boolean).join(' ')))
}

export function sessionsScreen() {
  const old = sessionsOld()
  return {trail: [['Sessions', '#sessions']], side: [roomPanel()], main: [title('Sessions'),
    sessions ? [old ? notice(sessions) : null, sessions.at ? list(sessions, old) : null] : panel('body', el('p', {className: 'soft'}, 'Reading the sessions\u2026'))]}
}
