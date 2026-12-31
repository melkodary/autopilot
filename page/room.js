// How much of your Claude plan is used, and where tasks stop starting and pause.
import {settings, usage} from './data.js'
import {el, head, link, panel, title} from './dom.js'
import {nightsList, tiles} from './side.js'

// Where a running task pauses, for the limits that have such a mark.
const pause = l => settings?.find(s => s.key === {five_hour: 'limits.pause_at_5_hour_percent', weekly: 'limits.pause_at_weekly_percent'}[l.key])?.value
const at = percent => `left:min(${percent}%, 100% - 2px)`
const meter = l => el('div', {className: 'meter', ariaHidden: 'true'}, el('i', {style: `width:${Math.min(l.used, 100)}%`}), el('b', {style: at(l.stop)}),
  pause(l) ? el('b', {className: 'pause', style: at(pause(l))}) : null)
const pair = (name, text) => el('div', {className: 'pair'}, el('span', {}, name), el('span', {className: 'mono'}, text))

const missing = () => !usage ? 'Reading usage\u2026' : usage.limits.length ? '' : 'Usage unknown'
const saved = () => usage?.live || !usage?.limits.length ? '' : `Can\u2019t read your usage now. This is from the last run, ${usage.saved}.`

export const roomPanel = () => panel('', head('room-open', '#room', 'Room to run'), el('div', {className: 'body stack'},
  missing() ? el('p', {className: 'soft'}, missing()) : usage.limits.map(l => el('div', {}, pair(l.name, `${l.used}%`), meter(l))),
  saved() ? el('p', {className: 'small soft'}, 'From the last run.') : null))

export const roomScreen = () => ({trail: [['Room to run', '#room']], side: [tiles('room', 'night'), nightsList()], main: [
  el('div', {className: 'wide stack'}, title('Room to run'), el('p', {className: 'soft'}, 'No new task starts past the amber mark. A running task pauses at the red one.'), saved() ? el('p', {}, saved()) : null),
  missing() ? panel('wide body', el('p', {}, usage ? 'Usage unknown. Claude Code can\u2019t say it now, and there is no reading from a last run.' : missing())) : usage.limits.map(l => panel('body stack',
    el('h2', {className: 'label'}, l.name), el('p', {className: 'big mono'}, `${l.used}% used`),
    el('div', {}, el('p', {className: 'pair'}, `Starts below ${l.stop}%${pause(l) ? `, pauses at ${pause(l)}%` : ''}`), meter(l)),
    l.resets ? el('p', {className: 'small soft'}, `Resets ${l.resets}`) : null)),
  el('p', {className: 'wide small soft'}, 'The marks are settings. ', link('marks', '#settings', {className: 'link'}, 'Change them'))]})
