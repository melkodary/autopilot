// What a worker reported, the same in Nights and beside the queue.
import {el, icon} from './dom.js'

export const facts = list => el('dl', {}, list.filter(f => f[1]).map(([k, v]) => [el('dt', {}, k), el('dd', {}, v)]))

// One section of the report: a line with an icon, a title and a note, which opens to show the rest.
const folds = {}  // the ones opened or closed by hand, which stay so when the page draws itself again

export function section(t, what, title, note, inside, unfold = false) {
  if (!inside.length) return note ? el('div', {className: 'part head'}, icon(what), el('h3', {}, title), el('small', {}, note)) : null
  const key = `${t.id ?? t.from} ${t.name} ${what}`
  return el('details', {className: 'part', open: folds[key] ?? unfold, ontoggle: e => { folds[key] = e.currentTarget.open }},
    el('summary', {className: 'head', id: `part-${what}${t.id ? `-${t.id}` : ''}`}, icon(what), el('h3', {}, title), el('small', {}, note), icon('fold', 'fold')),
    inside[0].tagName === 'LI' ? el('ul', {}, inside) : inside)
}

export const point = (what, colour, text, more, word) => el('li', {}, icon(what, colour),
  el('div', {}, word ? el('em', {className: colour}, `${word}: `) : null, text, more ? el('small', {}, more) : null))

const RESULTS = {failed: ['bad', 'Failed'], 'not run': ['care', 'Not run'], passed: ['good', ''], '': ['dim', '']}

function checks(t) {
  const list = t.checks, order = Object.keys(RESULTS), counts = order.slice(0, 3).map(r => [list.filter(c => c.result === r).length, r]).filter(c => c[0])
  return section(t, 'checks', 'Checks', counts.length ? counts.map(([n, r], i) => [i ? ', ' : '', el('span', {className: r === 'passed' ? '' : RESULTS[r][0]}, `${n} ${r}`)]) : list.length || '',
    [...list].sort((a, b) => order.indexOf(a.result) - order.indexOf(b.result)).map(c => {
      const line = point(c.result || 'dot', RESULTS[c.result][0], c.what, c.note, RESULTS[c.result][1])
      if (c.result === 'passed') line.lastChild.append(el('span', {className: 'sr'}, ' (passed)'))
      return line
    }))
}

// What the worker reported, the same in Nights and beside the queue.
export const reported = t => [
  section(t, 'left', 'Left for you', t.left.length || '', t.left.map(l => point('todo', 'dim', l)), true),
  section(t, 'changes', 'What changed', t.changes.length || '', t.changes.map(c => point('dot', 'dim', c))),
  checks(t),
  section(t, 'decisions', 'Decisions it made without you', t.decisions.length || (t.reported ? 'None reported' : ''),
    t.decisions.map(d => point('dot', 'dim', d.what, [d.why, el('span', {style: 'display:block'}, `If you disagree${d.size ? `, a ${d.size} change` : ''}: ${d.if_you_disagree}`)]))),
  section(t, 'noticed', 'Noticed, not fixed', t.noticed.length || '', t.noticed.map(n => point('noticed', 'care', n)))]
