// Adding and editing a task. Each form is made once and keeps what is typed in it until that is sent or discarded.
import {came, editAt, go, here, taskAt} from './address.js'
import {changed, checking, edited, load, marks, queue, trouble} from './data.js'
import {draw} from './deck.js'
import {$, el, icon, link, post, reading, say, title, upper, wrong} from './dom.js'
import {find, member, nextList} from './side.js'
import {NO_TYPE, TYPES} from './types.js'

let adding = null, editing = null, filling = null  // the new task being written, the one edit, and the new task filled in from a finished one
let shown = null  // the one on the screen

const read = (f, k) => f.field[k].type === 'checkbox' ? f.field[k].checked : f.field[k].value
function write(f, k, value) {
  const input = f.field[k]
  if (input instanceof RadioNodeList) for (const one of input) one.checked = one.value === value
  else if (input.type === 'checkbox') input.checked = !!value
  else {
    if (input.options && ![...input.options].some(o => o.value === value)) input.append(new Option(value.split('\n').join(' and '), value))
    input.value = value
  }
}
// The fields that hold something typed or chosen here. A name counts once it isn't the suggested one.
const touched = f => Object.keys(f?.base || {}).filter(k => k === 'name' ? f.named && read(f, k) !== f.base[k] : read(f, k) !== f.base[k])
export const typed = () => [adding, editing, filling].some(f => touched(f).length)
export const fields = () => shown && !shown.id ? {name: read(shown, 'name'), after: read(shown, 'after'), type: read(shown, 'type'), auto_merge: !shown.field.auto_merge.disabled && read(shown, 'auto_merge')} : {}

// Gives every field that wasn't touched here its value, and leaves the others.
function fill(f, values) {
  const mine = touched(f).map(k => [k, read(f, k)])
  f.base = {}
  for (const [k, value] of Object.entries(values)) {
    write(f, k, value)
    f.base[k] = read(f, k)
  }
  for (const [k, value] of mine) write(f, k, value)
}

function choices(f, k, options) {
  const select = f.field[k], value = select.value, label = select.selectedOptions[0]?.text, made = JSON.stringify(options)
  if (select.dataset.made === made) return
  select.dataset.made = made
  select.replaceChildren(...options.map(([value, label]) => new Option(label, value)))
  if (value && !options.some(o => o[0] === value)) select.append(new Option(label, value))  // chosen here, and gone meanwhile
  if (label !== undefined) select.value = value
}

// Only a task in the same repo leaves a branch to start from.
function offerStack(f) {
  const repo = f.id ? queue.edit[f.id]?.repo : read(f, 'repo'), before = read(f, 'after').split('\n')
  const can = queue.form.earlier.some(t => before.includes(t.id) && t.repo === repo)
  f.stack.hidden = !can
  f.field.stack.disabled = !can
  f.waits.textContent = `It waits until that task is done${can && read(f, 'stack') ? '' : ' and merged'}.`
}

function suggestName(f) {
  if (f.id || f.named) return
  if (f.from) return write(f, 'name', f.base.name)
  const said = read(f, 'task').trim()
  const source = read(f, 'sources').trim().split('\n')[0], pr = source.match(/\/pull\/(\d+)/)
  const from = pr ? `review pr ${pr[1]}` : source.replace(/[?#].*$/, '').replace(/\/+$/, '').split('/').pop()
    .replace(/\.\w+$/, '').replace(/^\d{4}-\d\d-\d\d-|-design$/g, '')
  const words = (said || from).normalize('NFKD').replace(/[\u0300-\u036f\u2019']/g, '').match(/[a-z0-9]+/gi) || []  // what a name can hold
  write(f, 'name', words.slice(0, 5).join(' ').slice(0, 50))
}

// The words around the text and the sources fit the chosen type, and so does what has to be filled in. What is typed stays.
function ask(f) {
  const type = read(f, 'type'), words = TYPES[type] || NO_TYPE, old = f.id && !queue.edit[f.id]?.type
  for (const [key, text] of Object.entries({taskLabel: words.ask, taskHint: words.hint, sourcesLabel: words.sources, sourcesHint: words.from})) {
    if (f[key].textContent !== text) f[key].textContent = text
  }
  f.taskHint.hidden = !words.hint
  for (const one of f.field.type) one.required = !old
  // The server writes the text of some types, so only the others have to have one.
  f.field.task.required = !(type === 'build' || type === 'review' || type === 'spec' && read(f, 'sources').trim())
  f.field.sources.required = type === 'build' || type === 'review'
  f.unset.hidden = !old || !!type
  // Only what a task makes on a branch of its own, from main, merges by itself. A group has no such switch.
  f.auto.hidden = f.field.auto_merge.disabled = !['build', 'custom'].includes(type) || !f.field.stack.disabled && read(f, 'stack') || !!f.id && queue.edit[f.id]?.auto_merge === null
}

// The line of the folded section: what is chosen in it.
function chosen(f) {
  const text = k => f.field[k].selectedOptions[0]?.text || '', after = read(f, 'after'), count = after.split('\n').length
  f.said.textContent = `${after ? `After ${count > 1 ? `${count} tasks` : text('after').replace(/, in [^,]*$/, '')}${f.field.stack.disabled || !read(f, 'stack') ? '' : ', before it is merged'}` : 'When it\u2019s next'} \u00b7 ${text('model')}, ${text('effort').toLowerCase()}${f.field.auto_merge.disabled || !read(f, 'auto_merge') ? '' : ' \u00b7 merges by itself'}`
}

function follow(f, name) {  // something was typed or chosen
  if (f.group) return draw()
  if (!name) suggestName(f)
  offerStack(f)
  chosen(f)
  draw()
}

function make(id, from) {
  const f = {id, from, group: !!queue.edit[id]?.group, base: null, named: false, sending: false}, at = k => `f-${k}`
  const field = (k, label, input, ...more) => el('div', {className: 'field'}, el('label', {htmlFor: at(k)}, label), input, more)
  const select = (k, props) => el('select', {id: at(k), name: k, ...props})
  f.taskLabel = el('label', {htmlFor: at('task')})
  f.taskHint = el('span', {className: 'small soft', id: 'h-task'})
  f.sourcesLabel = el('label', {htmlFor: at('sources')})
  f.sourcesHint = el('span', {className: 'small soft', id: 'h-sources'})
  f.unset = el('p', {className: 'small soft', hidden: true}, 'Not set: this task is from before there were types. It runs as it always did, so you don\u2019t have to choose.')
  f.waits = el('span', {className: 'small soft', id: 'h-after'})
  f.stack = el('label', {className: 'choice', hidden: true}, el('input', {type: 'checkbox', className: 'tick', name: 'stack', id: at('stack'), 'aria-describedby': 'h-stack'}), el('span', {}, 'Start before it is merged',
    el('span', {className: 'small soft', id: 'h-stack'}, 'It starts from that task\u2019s PR once it is done. If you then reject that PR, this work may be wasted.')))
  f.auto = el('label', {className: 'choice'}, el('input', {type: 'checkbox', className: 'tick', name: 'auto_merge', id: at('auto'), role: 'switch', 'aria-describedby': 'h-auto'}), el('span', {}, 'Merge by itself',
    el('span', {className: 'small soft', id: 'h-auto'}, 'Merged into main without your review, once no CI check fails or still runs. What the worker reports doesn\u2019t hold it back.')))
  f.place = el('span', {className: 'soft'})
  f.problem = el('p', {className: 'notice bad', role: 'alert', hidden: true})
  f.news = el('div', {className: 'notice', role: 'status', hidden: true})
  f.send = el('button', {className: 'act', id: 'f-send'}, id ? 'Save' : 'Add to the queue')
  f.said = el('span', {className: 'said'})
  // The types are cards at the top. Then what the task is, and folded under it when and how it runs.
  const parts = f.group ? el('div', {className: 'panel body stack fields'},
    field('task', 'What holds for all of them', el('textarea', {id: at('task'), name: 'task', rows: 3, 'aria-describedby': 'h-task', dir: 'auto'}),
      el('span', {className: 'small soft', id: 'h-task'}, 'Optional, such as \u201cThey all change the same menu, so look at it as a whole.\u201d Each task keeps its own text.')),
    el('div', {className: 'some'}, field('model', 'Model', select('model')), field('effort', 'Effort', select('effort'))),
    el('p', {className: 'small soft'}, 'The model and the effort are for the worker that leads them.')) : [
    el('fieldset', {}, el('legend', {className: 'sr'}, 'What kind of task'), el('div', {className: 'types'}, Object.entries(TYPES).map(([key, type]) => el('label', {className: 'type'},
      el('input', {type: 'radio', name: 'type', value: key, id: at(`type-${key}`)}), el('span', {className: `tag ${key}`}, icon(key), type.name), el('span', {className: 'small soft'}, type.gives)))), f.unset),
    el('div', {className: 'panel body stack fields'},
      id ? null : el('div', {className: 'some'}, field('name', 'Name', el('input', {id: at('name'), name: 'name', maxLength: 50, required: true, autocomplete: 'off'})), field('repo', 'Repo', select('repo', {required: true}))),
      el('div', {className: 'field'}, f.taskLabel, el('textarea', {id: at('task'), name: 'task', rows: from ? 15 : 5, 'aria-describedby': 'h-task', dir: 'auto'}), f.taskHint),
      el('div', {className: 'field'}, f.sourcesLabel, el('textarea', {id: at('sources'), name: 'sources', className: 'mono', rows: 2, 'aria-describedby': 'h-sources', spellcheck: false, dir: 'auto'}), f.sourcesHint)),
    el('details', {className: 'panel when'}, el('summary', {className: 'fold', id: 'f-when'}, icon('go', 'turn'), el('span', {className: 'grow'}, 'When and how it runs'), f.said),
      el('div', {className: 'inside'},
        el('div', {className: 'some'}, field('after', 'Run after', select('after', {'aria-describedby': 'h-after'}), f.waits), field('model', 'Model', select('model')), field('effort', 'Effort', select('effort'))),
        f.stack, f.auto))]
  f.form = el('form', {className: 'stack', style: 'gap:16px', onsubmit: e => { e.preventDefault(); submit(f) }, oninput: e => {
    const name = e.target.name === 'name'
    if (name) f.named = e.target.value !== ''
    follow(f, name)
  }},
    f.news, parts,
    id ? el('p', {className: 'small soft'}, f.group ? 'A change gives the group a fresh start, also when it was stuck.' : queue.inside?.[id] ? 'A change gives its whole group a fresh start, also when that was stuck.' : 'A change gives the task a fresh start, also when it was stuck.') : null,
    f.problem,
    el('div', {className: 'row'}, f.send, el('button', {type: 'button', className: 'key', id: 'f-discard', onclick: () => {
      if (id) editing = null
      else if (from) filling = null
      else adding = null
      go(came && came !== here ? came : '#')
    }}, 'Discard'), f.place))
  f.field = f.form.elements
  return f
}

// Gives a form what is known now, without touching what was typed in it.
function renew(f) {
  const q = queue.form, task = f.id && queue.edit[f.id], given = f.from?.give(), title = list => list.map(x => [x, upper(x)])
  if (!f.id) choices(f, 'repo', q.repos.map(r => [r, r]))
  if (!f.group) choices(f, 'after', [['', 'Nothing, run it when it\u2019s next'], ...q.earlier.filter(t => t.id !== f.id).map(t => [t.id, t.name])])
  const best = k => f.group ? [['', `The ${k === 'model' ? 'strongest' : 'highest'} of its tasks${task?.best ? `, now ${upper(task.best[k])}` : ''}`]] : []
  choices(f, 'model', [...best('model'), ...title(task?.model && !q.models.includes(task.model) ? [...q.models, task.model] : q.models)])
  choices(f, 'effort', [...best('effort'), ...title(q.efforts)])
  const {name, repo, stamp, changes, group, best: _, ...values} = f.id ? task || {} : {stamp: JSON.stringify(f.from ? given : [q.repos[0], q.chosen, q.stack]), type: '', task: '', sources: '', after: '', stack: q.stack, model: q.chosen.model, effort: q.chosen.effort, auto_merge: false, ...given}
  const anew = f.id || f.from ? (task || given) && (!f.base || !touched(f).length) : true
  if (anew && stamp !== f.stamp) {
    fill(f, f.id ? values : {repo: repo || q.repos[0], name: name || '', ...values})
    f.stamp = stamp
    f.changes = changes
    suggestName(f)
  }
  if (f.from) {
    f.news.hidden = stamp === f.stamp
    if (!f.news.hidden && !f.news.firstChild) f.news.append(el('span', {className: 'grow'}, 'This is out of date: what it was filled in from is different since you began. What you typed is still here.'),
      el('button', {type: 'button', className: 'key', id: 'f-anew', onclick: () => { filling = null; draw(); ($('f-task') || $('title'))?.focus() }}, 'Drop it and fill it in anew'))
  }
  if (f.id) {
    const other = !task ? 'This task can\u2019t be edited now: it runs, is paused, or is gone. What you typed is still here.'
      : stamp !== f.stamp ? 'The task was changed elsewhere since you began. What you typed is still here, and can\u2019t be saved over the new one just like that.' : ''
    f.news.hidden = !other
    if (f.news.dataset.said !== other) {
      f.news.dataset.said = other
      f.news.replaceChildren(el('span', {className: 'grow'}, other), ...(task && other ? [el('button', {type: 'button', className: 'key', id: 'f-mine', onclick: () => {
        const now = queue.edit[f.id]
        if (!now) return
        fill(f, Object.fromEntries(Object.keys(f.base).map(k => [k, now[k]])))
        f.stamp = now.stamp
        f.problem.hidden = true
        draw()
        f.field.task.focus()
      }}, 'Keep what I typed, take the rest from the new one')] : []))
    }
  } else {
    f.place.textContent = read(f, 'after') ? 'It waits for that task before it gets a place in line.' : `It would be about number ${queue.tonight.length + 1} in line.`
  }
  if (f.group) return
  offerStack(f)
  ask(f)
  chosen(f)
}

async function submit(f) {
  if (f.sending) return
  const all = () => JSON.stringify([...f.field].filter(i => i.name).map(i => read(f, i.name))), sent = all(), from = here, label = f.send.textContent
  let id = f.id
  f.problem.hidden = f.sending = true
  f.send.textContent = f.id ? 'Saving\u2026' : 'Adding\u2026'
  const refused = await post(f.id ? '/edit' : '/add', {...Object.fromEntries(new FormData(f.form)), ...(f.group || f.field.auto_merge.disabled ? {} : {auto_merge: read(f, 'auto_merge')}), ...(f.id ? {id, stamp: f.stamp} : {}), ...(f.from ? {changes: f.changes} : {})}, said => { f.id ? edited(id, said) : id = said })
  f.sending = false
  f.send.textContent = label
  if (refused) {
    f.problem.textContent = refused
    f.problem.hidden = false
    if (f.id) load()  // the file may have changed
    if (here !== from) return say(`Not ${f.id ? 'saved' : 'added'}. ${refused}`)
    return f.problem.scrollIntoView({block: 'center'})
  }
  if (sent === all()) {  // else more was typed since, which isn't sent
    if (f === editing) editing = null
    if (f === adding) adding = null
    if (f === filling) filling = null
    f.from?.added?.()
  }
  say(f.id ? 'Saved.' : 'Added to the queue.')
  changed()
  if (here === from) go(taskAt(id))
  else draw()
}

export function formScreen(id, from) {
  shown = null
  const task = id && (find(id)?.t || member(id)?.m), name = task?.name || queue?.edit[id]?.name || 'A task'
  const trail = id ? [['Queue', '#queue'], [name, taskAt(id)], ['Edit', here]] : [['Add a task', from ? here : '#add']]
  const screen = main => ({trail, main, side: [nextList(id)]})
  if (!queue) return screen(trouble ? wrong('The queue can\u2019t be read now, and a task can\u2019t be written without it.') : reading(id ? 'Edit a task' : 'Add a task', 'Reading the queue\u2026'))
  if (id && editing && editing.id !== id && touched(editing).length) {
    return screen(wrong('You have an edit of another task that isn\u2019t saved. The page keeps one edit at a time.', link('other', editAt(editing.id), {className: 'act'}, 'Go to that edit'),
      el('button', {className: 'key danger', id: 'drop-other', onclick: () => { editing = null; draw(); $('title')?.focus() }}, 'Discard it and edit this one')))
  }
  if (id && !queue.edit[id] && !(editing?.id === id && touched(editing).length)) {
    return screen(checking() ? reading('Edit a task', 'Reading the queue\u2026') : wrong(trouble && !task ? 'The queue can\u2019t be read now, so this task can\u2019t be found.' : task ? 'This task can\u2019t be edited: it runs, is paused, or is done.' : 'That task isn\u2019t in the queue any more, so it can\u2019t be edited.', task ? link('back', taskAt(id), {className: 'key'}, 'See the task') : null))
  }
  if (from && filling && filling.from.at !== from.at && touched(filling).length) {
    return screen(wrong('You are writing another task that was filled in, which isn\u2019t added yet. The page keeps one at a time.', link('other', filling.from.at, {className: 'act'}, 'Go to that task'),
      el('button', {className: 'key danger', id: 'drop-other', onclick: () => { filling = null; draw(); $('title')?.focus() }}, 'Discard it and write this one')))
  }
  if (from && !from.give() && !(filling?.from.at === from.at && touched(filling).length)) {
    return screen(!marks || checking() ? reading('Add a task', 'Reading what you want changed\u2026') : wrong(from.none, link('back', from.back[0], {className: 'key'}, from.back[1])))
  }
  if (id && editing?.id !== id) editing = make(id)
  if (from && filling?.from.at !== from.at) filling = make(null, from)
  if (!id && !from) adding ??= make()
  const f = shown = id ? editing : from ? filling : adding
  renew(f)
  const heading = title(id ? `Edit \u201c${name}\u201d` : 'Add a task')
  return screen([from ? el('div', {className: 'stack'}, heading, el('p', {className: 'soft'}, `${from.says} Nothing is queued until you add it.`)) : heading, f.form])
}
