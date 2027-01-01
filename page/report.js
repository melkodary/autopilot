// What a worker reported, the same for a night and for the queue.
import {sessionAt} from './address.js'
import {progress} from './decisions.js'
import {draw} from './deck.js'
import {clock, count, date, el, head, icon, keep, outside, panel, link, put, say, several} from './dom.js'
import {offered} from './onward.js'
import {typeName} from './types.js'
/** @import {Task} from './server.js' */

export const facts = list => el('dl', {}, list.filter(f => f[1]).map(([k, v]) => [el('dt', {}, k), el('dd', {}, v)]))

// A line with an icon, a title and a note, which opens to show the rest: a task of a group, or one of several runs.
const folds = {}  // the ones opened or closed by hand, which stay so when the page draws itself again
export function fold(t, what, title, note, inside) {
  const key = `${t.id ?? t.from} ${t.name} ${what}`
  return el('details', {className: 'part', open: folds[key] ?? false, ontoggle: e => { folds[key] = e.currentTarget.open }},
    el('summary', {className: 'fold', id: `part-${what}-${t.id ?? t.from}`}, icon('go', 'turn'), icon(what), el('h2', {}, title), el('small', {}, note)), inside)
}

// One part of the report, which is a tab. One with nothing in it has none.
export const part = (what, name, count, inside) => inside.length ? {what, name, count, inside: inside[0].tagName === 'LI' ? el('ul', {}, inside) : inside} : null

export const point = (what, colour, text, more, word) => el('li', {}, icon(what, colour),
  el('div', {}, word ? el('em', {className: colour}, `${word}: `) : null, text, more ? el('small', {}, more) : null))

const RESULTS = {failed: ['red', 'Failed'], 'not run': ['amber', 'Not run'], passed: ['green', ''], '': ['soft', '']}

/** @param {Task} t */
function checks(t) {
  const list = t.checks, order = Object.keys(RESULTS), counts = order.slice(0, 3).map(r => [list.filter(c => c.result === r).length, r]).filter(c => c[0])
  const bad = counts.filter(([, r]) => r !== 'passed')
  return part('checks', 'Checks', bad.length ? bad.map(([n, r], i) => [i ? ', ' : '', el('span', {className: RESULTS[r][0]}, `${n} ${r}`)]) : list.length,
    [...list].sort((a, b) => order.indexOf(a.result) - order.indexOf(b.result)).map(c => {
      const line = point(c.result || 'dot', RESULTS[c.result][0], c.what, c.note, RESULTS[c.result][1])
      if (c.result === 'passed') line.lastChild.append(el('span', {className: 'sr'}, ' (passed)'))
      return line
    }))
}

// A finished task has a card for each decision, and the way to them is above the list.
/** @param {Task} t */
function decisions(t) {
  const list = t.decisions.map(d => point('dot', 'soft', d.what, [d.why, el('span', {style: 'display:block'}, `If you disagree${d.size ? `, a ${d.size} change` : ''}: ${d.if_you_disagree}`)])), far = t.cards && progress(t)
  return part('decisions', 'Decisions', list.length, !list.length ? [] : [el('p', {className: 'soft'}, 'What it decided without you.'),
    far ? el('div', {className: 'row'}, el('span', {className: 'grow small soft'}, far.text), link('decide', far.to, {className: 'key'}, far.label, icon('go'))) : null, el('ul', {}, list)].filter(Boolean))
}

// A section for each task of a group, which unfolds.
const WORDS = {Done: 'green', Question: 'amber', 'Partly done': 'soft', 'Back in line': 'soft'}
/** @param {Task} t */
const commit = (t, sha) => t.pr ? outside(`commit-${sha}`, `${t.pr}/commits/${sha}`, 'link mono', sha.slice(0, 7)) : el('span', {className: 'mono'}, sha.slice(0, 7))
/** @param {Task} t */
function tasks(t) {
  const list = t.sections || []
  return part('tasks', 'Tasks', list.length, list.map(s => fold({...t, id: `${t.id ?? t.from}-${s.id}`, name: s.name}, 'dot', s.name, [typeName(s.type) ? el('span', {className: 'soft'}, `${typeName(s.type)} \u00b7 `) : null, el('span', {className: WORDS[s.word] || 'red'}, s.word)], [
    s.built ? el('p', {}, s.built) : null,
    s.unmarked ? el('p', {className: 'small amber'}, 'It says it is done, but no commit on the branch is marked as this task\u2019s.') : null,
    s.ask ? el('p', {}, el('b', {className: 'amber'}, 'It asks: '), s.ask) : null,
    s.changes.length ? el('ul', {}, s.changes.map(c => point('dot', 'soft', c))) : null,
    s.branch ? el('p', {className: 'small soft'}, 'Left out, and kept on the branch ', el('span', {className: 'mono'}, s.branch)) : null,
    s.commits.length ? el('p', {className: 'small soft'}, 'Commits: ', s.commits.map((c, i) => [i ? ' ' : '', commit(t, c)])) : null].filter(Boolean))))
}

// The conflicts that a follow-up solved, or left to the owner. Then none of them is merged yet.
/** @param {Task} t */
function conflicts(t) {
  const list = t.conflicts || [], yours = list.filter(c => c.yours).length
  return part('conflicts', 'Conflicts', yours ? el('span', {className: 'amber'}, `${yours} for you to decide`) : list.length ? `${list.length} resolved` : '',
    [...list.filter(c => c.yours), ...list.filter(c => !c.yours)].map(c => c.yours ? point('question', 'amber', c.where, c.how, 'For you') : point(yours ? 'dot' : 'passed', yours ? 'soft' : 'green', c.where, c.how))
      .concat(yours ? point('dot', 'soft', 'Nothing was merged or pushed yet. That waits for what you decide.') : []))
}

// What the worker reported, the same for a night and for the queue.
/** @param {Task} t */
export const reported = t => [
  conflicts(t),
  part('left', 'Left for you', t.left.length, t.left.map(l => point('todo', 'soft', l))),
  tasks(t),
  !t.group && offered(t).length ? null : decisions(t),  // else the offer has them
  part('changes', 'What changed', t.changes.length, t.changes.map(c => point('dot', 'soft', c))),
  checks(t),
  part('noticed', 'Noticed', t.noticed.length, t.noticed.map(n => point('noticed', 'amber', n)))]

/** @param {Task} t */
export const prLink = (t, className = 'act') => t.pr ? outside(t.id ? `pr-${t.id}` : 'pr', t.pr, className, 'Open the PR') : null

// The report: a tab for each part. The first is open until another one is chosen, which stays so.
const chosen = keep('tabs') || {}
/** @param {Task} t */
function tabbed(t, parts) {  // the strip of tabs, the one that is open, and what its panel is called
  const key = String(t.id ?? t.from), open = parts.find(p => p.what === chosen[key]) || parts[0]
  const strip = el('div', {className: 'tabs', role: 'tablist', ariaLabel: 'Parts of the report', 'data-of': key}, parts.map(p => el('button', {role: 'tab', id: `tab-${p.what}`, ariaSelected: String(p === open), 'aria-controls': p === open ? 'tab-panel' : null, onclick: () => {
    chosen[key] = p.what
    keep('tabs', chosen)
    draw()
  }}, p.name, p.count ? el('span', {className: 'count'}, p.count) : null)))
  return {strip, open, pane: {id: 'tab-panel', className: 'pane', role: 'tabpanel', 'aria-labelledby': `tab-${open.what}`}}
}
/** @param {Task} t */
export function report(t, ...parts) {
  parts = parts.flat().filter(Boolean)
  if (!parts.length) return null
  const {strip, open, pane} = tabbed(t, parts)
  return panel('report', strip, el('div', pane, open.inside))
}

// The same for what goes on changing by itself. It is always the same panel, so that what is in it isn't moved, and keeps what is selected.
let lasting = null
/** @param {Task} t */
export function liveReport(t, ...parts) {
  const {strip, open, pane} = tabbed(t, parts.filter(Boolean))
  lasting ??= panel('report', el('div'), el('div'))
  const at = lasting.lastElementChild
  for (const [k, v] of Object.entries(pane)) at.setAttribute(k === 'className' ? 'class' : k, v)
  // A list of facts changes row by row, so that the time that goes by doesn't take a selection in another row.
  const inside = [open.inside].flat(), list = at.firstElementChild
  if (list?.tagName === 'DL' && inside[0]?.tagName === 'DL') {
    put(list, [...inside[0].children])
    inside[0] = list
  }
  put(at, inside)
  put(lasting, strip, at)
  return lasting
}

/** @param {Task} t */
export const ends = t => t.status === 'Running' ? 'now' : clock(t.to)

// The side of a task: the run it is about, and the subagents that run started. `day` is whether to say which day it was.
/** @param {Task} t @param {boolean} [day] */
export const runPanels = (t, day) => !t ? [] : [
  panel('', head('This run'), el('div', {className: 'body'}, facts([['Ran', el('span', {className: 'mono'}, `${day ? `${date(t.from)}, ` : ''}${clock(t.from)} to ${ends(t)}`)], ['Cost', t.cost],
    ['Led by', t.lead], ['Branch', t.branch && el('span', {className: 'mono'}, t.branch)], ['Changes', t.changed]]))),
  t.agents?.length ? panel('', head('Subagents', count(t.agents.length)), el('ul', {className: 'body stack'}, t.agents.map(a => el('li', {}, a.role, a.on ? el('small', {}, a.on) : null)))) : null]

// The sessions of these runs, each one once: the way to all of it, how to open a copy, and until when it is there. The first is open, the others are folded.
export const copied = text => navigator.clipboard.writeText(text).then(() => say('Copied. Paste it in a terminal.'), () => say('It couldn\u2019t be copied. Select the command and copy it yourself.'))
/** @param {Task} t */
const opening = t => el('div', {className: 'body stack'}, el('p', {className: 'mono'}, t.session),
  t.command ? link(`whole-${t.session}`, sessionAt(t.session), {className: 'key'}, 'Everything it wrote and ran', icon('go')) : null,
  !t.command ? el('p', {className: 'small soft'}, 'Claude Code has deleted it. What it reported and its work are still there.') : [
    el('button', {className: 'key', id: `copy-${t.session}`, onclick: () => copied(t.command)}, 'Copy the command to open a copy'),
    el('pre', {className: 'code', tabIndex: 0, ariaLabel: 'The command'}, t.command),
    el('p', {className: 'small soft'}, 'Run it in a terminal to ask the copy things. It starts in plan mode, which changes nothing, and the session itself stays as it is.'),
    t.kept ? el('p', {className: 'small soft'}, `Claude Code keeps the session until about ${date(t.kept)}.`) : null])
export function sessionPanel(runs) {
  const [first, ...others] = [...new Map(runs.filter(t => t.session && t.command !== undefined).map(t => [t.session, t])).values()]
  return first ? panel('', head('Session'), opening(first), others.map(t => fold({...t, id: t.session}, 'clock', `Run of ${date(t.from)}, ${clock(t.from)}`, '', opening(t)))) : null
}

/** @param {Task} t */
export const spent = t => [t.changed, t.cost, t.lead.split(',')[0], t.agents?.length ? several(t.agents.length, 'subagent') : ''].filter(Boolean).join(' \u00b7 ')
// How it split the work, and which agents it really started.
/** @param {Task} t */
export const runFacts = (t, ...more) => facts([...more, ...runList(t)])
/** @param {Task} t @returns {any[][]} */
export const runList = t => [['Repo', t.repo], ['Type', typeName(t.type)], ['Ran', `${date(t.from)}, ${clock(t.from)} to ${ends(t)}${t.by_hand ? ', started by hand' : ''}`], ['Cost', t.cost], ['Led by', t.lead], ['Models', t.models], ['Branch', t.branch],
    ['Why this split', t.split === '' ? 'It gave no reason' : t.split && [t.split, t.resumed ? el('small', {}, 'About the whole run, also before the pause') : null]],
    ['Subagents', t.agents && (t.agents.length ? t.agents.map(a => el('div', {}, a.role, a.on ? el('small', {}, a.on) : null)) : 'None')]]
// Everything about the run, or each of the runs.
export const details = (inside, n = 1) => part('clock', 'Run details', n > 1 ? n : '', inside)
