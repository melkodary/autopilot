// The switches that only change what the page shows. Each is kept in this browser, and every part that uses one hears of a change.
import {useSyncExternalStore} from 'react'

export const FEATURES = {
  quiet: {label: 'Say when an agent is quiet for 5 minutes', on: true,
    note: 'An agent with nothing new for that long may be stuck, or in a long command. Off, the live panel has no amber warning for it.'},
  beside: {label: 'Live panel beside the queue', on: true,
    note: 'What the running task does, next to the queue. Off, there is no panel and no “Live” buttons there. A task’s own screen keeps it.'},
  keys: {label: 'Keys for actions', on: true,
    note: 'J and K move, Enter opens, G goes to what needs you, 1 and 2 choose, Z undoes, ? lists them. ⌘K works either way.'},
  explained: {label: 'Explanations always shown, not behind ⓘ', on: false, note: 'Every ⓘ is replaced by its text, in small letters under the line.'}
}
export type Feature = keyof typeof FEATURES

const listeners = new Set<() => void>()
const tell = () => { for (const one of listeners) one() }
addEventListener('storage', tell)  // changed in another tab
const subscribe = (one: () => void) => { listeners.add(one); return () => { listeners.delete(one) } }

export const isOn = (name: Feature) => { const kept = localStorage[`feature.${name}`]; return kept ? kept === 'on' : FEATURES[name].on }
export const useFeature = (name: Feature) => useSyncExternalStore(subscribe, () => isOn(name))
export function setFeature(name: Feature, on: boolean) {
  if (on === FEATURES[name].on) localStorage.removeItem(`feature.${name}`)
  else localStorage[`feature.${name}`] = on ? 'on' : 'off'
  tell()
}
