// A night, and a task that ran in it.
import {nightAt} from './address.js'
import {nights, trouble} from './data.js'
import {chip, clock, el, icon, length, link, panel, reading, several, title, wrong} from './dom.js'
import {facts, point, reported, section} from './report.js'
import {TONE, nightsList, ranList, tiles} from './side.js'

const ends = t => t.status === 'Running' ? 'now' : clock(t.to)
export const span = night => `${clock(Math.min(...night.tasks.map(t => t.from)))} to ${ends(night.tasks.reduce((last, t) => t.to > last.to ? t : last))}`
export const sums = night => {
  const prs = new Set(night.tasks.map(t => t.pr).filter(Boolean)).size
  return `${prs ? `${several(prs, 'PR')} \u00b7 w` : 'W'}orked ${length(night.tasks.reduce((sum, t) => sum + t.to - t.from, 0))}`
}

// The whole night in proportion, with the tasks numbered as in the rows below it.
export function bar(night) {
  let at = night.tasks[0].from
  const least = Math.min(5, 60 / night.tasks.length)
  return el('div', {className: 'bar', ariaHidden: 'true'}, night.tasks.map((t, i) => {
    const gap = t.from - at, long = t.to - Math.max(at, t.from)
    at = Math.max(at, t.to)
    return [gap > 0 ? el('span', {style: `flex-grow:${gap}`}) : null,
      el('span', {style: `flex-grow:${Math.max(long, 1)};min-width:${least}%;background:var(--${TONE[t.status]})`}, night.tasks.length > 20 ? null : i + 1)]
  }))
}

// The night at this address, or the screen that says why there is none.
function chosen(id) {
  const at = id ? nights?.findIndex(n => n.id === id) : 0, night = nights?.[at], side = [nightsList(at), tiles('night')]
  if (night) return {night, at, side}
  if (!nights) return {other: {trail: [['Nights', '#nights']], side, main: trouble ? wrong('The nights can\u2019t be read now.') : reading('Reading the nights\u2026')}}
  if (id) return {other: {trail: [['Not found', '#nights']], side, main: wrong('That night isn\u2019t here. Only the latest ones are kept on this page.')}}
  return {other: {trail: [['Nights', '#nights']], side, main: reading('No nights yet', 'Add a task, or say \u201cqueue it\u201d about an idea or a spec in any of your repos. What it does shows up here.')}}
}

export function nightScreen(id) {
  const {night, at, side, other} = chosen(id)
  if (other) return other
  return {trail: [[night.label, nightAt(night)]], side, lines: {all: nights.map(n => nightAt(n)), at}, main: [
    el('div', {className: 'wide stack'}, el('p', {className: 'mono small soft'}, night.label, night.tasks.length ? ` \u00b7 ${span(night)}` : ''), title(night.headline),
      night.tasks.length ? bar(night) : null, el('p', {className: 'small soft'}, night.summary, night.tasks.length ? ` ${sums(night)}.` : '')),
    night.tasks.length ? panel('wide', el('ol', {className: 'lines'}, night.tasks.map((t, i) => el('li', {}, link(`ran-${i + 1}`, nightAt(night, i + 1), {className: 'line ran'},
      el('span', {className: 'n'}, i + 1), el('span', {className: 'grow'}, el('b', {}, t.name), el('span', {className: 'one-line small soft'}, t.question.ask || t.built)),
      el('span', {className: 'mono small soft when'}, `${clock(t.from)} \u00b7 ${length(t.to - t.from)}`), el('span', {className: `kind ${TONE[t.status]}`}, t.status), icon('go')))))) : null]}
}

export function ranScreen(id, n) {
  const {night, other} = chosen(id)
  if (other) return other
  const at = /^[1-9]\d*$/.test(n) ? n - 1 : -1, t = night.tasks[at], up = [night.label, nightAt(night)], side = [night.tasks.length ? ranList(night, at) : null, tiles('night')]
  if (!t) return {trail: [up, ['Not found']], side, main: wrong(`That night has no task ${n}.`)}
  return {trail: [up, [`Task ${n} of ${night.tasks.length}`]], side, lines: {all: night.tasks.map((_, i) => nightAt(night, i + 1)), at}, main: [
    el('div', {className: 'wide stack'}, el('div', {className: 'row'}, chip(t.status), el('span', {className: 'mono small soft'}, `${t.repo} \u00b7 ${clock(t.from)} to ${ends(t)} \u00b7 ${length(t.to - t.from)}`)),
      title(t.name), el('p', {}, t.built), t.pr ? el('div', {className: 'row'}, el('a', {className: 'act', id: 'pr', href: t.pr, target: '_blank', rel: 'noreferrer'}, 'Open the PR')) : null),
    panel('wide report', question(t), reported(t), details(t))]}
}

const question = ({question: q, ...t}) => section(t, 'question', 'It needs your answer', '', q.ask ? [point('question', 'amber', q.ask, q.why), q.recommend ? point('dot', 'soft', `It recommends: ${q.recommend}`) : null].filter(Boolean) : [], true)

// Whether it knew how to lead agents, how it split the work, and which agents it really started.
const skill = t => t.skill ? 'Loaded' : t.skill === false ? t.status === 'Running' ? 'Not loaded yet' : 'Not loaded' : ''

const details = t => section(t, 'clock', 'Run details', [t.cost, t.lead.split(',')[0], t.agents?.length ? several(t.agents.length, 'subagent') : ''].filter(Boolean).join(' \u00b7 '),
  [facts([['Repo', t.repo], ['Ran', `${clock(t.from)} to ${ends(t)}`], ['Cost', t.cost], ['Led by', t.lead], ['Models', t.models], ['Branch', t.branch],
    ['Orchestrator skill', skill(t)], ['Why this split', t.split === '' ? 'It gave no reason' : t.split && [t.split, t.resumed ? el('small', {}, 'About the whole run, also before the pause') : null]],
    ['Subagents', t.agents && (t.agents.length ? t.agents.map(a => el('div', {}, a.role, a.on ? el('small', {}, a.on) : null)) : 'None')]])])
