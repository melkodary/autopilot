// The settings that are changed where they show: the quick controls, and the marks on the room cards. Each is sent at once, alone.
import {here} from './address.js'
import {load, settings, settled} from './data.js'
import {draw} from './deck.js'
import {el, head, link, panel, post, say, upper} from './dom.js'
import {changes} from './settings.js'

const sent = {}, problems = {}, typed = {}  // what is on its way for each setting, why a field's was refused, and what is typed in a field
let sending = Promise.resolve()

const forget = (of = '') => { for (const id of Object.keys(problems)) if (id.includes(of)) delete problems[id] }
// Going to another screen also leaves the field that is typed in. Not every browser says so.
export function leaveFields() {
  forget()
  for (const id of Object.keys(typed)) setTimeout(() => commit(id.slice('mark-'.length)))
}
export const typedMarks = () => Object.keys(typed).length > 0

// The setting as it is now, with what is on its way or only changed on the settings screen.
export function now(key) {
  const s = settings?.find(s => s.key === key), unsaved = changes().find(c => c.key === key)
  return s && {...s, value: unsaved ? unsaved.read() : sent[key] ? sent[key].value : s.value, unsaved: !!unsaved}
}

// One after the other, as whether one is refused may depend on the one before it.
function save(key, value, field) {
  const mine = sent[key] = {value}, at = field ? '#room' : here
  delete problems[field]
  draw()
  sending = sending.then(async () => {
    const problem = await post('/settings', {[key]: value})
    if (sent[key] === mine) delete sent[key]
    if (!problem) {
      settled({[key]: value})
      if (field) forget(key.includes('weekly') ? 'weekly' : '5_hour')  // a mark may have been refused for what the other one of its limit was
    }
    if (problem && field && here === at) problems[field] = problem
    if (!problem || !field || here !== at) say(problem ? `Not saved. ${problem}` : 'Saved.')
    draw()
    if (!problem) load()
  })
}

const UNSAVED = 'Changed in the settings, not saved yet'
const QUICK = [['features.wait_until_away', 'Wait until I\u2019m away'], ['features.pause_when_back', 'Pause when I\u2019m back'], ['features.stack_by_default', 'Start before the earlier task is merged'],
  ['orchestrator.model', 'Model'], ['orchestrator.effort', 'Effort']]

function control(key, name) {
  const s = now(key)
  if (!s) return null
  const about = {id: `quick-${key}`, disabled: s.unsaved}
  // What it is at is in its attributes too, so that one that was put back is drawn again.
  return el('li', {}, el('label', {className: 'line'}, el('span', {className: 'grow'}, name, s.unsaved ? el('span', {className: 'under small amber'}, UNSAVED) : null),
    s.kind === 'tick' ? el('input', {type: 'checkbox', className: 'tick', role: 'switch', defaultChecked: s.value, ...about, onchange: e => save(key, e.currentTarget.checked)})
      : el('select', {...about, onchange: e => save(key, e.currentTarget.value)}, s.options.map(o => el('option', {value: o, defaultSelected: o === s.value}, upper(o))))))
}
export const quickPanel = () => settings && panel('quick', head('Quick controls', link('all-settings', '#settings', {className: 'push'}, 'All settings')),
  el('ul', {className: 'lines'}, QUICK.map(([key, name]) => control(key, name))))

function commit(key) {
  const id = `mark-${key}`
  if (!(id in typed)) return
  const text = typed[id].trim(), value = text === '' || isNaN(text) ? null : +text
  delete typed[id]
  if (value !== now(key)?.value) return save(key, value, id)
  delete problems[id]
  draw()
}

// A mark on the card of a limit. It is sent when it is left, or with Enter.
export function markField(key, name, className) {
  const s = now(key), id = `mark-${key}`
  if (!s) return null
  return el('label', {className: 'mark-field'}, el('i', {className: `mark-of ${className}`}), el('span', {className: 'soft'}, name),
    el('input', {id, type: 'text', inputMode: 'numeric', autocomplete: 'off', className: 'mono', disabled: s.unsaved, defaultValue: s.value ?? '', value: typed[id] ?? s.value ?? '', 'aria-describedby': problems[id] ? `${id}-problem` : null,
      oninput: e => { typed[id] = e.target.value }, onkeydown: e => { if (e.key === 'Enter') commit(key) },
      // Drawing the page again takes the focus from it for a moment. That isn't leaving it.
      onblur: () => setTimeout(() => { if (document.activeElement?.id !== id) commit(key) })}), el('span', {className: 'soft'}, '%'),
    s.unsaved ? el('span', {className: 'small amber'}, UNSAVED) : null)
}
export const markProblem = key => problems[`mark-${key}`] ? el('p', {className: 'small red', role: 'alert', id: `mark-${key}-problem`}, problems[`mark-${key}`]) : null
