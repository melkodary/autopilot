// The switch and the line below it, and the list of tasks.
import {look, old, program, queue, usage} from './data.js'
import {$, COLOUR, date, el, length, post, say} from './dom.js'
import {addButton} from './form.js'
import {drag, dragging, moveByKey} from './move.js'
import {AWAY, button, choose, chosen, drawPanel, find, rows} from './panel.js'
import {show} from './view.js'

let repo = '', words = ''  // what the list is filtered by
export const LIMIT = {next: 10, waiting: 6}, all = {}

const meter = l => el('div', {className: 'meter', ariaHidden: 'true'}, el('i', {style: `width:${Math.min(l.used, 100)}%`}), el('b', {style: `left:${l.stop}%`}))

// The one switch: whether autopilot starts tasks by itself. Each task has its own buttons to run or pause it.
const toggle = () => el('button', {className: 'switch', id: 'auto', role: 'switch', ariaChecked: String(!!program?.auto), disabled: !program?.on,
  title: program?.on ? 'Whether autopilot starts tasks by itself' : 'To set it up, run \u201cpython3 autopilot.py on\u201d', onclick: async e => {
    const on = !program.auto
    e.currentTarget.disabled = true
    const problem = await post('/auto', {on})
    say(problem || (on ? 'Autopilot is on.' : queue?.running ? 'Autopilot is off. The running task goes on.' : 'Autopilot is off.'))
    await look()
    drawTop()
    $('auto')?.focus()
    setTimeout(look, 6000)  // by then it has looked again too
  }}, el('i', {ariaHidden: 'true'}), `Autopilot ${program?.auto ? 'on' : 'off'}`)

// What autopilot does now, and what comes next.
function state() {
  const {running: r, paused, tonight} = queue || {paused: [], tonight: []}, {on, auto, kind, text = ''} = program || {}, next = paused.find(t => !t.by_owner) || tonight[0]
  const task = (kind, t) => el('button', {className: 'link', id: `row-top-${t.id}`, onclick: e => { show('queue'); choose(kind, t.id, e) }}, t.name)
  if (r) return [r.pausing ? 'Pausing ' : 'Working on ', task('running', r), r.pausing ? ' at its next step' : `, for ${length(Math.max(0, Date.now() - r.from))}`, !on || auto ? '' : '. Nothing starts after it']
  if (!program) return ''
  if (kind === 'running') return old || !queue ? 'Working on a task' : 'Starting a task'
  if (!on) return 'Not set up to start tasks by itself'
  if (kind === 'stopped') return `${text.replace('Stopped itself:', 'It switched itself off, because')}. Nothing starts by itself`
  if (!auto) return 'Nothing starts by itself'
  if (kind !== 'waiting' || !next) return text
  return ['Next: ', task(paused.includes(next) ? 'paused' : 'next', next), AWAY.test(text) ? `, ${text.replace(AWAY, '')}` : `. ${text}`]
}

export function drawTop() {
  const q = queue || {tonight: []}
  if (queue) $('tab-queue').textContent = `Queue (${q.tonight.length + q.waiting.length + q.paused.length + (q.running ? 1 : 0)})`
  addButton.disabled = !queue
  $('strip').replaceChildren(el('div', {className: 'wrap row'},
    toggle(), el('p', {className: 'now'}, state()),
    old ? el('p', {className: 'checking'}, 'Checking GitHub\u2026') : null))
  $('stopped').replaceChildren(...(program?.stopped_sessions || []).map(s => el('div', {className: 'warning row', style: 'gap:4px 16px;align-items:center'},
    el('span', {style: 'flex:1 1 300px'}, el('b', {}, s.title), ` was stopped: ${s.used}.`),
    el('button', {className: 'act quiet', id: `let-go-${s.session}`, onclick: async e => {
      e.currentTarget.disabled = true
      say(await post('/let-go', {session: s.session}) || 'It can go on. Tell it to continue in that session.')
      await look()
    }}, 'Let it go on'))))
  const warning = usage?.limits.find(l => l.warning && (l.key !== 'fable' || q.fable_next))?.warning
  $('warning').hidden = !warning || !q.tonight.length
  $('warning').textContent = warning || ''
  $('meters').hidden = false
  $('meters').replaceChildren(...(!usage ? ['Reading usage\u2026'] : usage.limits.length ? usage.limits.map(l => el('span', {}, `${l.name} ${l.used}%`, meter(l))) : ['Usage unknown']))
  $('room').replaceChildren(el('h2', {}, 'Room to run'), ...room(usage))
}

function room(u) {
  if (!u) return [el('p', {className: 'soft'}, 'Reading your usage\u2026')]
  if (!u.limits.length) return [el('p', {className: 'soft'}, 'Can\u2019t read your usage now.')]
  return [
    ...u.limits.map(l => el('div', {}, el('div', {className: 'pair'}, el('span', {}, l.name), el('span', {}, `${l.used}% used, stops at ${l.stop}%`)),
      meter(l), l.resets ? el('small', {className: 'soft'}, `Resets ${l.resets}`) : null)),
    el('p', {className: 'small soft'}, (u.live ? '' : `Can\u2019t read your usage now. This is from the last run, ${u.saved}. `) + 'No new task starts past the upright mark.')]
}

export function drawQueue() {
  if (dragging) return  // the drop draws it
  const focused = document.activeElement?.id, q = queue, groups = rows(q), everything = Object.values(groups).flat()
  drawTop()
  const size = [...groups.running, ...q.paused, ...q.tonight, ...q.waiting].length, filtered = !!(repo || words)
  $('find').hidden = size < 10 && !filtered
  const repos = q.form.repos.filter(r => r === repo || everything.some(t => t.repo === r))
  $('repos').replaceChildren(...['', ...repos].map(r => el('button', {className: 'chip', id: `repo-${r}`, ariaPressed: String(r === repo), onclick: () => { repo = r; drawQueue() }},
    r ? `${r} ${[...groups.running, ...q.paused, ...q.tonight, ...q.waiting].filter(t => t.repo === r).length}` : 'All repos')))
  const match = t => (!repo || t.repo === repo) && t.name.toLowerCase().includes(words.trim().toLowerCase())
  const movable = q.tonight.length > 1
  const grip = t => {
    if (filtered || !t.ready || !movable) return null
    const label = `Move ${t.name}: drag it, or use the up and down arrow keys`
    const b = button('move', t, '', null, 'icon grip')
    b.title = b.ariaLabel = label
    b.onpointerdown = e => drag(t, e)
    b.onkeydown = e => moveByKey(t, e)
    return b
  }
  const SHORT = {Question: 'Needs your answer', 'Partly done': 'Some is left', Failed: 'No attempts left', 'Too fast': 'Used too much'}
  const review = n => n.left.length ? 'Left for you' : n.decisions.length ? 'Decisions to check' : 'Ready to review'
  const cells = {
    needs: n => [el('span', {className: 'tag', style: `background:var(${COLOUR[n.kind]});justify-self:start`}, n.kind), n.name, SHORT[n.kind] || review(n)],
    paused: t => [null, t.name, t.note], next: t => [el('span', {className: 'more'}, q.tonight.indexOf(t) + 1), t.name, t.led], waiting: t => [null, t.name, t.note], done: t => [null, t.name, `${t.how[0].toUpperCase()}${t.how.slice(1)}, ${date(t.at)}`]}
  const group = (kind, title, className, note) => {
    const list = groups[kind].filter(match), limit = LIMIT[kind]
    if (!list.length) return null
    const some = !limit || all[kind] || list.length <= limit + 2 ? list : list.slice(0, limit)  // never hides just one or two
    return el('section', {className: `group ${className}`}, el('h2', {}, title, el('span', {}, note ? `${list.length}, ${note}` : list.length)),
      el(kind === 'next' ? 'ol' : 'ul', kind === 'next' ? {id: 'tonight'} : {}, some.map(t => {
        const [first, label, last] = cells[kind](t), on = chosen?.kind === kind && chosen.id === t.id
        return el('li', {className: on ? 'chosen' : ''}, grip(t), el('button', {className: 'line', id: `row-${kind}-${t.id}`, ariaPressed: String(on), onclick: e => choose(kind, t.id, e)},
          first, el('b', {}, label), el('span', {className: 'more'}, t.repo || 'Unknown repo'), el('span', {className: 'more last', title: last || ''}, last)))
      })),
      some.length < list.length ? el('button', {className: 'link', id: `all-${kind}`, onclick: () => {
        const next = list[some.length]
        all[kind] = true
        drawQueue()
        $(`row-${kind}-${next.id}`).focus()
      }}, `Show ${list.length - some.length} more`) : null)
  }
  if (chosen) { const found = find(); if (found) chosen.kind = found.kind }
  const shown = [group('needs', 'Needs you', 'kinds'), group('paused', 'Paused tasks', 'unnumbered'),
    group('next', 'Next', '', filtered ? 'clear the filter to reorder' : movable ? 'drag to reorder' : '')
      || (filtered ? null : el('section', {className: 'group'}, el('h2', {}, 'Next'), el('p', {}, 'Nothing is ready to run.'))),
    group('waiting', 'Waiting', 'unnumbered'), group('done', 'Recently done', 'unnumbered')].filter(Boolean)
  $('list').replaceChildren(...(!everything.length ? [el('div', {className: 'empty stack'}, el('h1', {}, 'The queue is empty'), el('p', {}, 'Add a task, or say \u201cqueue it\u201d about an idea or a spec in any of your repos.'))]
    : shown.length ? shown : [el('div', {className: 'empty stack'}, el('p', {}, 'No task matches.'), el('button', {className: 'act quiet', id: 'clear', onclick: () => { repo = words = $('words').value = ''; drawQueue(); $('words').focus() }}, 'Clear the filter'))]))
  drawPanel()
  if (focused && document.activeElement?.id !== focused) $(focused)?.focus({preventScroll: true})
}
$('words').oninput = () => { words = $('words').value; drawQueue() }
