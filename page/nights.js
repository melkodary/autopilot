// The Nights tab.
import {$, COLOUR, clock, el, icon, length, narrow} from './dom.js'
import {facts, point, reported, section} from './report.js'

export let nights = null
let picked = 0, open = null

export function setNights(list) {
  nights = list
  if (open === null) open = 0
}

function timeline(night) {
  const first = Math.min(...night.tasks.map(t => t.from)), last = Math.max(...night.tasks.map(t => t.to)), min = 6e4
  // The shortest step that covers the night in at most eight.
  const step = [5, 15, 30, 60, 120, 240, 480].map(m => m * min).find(s => (last - Math.floor(first / s) * s) / s <= 8) || 1440 * min
  const from = Math.floor(first / step) * step, steps = Math.max(4, Math.ceil((last - from) / step))
  const at = m => (m - from) / (steps * step) * 100
  const ticks = Array.from({length: steps + 1}, (_, i) => from + i * step)
  const lines = ticks.slice(1, -1).map(m => `left:${at(m)}%`)
  // When it ran, beside its bar where there is room, and otherwise on the bar. A narrow window has room for the start only.
  const times = t => {
    const [start, end] = [at(t.from), at(t.to)], text = clock(t.from) + (narrow.matches ? '' : ` to ${t.status === 'Running' ? 'now' : clock(t.to)}`)
    const [className, style] = end < 72 ? ['', `left:${end}%`] : start > 28 ? ['', `right:${100 - start}%`] : [t.status === 'Done' ? 'on' : 'on light', `left:${start}%`]
    return el('span', {className: `times ${className}`, style}, text)
  }
  return el('div', {className: 'sheet'},
    el('div', {className: 'axis', ariaHidden: 'true'}, el('span', {}, 'When it ran'), el('div', {className: 'ticks'}, ticks.filter((_, i) => innerWidth > 860 || !i || i === steps).map(m => el('span', {style: `left:${at(m)}%`}, clock(m))))),
    night.tasks.map((t, i) => [
    el('button', {className: 'span', id: `ran-${i}`, ariaExpanded: String(i === open), onclick: () => { open = i === open ? -1 : i; drawNights() }},
      el('span', {}, el('b', {}, t.name), el('small', {}, `${t.status}, ${length(t.to - t.from)}`)),
      el('span', {className: 'track'}, lines.map(style => el('i', {style})),
        el('i', {className: 'bar', style: `left:min(${at(t.from)}%, 100% - 4px);width:${at(t.to) - at(t.from)}%;background:var(${t.status === 'Done' ? '--blue' : COLOUR[t.status]})`}), times(t))),
    i === open ? taskDetail(t) : null]))
}

// The subagents of the open report, in a box below the button that names how many there were.
function drawTeam() {
  const team = $('team'), from = $('team-open')
  if (!from) return team.hidePopover()
  team.replaceChildren(el('h2', {}, 'Subagents'), el('ul', {}, nights[picked].tasks[open].agents.map(a => el('li', {}, a.role, el('small', {}, a.on)))))
  const box = from.getBoundingClientRect(), width = Math.min(360, innerWidth - 32)
  team.style.left = `${Math.max(16, Math.min(box.left, document.documentElement.clientWidth - width - 16)) + scrollX}px`
  team.style.top = `${box.bottom + scrollY + 4}px`
}
$('team').addEventListener('beforetoggle', e => { if (e.newState === 'open') drawTeam() })

function taskDetail(t) {
  const q = t.question, plural = t.agents?.length === 1 ? 'subagent' : 'subagents'
  const glance = [['clock', length(t.to - t.from)], ['cost', t.cost], ['agents', t.agents && `${t.agents.length || 'No'} ${plural}`, t.agents?.length], ['model', t.lead]]
  return el('div', {className: 'task stack'},
    el('div', {className: 'lead row'}, el('p', {}, t.built),
      t.pr ? el('a', {className: 'act', href: t.pr, target: '_blank', rel: 'noreferrer'}, 'Open the PR') : null),
    el('div', {className: 'glance row'}, glance.filter(g => g[1]).map(([what, text, opens]) => opens
      ? el('button', {id: 'team-open', popoverTargetElement: $('team')}, icon(what), text)
      : el('span', {}, icon(what), text))),
    el('div', {className: 'report'},
      section(t, 'question', 'It needs your answer', '', q.ask ? [point('question', 'care', q.ask, q.why), q.recommend ? point('dot', 'dim', `It recommends: ${q.recommend}`) : null].filter(Boolean) : [], true),
      reported(t),
      section(t, 'clock', 'Run details', '', [facts([['Repo', t.repo], ['Ran', `${clock(t.from)} to ${clock(t.to)}`], ['Models', t.models], ['Branch', t.branch]])])))
}

export function drawNights() {
  const focused = document.activeElement?.id, night = nights[picked]
  $('nights').replaceChildren(...(night ? [
    el('div', {className: 'sheet nights', role: 'group', ariaLabel: 'Choose a night'}, nights.map((n, i) =>
      el('button', {id: `night-${i}`, ariaPressed: String(i === picked), onclick: () => { picked = i; open = 0; drawNights() }}, el('b', {}, n.label), el('small', {}, n.headline)))),
    el('div', {}, el('h1', {}, night.headline), el('p', {className: 'summary'}, night.summary), night.tasks.length ? timeline(night) : null)]
    : [el('div', {}, el('h1', {}, 'No nights yet'), el('p', {className: 'summary'}, 'Add a task, or say \u201cqueue it\u201d about an idea or a spec in any of your repos. What it does shows up here.'))]))
  if (focused) $(focused)?.focus()
  if ($('team').matches(':popover-open')) drawTeam()
}
