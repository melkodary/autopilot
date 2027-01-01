// What a worker reported, the same for a night and for the queue.
import {progress} from './decisions.js'
import {clock, count, date, el, head, icon, outside, panel, link, several} from './dom.js'
import {offered} from './onward.js'
import {typeName} from './types.js'

export const facts = list => el('dl', {}, list.filter(f => f[1]).map(([k, v]) => [el('dt', {}, k), el('dd', {}, v)]))

// One section of the report: a line with an icon, a title and a note, which opens to show the rest.
const folds = {}  // the ones opened or closed by hand, which stay so when the page draws itself again

export function section(t, what, title, note, inside, unfold = false) {
  if (!inside.length) return note ? el('div', {className: 'part fold'}, icon(what), el('h2', {}, title), el('small', {}, note)) : null
  const key = `${t.id ?? t.from} ${t.name} ${what}`
  return el('details', {className: 'part', open: folds[key] ?? unfold, ontoggle: e => { folds[key] = e.currentTarget.open }},
    el('summary', {className: 'fold', id: `part-${what}${t.id ? `-${t.id}` : ''}`}, icon('go', 'turn'), icon(what), el('h2', {}, title), el('small', {}, note)),
    inside[0].tagName === 'LI' ? el('ul', {}, inside) : inside)
}

export const point = (what, colour, text, more, word) => el('li', {}, icon(what, colour),
  el('div', {}, word ? el('em', {className: colour}, `${word}: `) : null, text, more ? el('small', {}, more) : null))

const RESULTS = {failed: ['red', 'Failed'], 'not run': ['amber', 'Not run'], passed: ['green', ''], '': ['soft', '']}

function checks(t) {
  const list = t.checks, order = Object.keys(RESULTS), counts = order.slice(0, 3).map(r => [list.filter(c => c.result === r).length, r]).filter(c => c[0])
  return section(t, 'checks', 'Checks', counts.length ? counts.map(([n, r], i) => [i ? ', ' : '', el('span', {className: r === 'passed' ? '' : RESULTS[r][0]}, `${n} ${r}`)]) : list.length || '',
    [...list].sort((a, b) => order.indexOf(a.result) - order.indexOf(b.result)).map(c => {
      const line = point(c.result || 'dot', RESULTS[c.result][0], c.what, c.note, RESULTS[c.result][1])
      if (c.result === 'passed') line.lastChild.append(el('span', {className: 'sr'}, ' (passed)'))
      return line
    }))
}

// A finished task has a card for each decision. The list stays, folded.
function decisions(t) {
  const list = t.decisions.map(d => point('dot', 'soft', d.what, [d.why, el('span', {style: 'display:block'}, `If you disagree${d.size ? `, a ${d.size} change` : ''}: ${d.if_you_disagree}`)])), name = 'Decisions it made without you'
  if (!t.cards) return section(t, 'decisions', name, t.decisions.length || (t.reported ? 'None reported' : ''), list)
  const far = progress(t), key = `${t.id ?? t.from} ${t.name} decisions`
  return el('div', {className: 'part decided'}, el('div', {className: 'fold'}, icon('decisions'), el('h2', {}, name), el('small', {}, list.length)),
    far ? el('div', {className: 'row'}, el('span', {className: 'grow small soft'}, far.text), link('decide', far.to, {className: 'key'}, far.label, icon('go'))) : null,
    el('details', {open: folds[key] ?? false, ontoggle: e => { folds[key] = e.currentTarget.open }}, el('summary', {className: 'link', id: 'part-decisions'}, 'Show them as a list'), el('ul', {}, list)))
}

// A section for each task of a group, which unfolds.
const WORDS = {Done: 'green', Question: 'amber', 'Partly done': 'soft', 'Back in line': 'soft'}
const commit = (t, sha) => t.pr ? outside(`commit-${sha}`, `${t.pr}/commits/${sha}`, 'link mono', sha.slice(0, 7)) : el('span', {className: 'mono'}, sha.slice(0, 7))
function tasks(t) {
  return (t.sections || []).map(s => section({...t, id: `${t.id ?? t.from}-${s.id}`, name: s.name}, 'dot', s.name, [typeName(s.type) ? el('span', {className: 'soft'}, `${typeName(s.type)} \u00b7 `) : null, el('span', {className: WORDS[s.word] || 'red'}, s.word)], [
    s.built ? el('p', {}, s.built) : null,
    s.unmarked ? el('p', {className: 'small amber'}, 'It says it is done, but no commit on the branch is marked as this task\u2019s.') : null,
    s.ask ? el('p', {}, el('b', {className: 'amber'}, 'It asks: '), s.ask) : null,
    s.changes.length ? el('ul', {}, s.changes.map(c => point('dot', 'soft', c))) : null,
    s.branch ? el('p', {className: 'small soft'}, 'Left out, and kept on the branch ', el('span', {className: 'mono'}, s.branch)) : null,
    s.commits.length ? el('p', {className: 'small soft'}, 'Commits: ', s.commits.map((c, i) => [i ? ' ' : '', commit(t, c)])) : null].filter(Boolean)))
}

// The conflicts that a follow-up solved, or left to the owner. Then none of them is merged yet.
function conflicts(t) {
  const list = t.conflicts || [], yours = list.filter(c => c.yours).length
  return section(t, 'conflicts', 'Conflicts', yours ? el('span', {className: 'amber'}, `${yours} for you to decide`) : list.length ? `${list.length} resolved` : '',
    [...list.filter(c => c.yours), ...list.filter(c => !c.yours)].map(c => c.yours ? point('question', 'amber', c.where, c.how, 'For you') : point(yours ? 'dot' : 'passed', yours ? 'soft' : 'green', c.where, c.how))
      .concat(yours ? point('dot', 'soft', 'Nothing was merged or pushed yet. That waits for what you decide.') : []), yours > 0)
}

// What the worker reported, the same for a night and for the queue.
export const reported = t => [
  ...tasks(t),
  conflicts(t),
  section(t, 'left', 'Left for you', t.left.length || '', t.left.map(l => point('todo', 'soft', l)), true),
  section(t, 'changes', 'What changed', t.changes.length || '', t.changes.map(c => point('dot', 'soft', c))),
  checks(t),
  !t.group && offered(t).length ? null : decisions(t),  // else the offer has them
  section(t, 'noticed', 'Noticed, not fixed', t.noticed.length || '', t.noticed.map(n => point('noticed', 'amber', n)))]

export const prLink = (t, className = 'act') => t.pr ? outside(t.id ? `pr-${t.id}` : 'pr', t.pr, className, 'Open the PR') : null

export function report(...sections) {
  const parts = sections.flat().filter(Boolean)
  return parts.length ? panel('report', parts) : null
}

export const ends = t => t.status === 'Running' ? 'now' : clock(t.to)

// The side of a task: the run it is about, and the subagents that run started. `day` is whether to say which day it was.
export const runPanels = (t, day) => !t ? [] : [
  panel('', head('This run'), el('div', {className: 'body'}, facts([['Ran', el('span', {className: 'mono'}, `${day ? `${date(t.from)}, ` : ''}${clock(t.from)} to ${ends(t)}`)], ['Cost', t.cost],
    ['Led by', t.lead], ['Branch', t.branch && el('span', {className: 'mono'}, t.branch)], ['Changes', t.changed]]))),
  t.agents?.length ? panel('', head('Subagents', count(t.agents.length)), el('ul', {className: 'body stack'}, t.agents.map(a => el('li', {}, a.role, a.on ? el('small', {}, a.on) : null)))) : null]

// Whether it knew how to lead agents, how it split the work, and which agents it really started.
const skill = t => t.skill ? 'Loaded' : t.skill === false ? t.status === 'Running' ? 'Not loaded yet' : 'Not loaded' : ''

export const details = (t, name = 'Run details', ...more) => section(t, 'clock', name, [t.changed, t.cost, t.lead.split(',')[0], t.agents?.length ? several(t.agents.length, 'subagent') : ''].filter(Boolean).join(' \u00b7 '),
  [facts([...more, ['Repo', t.repo], ['Type', typeName(t.type)], ['Ran', `${date(t.from)}, ${clock(t.from)} to ${ends(t)}${t.by_hand ? ', started by hand' : ''}`], ['Cost', t.cost], ['Led by', t.lead], ['Models', t.models], ['Branch', t.branch],
    ['Orchestrator skill', skill(t)], ['Why this split', t.split === '' ? 'It gave no reason' : t.split && [t.split, t.resumed ? el('small', {}, 'About the whole run, also before the pause') : null]],
    ['Subagents', t.agents && (t.agents.length ? t.agents.map(a => el('div', {}, a.role, a.on ? el('small', {}, a.on) : null)) : 'None')]])])
