// The settings that are changed where they show: the quick controls, and the marks on the cards of the limits. Each is sent at once, alone.
import {here} from '../lib/place'
import {say} from '../lib/say'
import {doing, drafts} from '../state'
import {post} from './client'
import {load, settingsNow, settled, useSettings} from './queries'
import type {Setting} from './server'

/** The setting as it is now, with what is on its way or only changed on the settings screen. */
export const asNow = (key: string, settings: Setting[] | null, saving: Record<string, {value: unknown}>, changed: Record<string, unknown>) => {
  const s = settings?.find(s => s.key === key), unsaved = key in changed
  return s && {...s, value: unsaved ? changed[key] : saving[key] ? saving[key].value : s.value, unsaved}
}
export const useSetting = (key: string) => asNow(key, useSettings(), doing.use('saving'), drafts.use('settings'))

let sending: Promise<unknown> = Promise.resolve()
/** One after the other, as whether one is refused may depend on the one before it. `isMark` is whether its refusal shows at its field. */
export function saveSetting(key: string, value: unknown, isMark = false) {
  const mine = {value}, at = isMark ? '/room' : here()
  doing.put('saving', key, mine)
  doing.put('notSaved', key)
  sending = sending.then(async () => {
    const {problem} = await post('/settings', {[key]: value})
    if (!problem) settled({[key]: value})
    if (doing.get('saving')[key] === mine) doing.put('saving', key)
    if (!problem && isMark) {  // a mark may have been refused for what the other one of its limit was
      const limit = key.includes('weekly') ? 'weekly' : '5_hour'
      for (const other of Object.keys(doing.get('notSaved'))) if (other.includes(limit)) doing.put('notSaved', other)
    }
    if (problem && isMark && here() === at) doing.put('notSaved', key, problem)
    if (!problem || !isMark || here() !== at) say(problem ? `Not saved. ${problem}` : 'Saved.')
    if (!problem) void load()
  })
}

/** Sends what was typed in the field of a mark, if that changes it. */
export function commitMark(key: string) {
  const typed = drafts.get('marks')[key]?.trim()
  if (typed === undefined) return
  const value = typed === '' || isNaN(+typed) ? null : +typed
  drafts.put('marks', key)
  if (value !== asNow(key, settingsNow(), doing.get('saving'), drafts.get('settings'))?.value) saveSetting(key, value, true)
  else doing.put('notSaved', key)
}
