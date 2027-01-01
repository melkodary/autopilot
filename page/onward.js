// What comes after research or a spec that was merged: the panel that queues its spec or its build, and the words for it elsewhere.
import {decisionsAt, go, here, nextAt, taskAt} from './address.js'
import {asking, changed, check, checking, load, marks, queue} from './data.js'
import {MARKS, asText, progress, those} from './decisions.js'
import {draw} from './deck.js'
import {el, icon, link, panel, post, say, several, upper} from './dom.js'
/** @import {Step, Task} from './server.js' */

const words = {}, off = {}  // {task: what was typed for the next one} and {task: the phases that aren't ticked}, until it is queued
const busy = new Set(), refused = {}
export const typedForNext = () => Object.entries(words).some(([id, w]) => w.trim() && !['queued', 'gone'].includes(holder(id)?.next.find(s => s.task === id).state))  // else there is no field for them now
export const forgetNext = () => { for (const id of Object.keys(refused)) delete refused[id] }
// What was typed while it was on its way to the queue stays.
const over = (s, sent = words[s.task]) => { if (words[s.task] === sent) delete words[s.task]; delete off[s.task]; delete refused[s.task] }

/** @param {Task} t */
export const offered = t => (t.next || []).filter(s => s.state === 'offered')
/** @param {Task} t */
const waiting = t => offered(t).filter(s => !s.left)  // for the owner
/** @param {Task} t @param {Step} s */
export const mine = (t, s, ...which) => those(t, ...which).filter(c => s.numbers.includes(c.n))
/** @param {Step} s */
const picked = s => s.phases.map((_, i) => i + 1).filter(n => !off[s.task]?.has(n))
/** @param {Step} s */
const unread = s => s.unread || !!s.numbers.length && !marks  // what the owner said of its decisions
/** @param {Step} s */
const verb = s => s.type === 'build' ? 'Build this' : 'Spec this'
// What the next task is called from a place that may have several of them.
/** @param {Task} t */
export const itsNext = (t, steps) => t.group || steps.length > 1 ? 'what comes next' : `its ${steps[0].type}`
const and = list => list.flatMap((x, i) => [i ? i < list.length - 1 ? ', ' : ' and ' : '', x])

// Before the name of a row in the queue, and under it.
/** @param {Task} t */
export const word = t => waiting(t)[0]?.type === 'build' ? 'Build it' : 'Spec it'
/** @param {Task} t */
export function under(t) {
  const all = waiting(t), [s] = all
  if (t.group) return all.map(s => s.name).join(' \u00b7 ')
  return s ? [s.phases.length ? several(s.phases.length, 'phase') : '', marks && s.numbers.length ? `Decisions: ${progress(t, s.numbers).text}` : ''].filter(Boolean).join(' \u00b7 ') : ''
}

// The text of the new task, which the owner can still edit.
/** @param {Task} t @param {Step} s */
function text(t, s, phase) {
  const spec = s.from === 'spec', list = mine(t, s, 'change'), more = (words[s.task] || '').trim(), part = phase ? s.phases[phase - 1] : ''
  return [part ? `Build this spec. ${part}${/[.!?]$/.test(part) ? '' : '.'} I approved the spec by merging it.` : `${spec ? 'Build this spec' : 'Write a spec for the idea in this research'}. I approved it by merging it.`,
    list.length ? `I want some of what it decided changed. My words win over the file${spec ? '. Where the file still says otherwise, change it too' : ''}:\n\n${asText(list, 'It says: ')}` : '',
    more ? `Also: ${more}` : ''].filter(Boolean).join('\n\n')
}
/** @param {Task} t @param {Step} s */
const asked = (t, s) => Object.fromEntries(mine(t, s, 'change').map(c => [c.n, c.want]))

const holder = id => [...queue?.onward || [], ...queue?.recent || []].find(t => t.next?.some(s => s.task === id))
export const stepName = id => holder(id)?.next.find(s => s.task === id).name || 'A finished task'
// What the form of a new task is filled in with, or nothing if this isn't one task that can be queued now.
export function inForm(id) {
  const t = holder(id), s = t && offered(t).find(s => s.task === id)
  if (!s || unread(s) || s.phases.length && picked(s).length !== 1) return null
  const [phase] = picked(s), changes = asked(t, s)
  return {repo: t.repo, name: `${s.stem.slice(0, 40).trim()} ${phase ? `phase ${phase}` : s.type}`, type: s.type, sources: s.file, task: text(t, s, phase),
    ...s.waits.length ? {after: s.waits.map(w => w.id).join('\n'), stack: false} : {}, changes: Object.keys(changes).length ? {task: t.id, session: s.session, asked: changes} : null}
}
export const addedInForm = id => over({task: id})

// `idea` is there when it is queued from the ideas: what the task says `also`, and what else can be done with the file. Then that screen stays.
/** @param {Task} t @param {Step} s */
async function add(t, s, idea) {
  if (busy.has(s.task)) return
  const at = here, typed = words[s.task], phases = s.phases.length ? picked(s) : [0]
  busy.add(s.task)
  delete refused[s.task]
  draw()
  let id
  const problem = await post('/next', {task: s.task, session: s.session, asked: asked(t, s), tasks: phases.map(phase => ({phase, text: [text(t, s, phase), idea?.also].filter(Boolean).join('\n\n')}))}, said => { id = said })
  if (problem) {
    busy.delete(s.task)
    if (here === at) refused[s.task] = problem
    else say(`${s.name}: ${problem}`)
    load()  // it may have changed elsewhere
    return draw()
  }
  over(s, typed)
  say(phases.length > 1 ? 'Added to the queue, one task for each phase.' : 'Added to the queue.')
  const read = changed()
  if (here === at && !idea) go(taskAt(id))
  else draw()
  await read  // until then the button would look as if it can be pressed again
  busy.delete(s.task)
  draw()
}

/** @param {Task} t @param {Step} s */
async function leave(t, s, idea) {
  if (busy.has(s.task)) return
  const at = here, last = waiting(holder(s.task) || t).length < 2  // `t` may be from before the last one was left
  busy.add(s.task)
  delete refused[s.task]
  draw()
  const problem = await post('/leave', {task: s.task})
  if (problem && here === at) refused[s.task] = problem
  else say(problem || (idea ? 'It is under \u201cBuilt or left\u201d now.' : last ? 'It is under \u201cRecently done\u201d now.' : 'Left. The rest of the group is still offered.'))
  await changed()
  busy.delete(s.task)
  draw()
}

const soft = (...text) => el('p', {className: 'small soft'}, text)
const mono = file => el('span', {className: 'mono'}, file)
const taskLink = (s, t) => link(`next-${s.task}-${t.id}`, taskAt(t.id), {className: 'link'}, t.name)
export const headId = s => `next-${s.task}`

/** @param {Task} t @param {Step} s */
function decision(t, s, c) {
  const [name, tone, what] = MARKS[c.mark], wants = c.mark === 'change' || c.mark === 'task'
  return el('li', {}, link(`d-${s.task}-${c.n}`, decisionsAt(t.id, c.n), {className: 'line decided-line'}, el('span', {className: `mark ${tone}`}, icon(what)),
    el('span', {className: 'grow'}, el('b', {}, c.d.what), el('span', {className: `under small ${c.mark === 'change' ? 'amber' : 'soft'}`, dir: 'auto'}, wants ? `${c.late && c.mark === 'change' ? 'Its session made this after the merge, so it isn\u2019t on main. ' : ''}You want: ${c.want}` : c.d.why)), el('span', {className: `word ${tone}`}, name), icon('go')))
}

/** @param {Step} s */
function phases(s) {
  return el('fieldset', {className: 'phases'}, el('legend', {}, 'Its phases'), s.phases.map((p, i) => el('label', {className: 'choice'},
    el('input', {type: 'checkbox', className: 'tick', id: `phase-${s.task}-${i + 1}`, checked: !off[s.task]?.has(i + 1), onchange: e => {
      const out = off[s.task] ??= new Set()
      e.currentTarget.checked ? out.delete(i + 1) : out.add(i + 1)
      draw()
    }}), el('span', {}, p))),
  soft(`One task and one PR for each. ${queue.form.stack ? 'Each starts from the PR of the one before it, once that is done.' : 'Each waits until the one before it is merged.'}`))
}

// What a later review did to the file, as far as it is known.
/** @param {Step} s */
const changedLater = s => s.later ? el('p', {className: 'small amber'}, '\u201c', taskLink(s, s.later), '\u201d changed this PR later, so the file may say something else by now.') : null

// The button with what belongs to it. Only the panel has a way to the form.
/** @param {Task} t @param {Step} s */
function acting(t, s, form = true, idea = null) {
  const n = mine(t, s, 'change').length, far = progress(t, s.numbers), chosen = queue.form.chosen, count = s.phases.length ? picked(s).length : 1, many = count > 1
  const blind = unread(s), stuck = busy.has(s.task), cant = !count || blind || stuck, held = s.waits.reduce((sum, w) => sum + w.n, 0)
  return [
    !blind ? null : !s.unread && checking() ? soft('Reading what you said of its decisions\u2026') : el('p', {className: 'small red', role: 'alert'}, 'What you said of its decisions can\u2019t be read now. The button is back once it can.'),
    refused[s.task] ? el('p', {className: 'small red', role: 'alert'}, refused[s.task]) : null,
    held ? el('p', {className: 'small amber'}, `${several(held, 'change')} ${held === 1 ? 'is' : 'are'} in `, and(s.waits.map(w => ['\u201c', taskLink(s, w), '\u201d'])), `. The ${s.type} waits until ${s.waits.length > 1 ? 'those are' : 'that is'} merged.`) : null,
    el('div', {className: 'row'}, el('button', {className: 'act', id: `queue-next-${s.task}`, ariaDisabled: cant ? 'true' : null, onclick: () => cant ? null : add(t, s, idea)},
      stuck ? 'One moment\u2026' : !count ? 'Tick a phase first' : `${verb(s)}${many ? `, ${count} tasks` : ''}${n ? ` with ${several(n, 'change')}` : ''}`),
    form && count === 1 && !blind ? link(`form-${s.task}`, nextAt(s.task), {className: 'key'}, 'Open it in the form') : null, idea?.more,
    s.left ? null : el('button', {className: 'key', id: `leave-${s.task}`, ariaDisabled: stuck ? 'true' : null, onclick: () => leave(t, s, idea)}, 'Leave it')),
    soft(`${many ? 'They run' : 'It runs'} with ${upper(chosen.model)}, ${chosen.effort} effort, when ${many ? 'they\u2019re' : 'it\u2019s'} next. ${n && far?.open ? 'What is still open stays as the file has it. ' : ''}You can remove ${many ? 'them' : 'it'} again.`)]
}

// The offer itself.
/** @param {Task} t @param {Step} s */
function offer(t, s, heading) {
  const far = progress(t, s.numbers)
  return panel('next', el('div', {className: 'head'}, heading, s.numbers.length && far ? el('span', {className: 'push'}, link(`far-${s.task}`, far.to, {}, far.label)) : null),
    el('div', {className: 'body stack'}, el('p', {}, `You approved this ${s.from} by merging it. Its worker decided ${s.numbers.length ? 'the following without you. Open one to change it, or to ask about it.' : 'nothing without you.'}`),
      changedLater(s)),
    s.numbers.length ? el('ul', {className: 'lines'}, mine(t, s, ...Object.keys(MARKS)).map(c => decision(t, s, c))) : null,
    el('div', {className: 'body stack', style: 'gap:16px'}, s.phases.length ? phases(s) : null,
      el('div', {className: 'field'}, el('label', {htmlFor: `more-${s.task}`}, 'Anything else it should know'),
        el('textarea', {id: `more-${s.task}`, rows: 2, dir: 'auto', value: words[s.task] || '', placeholder: s.from === 'spec' ? 'Such as: keep the menu as it is on phones' : 'Such as: I want the link, not the account', oninput: e => { words[s.task] = e.currentTarget.value }})),
      acting(t, s)))
}

// What the unfolded row of the queue shows of each offer: the same in short. The decisions are on their cards, and the rest on the screen.
/** @param {Task} t @param {Step} s @param {any} [idea] */
const inBrief = (t, s, idea) => {
  const n = mine(t, s, 'change').length, more = (words[s.task] || '').trim()
  return el('div', {className: 'stack'}, t.group ? el('p', {className: 'label'}, s.name) : null, changedLater(s), s.phases.length ? phases(s) : null,
    n ? el('p', {className: 'small'}, link(`changes-${s.task}`, decisionsAt(t.id), {className: 'link'}, several(n, 'change')), ` ${n === 1 ? 'goes' : 'go'} into ${t.group ? 'it' : `its ${s.type}`}.`) : null,
    more ? el('p', {className: 'small soft', dir: 'auto'}, `Also: ${more}`) : null, acting(t, s, false, idea))
}
/** @param {Task} t */
export const nextFront = t => waiting(t).map(s => inBrief(t, s))
// The same for a file among the ideas. Nothing until the queue has its task.
export function forIdea(id, idea) {
  const t = holder(id), s = t && offered(t).find(s => s.task === id)
  return s ? {phases: s.phases.length, front: inBrief(t, s, idea)} : null
}

/** @param {Task} t @param {Step} s */
function one(t, s) {
  const heading = el('h2', {id: headId(s), tabIndex: -1}, `Next: ${s.type === 'build' ? 'build it' : 'a spec'}${t.group ? ` \u00b7 ${s.name}` : ''}`)
  const only = (...inside) => panel('', el('div', {className: 'head'}, heading), el('div', {className: 'body stack'}, inside))
  if (s.state === 'offered') return offer(t, s, heading)
  if (s.state === 'queued') {
    const names = s.queued.map(q => q.id), n = mine(t, s, 'task').filter(c => names.includes(c.task.id)).length, many = names.length
    return only(el('p', {}, 'Queued as ', and(s.queued.map(q => taskLink(s, q))), `${n ? `, with ${several(n, 'change')}` : ''}.`),
      soft([s.queued.some(q => q.over) ? '' : `If you remove ${many > 2 ? 'all of them' : many > 1 ? 'both' : 'that task'}, you can queue ${many > 1 ? 'them' : 'it'} here again.`,  // a finished one can't be removed
        s.phases.length > many ? 'For another phase, add a task.' : ''].filter(Boolean).join(' ')))
  }
  if (s.state === 'gone') return only(el('p', {}, mono(s.file), ` isn\u2019t on main any more, so there is nothing to ${s.type === 'build' ? 'build' : 'write a spec for'} from here.`), soft('If it was moved, add a task with its new path.'))
  if (checking() || asking) return only(soft('Reading main\u2026'))  // also right after "Merge", until the queue is read again
  return s.state !== 'reading' ? null : only(el('p', {}, 'Main wasn\u2019t fetched since the merge, so it can\u2019t be told whether ', mono(s.file), ' is there.'),
    el('div', {className: 'row'}, el('button', {className: 'key', id: `read-${s.task}`, onclick: () => check(t.id)}, 'Check again')))
}
/** @param {Task} t */
export const nextPanels = t => t.how === 'merged' ? (t.next || []).map(s => one(t, s)) : null
