// Adding and editing a task.
import {load, queue} from './data.js'
import {$, el, post, say} from './dom.js'

const form = $('form'), field = form.elements

const STARTS = {
  'Build a spec': 'Build this spec.',
  'Turn an idea into a spec': 'Research this idea and write a spec, with mockups if it has a screen. Don\u2019t build it.\n\nThe idea: ',
  'Review a PR': 'Review this PR and fix the real problems.'}

let editing = null, draft = null  // the task being edited, and what was typed for a new one meanwhile

let named = false  // whether the name was typed, so it is no longer suggested

function suggestName() {
  if (named || editing) return
  const said = Object.values(STARTS).reduce((text, start) => text.replace(start.trim(), ''), field.task.value).trim()
  const source = field.sources.value.trim().split('\n')[0], pr = source.match(/\/pull\/(\d+)/)
  const from = pr ? `review pr ${pr[1]}` : source.replace(/[?#].*$/, '').replace(/\/+$/, '').split('/').pop()
    .replace(/\.\w+$/, '').replace(/^\d{4}-\d\d-\d\d-|-design$/g, '')
  const words = (said || from).normalize('NFKD').replace(/[\u0300-\u036f\u2019']/g, '').match(/[a-z0-9]+/gi) || []  // what a name can hold
  field.name.value = words.slice(0, 5).join(' ').slice(0, 50)
}

function start(text) {
  const own = Object.values(STARTS).reduce((now, s) => now.startsWith(s.trim()) ? now.slice(s.trim().length) : now, field.task.value.trim()).trim()
  field.task.value = own ? text + (text.endsWith(' ') ? '' : '\n') + own : text
  suggestName();
  (text.endsWith(' ') ? field.task : field.sources).focus()
}

function choices(select, options, chosen) {
  const kept = select.value
  select.replaceChildren(...options.map(([value, label]) => el('option', {value, defaultSelected: value === chosen}, label)))
  select.value = options.some(([value]) => kept && value === kept) ? kept : chosen
}

const typed = () => Object.fromEntries([...field].filter(f => f.name).map(f => [f.name, f.type === 'checkbox' ? f.checked : f.value]))

function fill(values) {
  form.reset()
  for (const [name, value] of Object.entries(values || {})) {
    if (field[name]?.type === 'checkbox') field[name].checked = !!value
    else if (value && field[name]) field[name].value = value
  }
  offerStack()
}

// Only a task in the same repo leaves a branch to start from.
function offerStack() {
  const repo = editing ? queue.edit[editing.id]?.repo : field.repo.value, before = field.after.value.split('\n')
  const can = queue.form.earlier.some(t => before.includes(t.id) && t.repo === repo)
  $('stack').hidden = !can
  field.stack.disabled = !can
  $('h-after').textContent = `It waits until that task is done${can && field.stack.checked ? '' : ' and merged'}.`
}

export function openForm(id) {
  const task = id && queue.edit[id], kept = editing
  const same = kept ? kept.id === id && kept.stamp === task.stamp : !id  // reopened, so what was typed stays
  if (!same && !kept) draft = typed()
  editing = id ? {id, stamp: task.stamp} : null
  $('add-title').textContent = id ? `Edit \u201c${task.name}\u201d` : 'Add a task'
  $('f-send').textContent = id ? 'Save' : 'Add to the queue'
  $('f-note').hidden = !id
  if (!same) $('f-problem').hidden = true
  for (const e of form.querySelectorAll('[data-new]')) {
    e.hidden = !!id
    for (const input of e.querySelectorAll('input,select')) input.disabled = !!id
  }
  const f = queue.form, title = list => list.map(x => [x, x[0].toUpperCase() + x.slice(1)])
  choices(field.repo, f.repos.map(r => [r, r]), f.repos[0])
  const after = [['', 'Nothing, run it when it\u2019s next'], ...f.earlier.filter(t => t.id !== id).map(t => [t.id, t.name])]
  // What it waits for now may be merged already, or be several tasks.
  if (task && !after.some(([value]) => value === task.after)) after.push([task.after, task.after.split('\n').join(' and ')])
  choices(field.after, after, '')
  choices(field.model, title(task && !f.models.includes(task.model) ? [...f.models, task.model] : f.models), f.chosen.model)
  choices(field.effort, title(f.efforts), f.chosen.effort)
  field.stack.defaultChecked = f.stack  // it follows this until it is ticked or cleared by hand
  if (!same) fill(task || draft)
  offerStack()
  $('add').showModal()
}

export const addButton = $('add-task')
addButton.onclick = () => openForm()
document.querySelector('.starts').append(...Object.entries(STARTS).map(([label, text]) =>
  el('button', {type: 'button', onclick: () => start(text)}, label)))
field.task.oninput = field.sources.oninput = suggestName
field.repo.onchange = field.after.onchange = field.stack.onchange = offerStack
field.name.oninput = () => { named = field.name.value !== '' }
$('f-close').onclick = () => $('add').close()  // what was typed stays for next time
form.onsubmit = async event => {
  event.preventDefault()
  const problem = $('f-problem'), send = $('f-send')
  if (send.disabled) return
  problem.hidden = send.disabled = true
  const label = send.textContent, sent = editing
  send.textContent = sent ? 'Saving\u2026' : 'Adding\u2026'
  const refused = await post(sent ? '/edit' : '/add', {...Object.fromEntries(new FormData(form)), ...sent})
  send.disabled = false
  send.textContent = label
  if (refused) {
    problem.textContent = refused
    problem.hidden = false
    return problem.scrollIntoView({block: 'nearest'})
  }
  $('add').close()
  if (sent) {
    editing = null
    fill(draft)
  } else {
    form.reset()
    named = false
  }
  say(sent ? 'Saved.' : 'Added to the queue.')
  if (!sent) addButton.focus()
  load()
}
