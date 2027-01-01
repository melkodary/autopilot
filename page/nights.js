// A night, and a task that ran in it.
import {nightAt} from './address.js'
import {nights, trouble} from './data.js'
import {HOW_TO_ADD, chip, clock, el, icon, label, length, link, panel, reading, several, title, wrong} from './dom.js'
import {details, ends, point, prLink, report, reported, section} from './report.js'
import {mockupButton} from './mockups.js'
import {isLit, shape, summary} from './shape.js'
import {nightsList, ranList, tiles} from './side.js'
import {typeName} from './types.js'

const span = night => `${clock(Math.min(...night.tasks.map(t => t.from)))} to ${ends(night.tasks.reduce((last, t) => t.to > last.to ? t : last))}`
const sums = night => {
  const prs = new Set(night.tasks.map(t => t.pr).filter(Boolean)).size
  return `${prs ? `${several(prs, 'PR')} \u00b7 w` : 'W'}orked ${length(night.tasks.reduce((sum, t) => sum + t.to - t.from, 0))}`
}

// The night at this address, or the screen that says why there is none.
function chosen(id) {
  const at = id ? nights?.findIndex(n => n.id === id) : 0, night = nights?.[at], side = [nightsList(at), tiles('night')]
  if (night) return {night, at, side}
  if (!nights) return {other: {trail: [['Nights', '#nights']], side, main: trouble ? wrong('The nights can\u2019t be read now.') : reading('Reading the nights\u2026')}}
  if (id) return {other: {trail: [['Not found', '#nights']], side, main: wrong('That night isn\u2019t here. Only the latest ones are kept on this page.')}}
  return {other: {trail: [['Nights', '#nights']], side, main: reading('No nights yet', `${HOW_TO_ADD} What it does shows up here.`)}}
}

export function nightScreen(id) {
  const {night, at, side, other} = chosen(id)
  if (other) return other
  return {trail: [[night.label, nightAt(night)]], side, lines: {all: nights.map(n => nightAt(n)), at}, main: [
    el('div', {className: 'wide stack'}, el('p', {className: 'mono small soft'}, night.label, night.tasks.length ? ` \u00b7 ${span(night)}` : ''), title(night.headline),
      summary(night, night.tasks.length ? `${night.summary} ${sums(night)}.` : night.summary)),
    shape(night),
    night.tasks.length ? panel('wide', el('ol', {className: 'lines'}, night.tasks.map((t, i) => el('li', {}, link(`ran-${i + 1}`, nightAt(night, i + 1), {className: `line ran${isLit(night, i) ? ' on' : ''}`, 'data-ran': nightAt(night, i + 1)},
      el('span', {className: 'n'}, i + 1), el('span', {className: 'grow'}, el('b', {}, t.name), el('span', {className: 'one-line small soft'}, t.question.ask || t.built)),
      el('span', {className: 'mono small soft when'}, `${clock(t.from)} \u00b7 ${length(t.to - t.from)}`), label(t.status), icon('go')))))) : null]}
}

export function ranScreen(id, n) {
  const {night, other} = chosen(id)
  if (other) return other
  const at = /^[1-9]\d*$/.test(n) ? n - 1 : -1, t = night.tasks[at], up = [night.label, nightAt(night)], side = [night.tasks.length ? ranList(night, at) : null, tiles('night')]
  if (!t) return {trail: [up, ['Not found']], side, main: wrong(`That night has no task ${n}.`)}
  return {trail: [up, [`Task ${n} of ${night.tasks.length}`]], side, lines: {all: night.tasks.map((_, i) => nightAt(night, i + 1)), at}, main: [
    el('div', {className: 'wide stack'}, el('div', {className: 'row'}, chip(t.status), el('span', {className: 'mono small soft'}, `${t.repo}${typeName(t.type) ? ` \u00b7 ${typeName(t.type)}` : ''} \u00b7 ${clock(t.from)} to ${ends(t)} \u00b7 ${length(t.to - t.from)}${t.by_hand ? ' \u00b7 started by hand' : ''}`)),
      title(t.name), el('p', {}, t.built), t.pr ? el('div', {className: 'row'}, prLink(t), mockupButton(t)) : null),
    report(question(t), reported(t), details(t))]}
}

const question = ({question: q, ...t}) => section(t, 'question', 'It needs your answer', '', q.ask ? [point('question', 'amber', q.ask, q.why), q.recommend ? point('dot', 'soft', `It recommends: ${q.recommend}`) : null].filter(Boolean) : [], true)
