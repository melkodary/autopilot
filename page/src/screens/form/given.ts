// What the form of a new task is filled in with: from the changes the owner wants to a finished task, or as the step after one.
import {askedOf, nextAdded, nextText} from '../../api/actions'
import {marksNow} from '../../api/queries'
import type {Night, Queue} from '../../api/server'
import {changesAt, decisionsAt, nextAt, taskAt} from '../../lib/place'
import {asText, finished, goesOn, those} from '../../parts/decisions'
import {placeOf} from '../../parts/Sent'
import {holder, isUnread, offered, picked, stepName} from '../../parts/steps'
import {drafts} from '../../state'

export type Given = {repo: string, name: string, type: string, sources: string, task: string, after?: string, stack?: boolean, changes: object | null}
/** `at` is its address, `back` where it comes from, and `added` is called once it is in the queue. */
export type From = {at: string, given: Given | null, says: string, back: [to: string, name: string], none: string, added?: () => void}

/** Nothing if there is nothing to change. Of a group, `part` tells the changes that can go into a next step from the rest. */
function filled(q: Queue, nights: Night[] | null, id: string, part?: string): Given | null {
  const t = q.became[id] ? finished(q, nights, id) : undefined, goes = t && goesOn(t), list = (t?.cards && goes ? those(t, 'change') : []).filter(c => part === 'next' ? goes!(c) : part === 'rest' ? !goes!(c) : true)
  // Changes to an open PR are a review of it. Anything else is custom.
  return t && list.length ? {repo: t.repo, name: `${t.name.slice(0, 42).trim()} changes`, sources: t.pr || '', type: t.pr && q.became[t.id] === 'open' ? 'review' : 'custom',
    task: `${placeOf(t, q)[1]} They are about decisions its worker made.\n\n${asText(list)}`, changes: {task: id, session: t.cards, asked: Object.fromEntries(list.map(c => [c.n, c.want]))}} : null
}

/** Nothing if this isn't one task that can be queued now. */
function asStep(q: Queue, id: string): Given | null {
  const t = holder(q, id), s = t && offered(t).find(s => s.task === id), ticked = s && picked(s, drafts.get('off'))
  if (!s || isUnread(s) || s.phases.length && ticked!.length !== 1) return null
  const phase = ticked![0], asked = askedOf(t, s)
  return {repo: t.repo, name: `${s.stem.slice(0, 40).trim()} ${phase ? `phase ${phase}` : s.type}`, type: s.type, sources: s.file, task: nextText(t, s, phase),
    ...s.waits.length ? {after: s.waits.map(w => w.id).join('\n'), stack: false} : {}, changes: Object.keys(asked).length ? {task: t.id, session: s.session, asked} : null}
}

export const fromChanges = (q: Queue | null, nights: Night[] | null, id: string, part?: string): From => ({at: changesAt(id, part), given: q && marksNow() && filled(q, nights, id, part), says: 'Filled in from what you want changed.', back: [decisionsAt(id), 'See the decisions'],
  none: 'There is nothing to change here, or it is in a new task already.'})
export const fromNext = (q: Queue | null, id: string): From => ({at: nextAt(id), given: q && asStep(q, id), says: `Filled in from “${stepName(q, id)}”.`, back: [taskAt(id), 'See the task'],
  none: 'This can’t be queued from here now. It may be in the queue already.', added: () => nextAdded(id)})
