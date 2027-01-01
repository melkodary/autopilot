// The settings.
import {came, go, here} from './address.js'
import {load, settings, settled, unread} from './data.js'
import {el, head, panel, post, reading, say, several, title, upper, wrong} from './dom.js'
import {marksPanel} from './room.js'

// What each is called, its limits and its default come from settings.py.
const shown = s => s.kind === 'tick' ? (s.default ? 'on' : 'off') : s.kind === 'choice' ? upper(s.default) : s.unit[0] === '$' ? `$${s.default}` : `${s.default}${s.unit === '%' ? '' : ' '}${s.unit}`
let tunes = [], given = ''  // the settings as they were first read, with their fields
let sending = false

export const changes = () => tunes.filter(s => s.read() !== s.value)

const groups = el('div', {className: 'stack', style: 'gap:16px'}), problem = el('p', {className: 'notice bad', role: 'alert', hidden: true}), count = el('span', {className: 'grow amber', role: 'status'})
const send = el('button', {className: 'act', id: 'save'}, 'Save settings')
const foot = el('div', {className: 'foot', hidden: true}, count, el('button', {type: 'button', className: 'key', id: 'discard', onclick: () => {
  tunes.forEach(s => s.write(s.value))
  leave()
}}, 'Discard'), send)
const form = el('form', {className: 'stack', style: 'gap:16px', noValidate: true, onsubmit: save}, groups, problem, foot)

function differs() {
  const n = changes().length
  for (const s of tunes) {
    s.row.classList.toggle('changed', s.read() !== s.value)
    s.back.hidden = s.read() === s.default
  }
  foot.hidden = !n
  count.textContent = `${several(n, 'change')}, not saved yet`
  if (!n) problem.hidden = true
}

function drawSetting(s) {
  const id = `t-${s.key}`, about = {id, name: s.key, 'aria-describedby': s.note ? `${id}-note` : null, oninput: differs}
  const input = s.kind === 'tick' ? el('input', {type: 'checkbox', className: 'tick', ...about})
    : s.kind === 'choice' ? el('select', about, s.options.map(o => el('option', {value: o}, upper(o))))
    : el('input', {type: 'number', inputMode: 'decimal', min: s.low, max: s.high, step: s.whole ? 1 : 'any', ...about})
  s.read = () => s.kind === 'tick' ? input.checked : s.kind === 'choice' ? input.value : input.value === '' ? null : +input.value
  s.write = value => { s.kind === 'tick' ? input.checked = value : input.value = value }
  s.back = el('button', {type: 'button', className: 'link small', id: `${id}-back`, onclick: () => { s.write(s.default); differs(); input.focus() }}, `Back to the default, ${shown(s)}`)
  s.row = el('div', {className: 'setting'},
    el('div', {}, el('label', {htmlFor: id}, s.label), s.note ? el('p', {className: 'small soft', id: `${id}-note`}, s.note) : null, s.back),
    el('div', {className: 'value'}, input, s.kind === 'number' ? el('span', {className: 'small soft'}, s.unit) : null))
  s.write(s.value)
  return s.row
}

function leave() {
  problem.hidden = true
  differs()
  if (here === '#settings') go(came || '#')
}

async function save(event) {
  event.preventDefault()
  const sent = changes().map(s => [s, s.read()])
  if (sending || !sent.length) return
  sending = true
  const refused = await post('/settings', Object.fromEntries(sent.map(([s, value]) => [s.key, value])))
  sending = false
  problem.hidden = !refused
  problem.textContent = refused
  if (refused && here !== '#settings') return say(`Not saved. ${refused}`)
  if (refused) return problem.scrollIntoView({block: 'center'})
  for (const [s, value] of sent) s.value = value  // what was changed since then is still a change
  say('Settings saved.')
  settled(Object.fromEntries(sent.map(([s, value]) => [s.key, value])))
  leave()
  load()
}

export function settingsScreen() {
  const screen = main => ({trail: [['Settings', '#settings']], main, side: [marksPanel()]})
  if (!changes().length) {
    if (!settings) return screen(unread ? wrong(`The settings can\u2019t be read. ${unread}`) : reading('Settings', 'Reading the settings\u2026'))
    if (given !== JSON.stringify(settings)) {
      given = JSON.stringify(settings)
      tunes = settings.map(s => ({...s}))
      groups.replaceChildren(...[...new Set(tunes.map(s => s.group))].map(g => panel('', head(g, el('span', {className: 'soft push'}, several(tunes.filter(s => s.group === g).length, 'setting'))), tunes.filter(s => s.group === g).map(drawSetting))))
      differs()
    }
  } else if (settings && given !== JSON.stringify(settings)) {  // one was saved elsewhere, and what is changed here stays
    given = JSON.stringify(settings)
    for (const s of tunes) {
      const {value} = settings.find(x => x.key === s.key), same = s.read() === s.value
      s.value = value
      if (same && s.read() !== value) s.write(value)
    }
    differs()
  }
  return screen([el('div', {className: 'stack'}, title('Settings'), el('p', {className: 'soft'}, 'A task that runs now keeps the settings it started with.')), form])
}
