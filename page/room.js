// How much of your Claude plan is used, and where tasks stop starting and pause.
import {brakeBars, brakeDoes} from './brake.js'
import {countdown, program, queue, running, settings, upNext, usage} from './data.js'
import {el, head, icon, link, panel, title} from './dom.js'
import {markField, markProblem} from './quick.js'

// Where tasks stop starting, and where a running one pauses, for the limits whose marks are settings. The one for Fable is not.
const START = {five_hour: 'limits.stop_at_5_hour_percent', weekly: 'limits.stop_at_weekly_percent'}, PAUSE = {five_hour: 'limits.pause_at_5_hour_percent', weekly: 'limits.pause_at_weekly_percent'}
const saved = key => settings?.find(s => s.key === key)?.value
const stop = l => saved(START[l.key]) ?? l.stop, pause = l => saved(PAUSE[l.key])
const at = percent => `left:min(${percent}%, 100% - 2px)`
const meter = (l, className = '') => el('div', {className: `meter ${className}`, ariaHidden: 'true'}, el('i', {style: `width:${Math.min(l.used, 100)}%`}), el('b', {style: at(stop(l))}),
  pause(l) ? el('b', {className: 'pause', style: at(pause(l))}) : null)
const pair = (name, text) => el('p', {className: 'pair'}, el('span', {}, name), el('span', {className: 'mono'}, text))
const marks = l => `Starts below ${stop(l)}%${pause(l) ? `, pauses at ${pause(l)}%` : ''}`

const missing = () => !usage ? 'Reading usage\u2026' : usage.limits.length ? '' : 'Usage unknown'
const last = () => usage?.live || !usage?.limits.length ? '' : `Can\u2019t read your usage now. This is from the last run, ${usage.saved}.`
// The limits that hold new tasks back now. The Fable one only counts while a task that uses Fable is next.
const over = () => (usage?.limits || []).filter(l => l.warning && (l.key !== 'fable' || queue?.fable_next))

const limits = (name, more, under) => panel('', head(name, more), el('div', {className: 'body stack'},
  missing() ? el('p', {className: 'soft'}, missing()) : usage.limits.map(l => el('div', {}, pair(l.name, `${l.used}%${under ? ' used' : ''}`), meter(l), under ? el('p', {className: 'small soft', style: 'margin-top:6px'}, under(l)) : null)),
  last() ? el('p', {className: 'small soft'}, 'From the last run.') : null))

export const roomPanel = () => limits('Room to run', link('room-open', '#room', {className: 'push', ariaLabel: 'Open room to run'}, icon('go')))
// Beside the settings: each limit with its marks, as they are saved.
export const marksPanel = () => limits('Where the marks are now', null, marks)

export const allSettings = () => panel('', link('marks', '#settings', {className: 'line soft'}, el('span', {className: 'grow'}, 'All settings'), icon('go')))

// Whether a task may start now, and if not, what holds it. Green only while the next one counts down or a task runs.
function may() {
  if (!program || !usage) return null
  const many = running().length > 1, them = many ? 'them' : 'it', full = over(), next = upNext(), why = program.text ? `${program.text}.` : ''
  if (running().length) return ['green', many ? `${running().length} tasks run now` : 'A task runs now', `${program.auto ? `The next one starts by itself after ${them}, if every limit is still below its amber mark.` : `Nothing starts by itself after ${them}.`} \u201cRun now\u201d on a task starts it next to ${them}.`]
  if (!program.on) return ['soft', 'Nothing starts by itself', 'Autopilot is not set up to start tasks. \u201cRun now\u201d on a task still starts it.']
  if (!program.auto) return ['soft', 'Nothing starts by itself', `${why || 'Autopilot is switched off.'} \u201cRun now\u201d on a task still starts it.`]
  if (full.length) return ['amber', 'No new task starts now', full.map(l => l.warning).join(' ')]
  if (program.kind !== 'waiting') return ['soft', 'Nothing starts now', why]
  if (!next) return ['soft', 'Nothing is next', why]
  if (countdown()) return ['green', 'A new task may start', `The next one, ${next.name}, starts ${countdown()}.`]
  return ['soft', 'The next task waits', why]
}

function state(l) {
  const paused = pause(l) && l.used >= pause(l)
  if (paused) return ['red', 'A running task pauses']
  if (l.used < stop(l)) return ['green', 'Room for new tasks']
  return l.key === 'fable' ? ['amber', 'No task that uses Fable starts'] : ['amber', 'No new task starts']
}

export function roomScreen() {
  const now = may()
  return {trail: [['Room to run', '#room']],
    side: [now ? panel('body stack', el('p', {className: 'row'}, el('span', {className: `dot ${now[0]}`}), el('b', {style: 'font-weight:600'}, now[1])), now[2] ? el('p', {className: 'soft'}, now[2]) : null) : null,
      brakeDoes(), allSettings()],
    main: [
      el('div', {className: 'stack'}, title('Room to run'), el('p', {className: 'soft'}, 'How much of your Claude plan is used. No new task starts past the ', el('span', {className: 'amber'}, 'amber'), ' mark, and a running task pauses at the ', el('span', {className: 'red'}, 'red'), ' one.'),
        last() ? el('p', {}, last()) : null),
      missing() ? panel('body', el('p', {}, usage ? 'Usage unknown. Claude Code can\u2019t say it now, and there is no reading from a last run.' : missing())) : usage.limits.map(l => panel('lead stack',
        el('div', {className: 'row'}, el('h2', {className: 'grow'}, l.name), el('span', {className: `chip ${state(l)[0]}`}, state(l)[1])),
        el('p', {className: 'row', style: 'align-items:baseline'}, el('span', {className: 'percent'}, `${l.used}%`), el('span', {className: 'soft'}, `used${l.resets ? ` \u00b7 resets ${l.resets}` : ''}`)),
        meter(l, 'thick'),
        el('div', {className: 'row marks'}, markField(START[l.key], 'Start below', '') || el('span', {className: 'soft'}, el('i', {className: 'mark-of'}), `Starts below ${l.stop}%`),
          markField(PAUSE[l.key], 'Pause at', 'pause') || (PAUSE[l.key] ? null : el('span', {className: 'small soft'}, 'A running task is not paused for this limit.'))),
        markProblem(START[l.key]), markProblem(PAUSE[l.key]))),
      brakeBars()]}
}
