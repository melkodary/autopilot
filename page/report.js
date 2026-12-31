// What a worker reported, the same for a night and for the queue.
import {clock, date, el, icon, outside, panel, several} from './dom.js'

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

// What the worker reported, the same for a night and for the queue.
export const reported = t => [
  section(t, 'left', 'Left for you', t.left.length || '', t.left.map(l => point('todo', 'soft', l)), true),
  section(t, 'changes', 'What changed', t.changes.length || '', t.changes.map(c => point('dot', 'soft', c))),
  checks(t),
  section(t, 'decisions', 'Decisions it made without you', t.decisions.length || (t.reported ? 'None reported' : ''),
    t.decisions.map(d => point('dot', 'soft', d.what, [d.why, el('span', {style: 'display:block'}, `If you disagree${d.size ? `, a ${d.size} change` : ''}: ${d.if_you_disagree}`)]))),
  section(t, 'noticed', 'Noticed, not fixed', t.noticed.length || '', t.noticed.map(n => point('noticed', 'amber', n)))]

export const prLink = (t, className = 'act') => t.pr ? outside(t.id ? `pr-${t.id}` : 'pr', t.pr, className, 'Open the PR') : null

export function report(...sections) {
  const parts = sections.flat().filter(Boolean)
  return parts.length ? panel('wide report', parts) : null
}

export const ends = t => t.status === 'Running' ? 'now' : clock(t.to)

// Whether it knew how to lead agents, how it split the work, and which agents it really started.
const skill = t => t.skill ? 'Loaded' : t.skill === false ? t.status === 'Running' ? 'Not loaded yet' : 'Not loaded' : ''

export const details = (t, name = 'Run details', ...more) => section(t, 'clock', name, [t.cost, t.lead.split(',')[0], t.agents?.length ? several(t.agents.length, 'subagent') : ''].filter(Boolean).join(' \u00b7 '),
  [facts([...more, ['Repo', t.repo], ['Ran', `${date(t.from)}, ${clock(t.from)} to ${ends(t)}${t.by_hand ? ', started by hand' : ''}`], ['Cost', t.cost], ['Led by', t.lead], ['Models', t.models], ['Branch', t.branch],
    ['Orchestrator skill', skill(t)], ['Why this split', t.split === '' ? 'It gave no reason' : t.split && [t.split, t.resumed ? el('small', {}, 'About the whole run, also before the pause') : null]],
    ['Subagents', t.agents && (t.agents.length ? t.agents.map(a => el('div', {}, a.role, a.on ? el('small', {}, a.on) : null)) : 'None')]])])
