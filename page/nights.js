// A night, and a task that ran in it.
import {nightAt} from './address.js'
import {brakePanel} from './brake.js'
import {nights, trouble} from './data.js'
import {HOW_TO_ADD, chip, clock, count, el, head, icon, label, length, link, panel, reading, several, title, wrong} from './dom.js'
import {details, ends, part, point, prLink, report, reported, runFacts, runPanels, sessionPanel} from './report.js'
import {roomPanel} from './room.js'
import {mockupButton} from './mockups.js'
import {isLit, shape, summary} from './shape.js'
import {nightsList, ranList} from './side.js'
import {autoTag, tag} from './types.js'
/** @import {Night} from './server.js' */

/** @param {Night} night */
const span = night => `${clock(Math.min(...night.tasks.map(t => t.from)))} to ${ends(night.tasks.reduce((last, t) => t.to > last.to ? t : last))}`
/** @param {Night} night */
const sums = night => {
  const prs = new Set(night.tasks.map(t => t.pr).filter(Boolean)).size
  return `${prs ? `${several(prs, 'PR')} \u00b7 w` : 'W'}orked ${length(night.tasks.reduce((sum, t) => sum + t.to - t.from, 0))}`
}

// The night at this address, or the screen that says why there is none.
function chosen(id) {
  const at = id ? nights?.findIndex(n => n.id === id) : 0, night = nights?.[at], side = [nightsList(at), roomPanel(), brakePanel()]
  if (night) return {night, at, side}
  if (!nights) return {other: {trail: [['Nights', '#nights']], side, main: trouble ? wrong('The nights can\u2019t be read now.') : reading('Reading the nights\u2026')}}
  if (id) return {other: {trail: [['Not found', '#nights']], side, main: wrong('That night isn\u2019t here. Only the latest ones are kept on this page.')}}
  return {other: {trail: [['Nights', '#nights']], side, main: reading('No nights yet', `${HOW_TO_ADD} What it does shows up here.`)}}
}

export function nightScreen(id) {
  const {night, at, side, other} = chosen(id)
  if (other) return other
  return {trail: [[night.label, nightAt(night)]], side, lines: {all: nights.map(n => nightAt(n)), at}, main: [
    el('div', {className: 'stack'}, el('p', {className: 'mono small soft'}, night.label, night.tasks.length ? ` \u00b7 ${span(night)}` : ''), title(night.headline),
      summary(night, night.tasks.length ? `${night.summary} ${sums(night)}.` : night.summary)),
    shape(night),
    night.tasks.length ? panel('', head('What ran', count(night.tasks.length)), el('ol', {className: 'lines'}, night.tasks.map((t, i) => el('li', {}, link(`ran-${i + 1}`, nightAt(night, i + 1), {className: `line ran${isLit(night, i) ? ' on' : ''}`, 'data-ran': nightAt(night, i + 1)},
      el('span', {className: 'n'}, i + 1), el('span', {className: 'grow'}, el('span', {className: 'name'}, el('b', {}, t.name), tag(t.type), autoTag(t)), el('span', {className: 'one-line small soft'}, t.question.ask || t.built)),
      el('span', {className: 'mono soft when'}, `${clock(t.from)} \u00b7 ${length(t.to - t.from)}`), label(t.status), icon('go')))))) : null]}
}

export function ranScreen(id, n) {
  const {night, other} = chosen(id)
  if (other) return other
  const at = /^[1-9]\d*$/.test(n) ? n - 1 : -1, t = night.tasks[at], up = [night.label, nightAt(night)], side = [runPanels(night.tasks[at]), sessionPanel(night.tasks.slice(at < 0 ? night.tasks.length : at, at + 1)), night.tasks.length ? ranList(night, at) : null]
  if (!t) return {trail: [up, ['Not found']], side, main: wrong(`That night has no task ${n}.`)}
  return {trail: [up, [`Task ${n} of ${night.tasks.length}`]], side, lines: {all: night.tasks.map((_, i) => nightAt(night, i + 1)), at}, main: [
    panel('lead stack', el('div', {className: 'row'}, chip(t.status), tag(t.type), autoTag(t), el('span', {className: 'mono soft'}, `${t.repo} \u00b7 ${clock(t.from)} to ${ends(t)} \u00b7 ${length(t.to - t.from)}${t.by_hand ? ' \u00b7 started by hand' : ''}`)),
      title(t.name), el('p', {}, t.built), t.pr ? el('div', {className: 'row'}, prLink(t), mockupButton(t)) : null),
    report(t, question(t), reported(t), details([runFacts(t, ['Changes', t.changed])]))]}
}

const question = ({question: q}) => part('question', 'It needs your answer', '', q.ask ? [point('question', 'amber', q.ask, q.why), q.recommend ? point('dot', 'soft', `It recommends: ${q.recommend}`) : null].filter(Boolean) : [])
