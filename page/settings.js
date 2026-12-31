// The settings.
import {load} from './data.js'
import {$, STOPPED, el, icon, post, say, upper} from './dom.js'

// What each is called, its limits and its default come from settings.py.
const shown = s => s.kind === 'tick' ? (s.default ? 'on' : 'off') : s.kind === 'choice' ? upper(s.default) : s.unit[0] === '$' ? `$${s.default}` : `${s.default}${s.unit === '%' ? '' : ' '}${s.unit}`
let tunes = []
function drawSetting(s) {
  const id = `t-${s.key}`, about = {id, name: s.key, ...(s.note ? {'aria-describedby': `${id}-note`} : {})}
  const input = s.kind === 'tick' ? el('input', {type: 'checkbox', checked: s.value, ...about})
    : s.kind === 'choice' ? el('select', about, s.options.map(o => el('option', {value: o, selected: o === s.value}, upper(o))))
    : el('input', {type: 'number', inputMode: 'decimal', min: s.low, max: s.high, step: s.whole ? 1 : 'any', value: s.value, ...about})
  s.read = () => s.kind === 'tick' ? input.checked : s.kind === 'choice' ? input.value : input.value === '' ? null : +input.value
  const back = el('button', {type: 'button', className: 'plain', onclick: () => {
    if (s.kind === 'tick') input.checked = s.default
    else input.value = s.default
    differs()
    input.focus()
  }}, `Back to the default, ${shown(s)}`)
  const differs = () => { back.hidden = s.read() === s.default }
  input.oninput = differs
  differs()
  return el('div', {className: 'setting'},
    el('div', {}, el('label', {htmlFor: id}, s.label), s.note ? el('small', {id: `${id}-note`}, s.note) : null, back),
    el('div', {className: 'value'}, input, s.kind === 'number' ? el('span', {className: 'small soft'}, s.unit) : null))
}
$('gear').append(icon('settings'))
$('gear').onclick = async () => {
  try {
    const r = await fetch('/settings')
    if (!r.ok) return say(`Can\u2019t read the settings. ${await r.text()}`)
    tunes = await r.json()
  } catch { return say(STOPPED) }
  const groups = [...new Set(tunes.map(s => s.group))]
  $('tunes').replaceChildren(...groups.map(g => el('section', {}, el('h3', {}, g), tunes.filter(s => s.group === g).map(drawSetting))))
  $('t-problem').hidden = true
  if (!$('settings').open) $('settings').showModal()
}
$('t-close').onclick = () => $('settings').close()
$('tune').onsubmit = async event => {
  event.preventDefault()
  const send = $('t-send'), problem = $('t-problem')
  if (send.disabled) return
  const changes = Object.fromEntries(tunes.filter(s => s.read() !== s.value).map(s => [s.key, s.read()]))
  if (!Object.keys(changes).length) return $('settings').close()
  send.disabled = true
  const refused = await post('/settings', changes)
  send.disabled = false
  problem.hidden = !refused
  problem.textContent = refused
  if (refused) return problem.scrollIntoView({block: 'nearest'})
  $('settings').close()
  say('Settings saved.')
  load()
}
