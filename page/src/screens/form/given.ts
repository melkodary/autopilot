// What the form of a new task is filled in with: from the changes the owner wants to a finished task, as the step after one, or from a ready-made one.
import {askedOf, nextAdded, nextText} from '../../api/actions'
import {marksNow} from '../../api/queries'
import type {Night, Queue} from '../../api/server'
import {adjustAt, changesAt, decisionsAt, nextAt, taskAt} from '../../lib/place'
import {day} from '../../lib/text'
import {asText, finished, goesOn, those} from '../../parts/decisions'
import {placeOf} from '../../parts/Sent'
import {holder, isUnread, offered, picked, stepName} from '../../parts/steps'
import {drafts} from '../../state'
import {madeOf} from '../../tasks'

export type Given = {repo: string, name: string, type: string, sources: string, task: string, after?: string, stack?: boolean, changes: object | null,
  model?: string, effort?: string, of?: string}  // `of` tells which text of a ready-made one it is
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

/** The day that the name of a task made from a ready-made one ends with, such as “2 jan”. */
export const today = () => day(Date.now()).toLowerCase()
/** For this one time: what comes of it says nothing of the ready-made one. Without a `repo` it gets the first, as a new task does. */
export function fromMade(q: Queue | null, id: string, repo: string): From {
  const m = madeOf(q, id)
  return {at: adjustAt(id), given: m ? {repo: repo || q!.form.repos[0], name: `${m.name} ${today()}`, type: m.type, sources: m.sources, task: m.task, ...m.model ? {model: m.model} : {}, ...m.effort ? {effort: m.effort} : {}, changes: null, of: m.stamp} : null,
    says: `Filled in from “${m?.name ?? id}”.`, back: ['/ready', 'See the ready-made tasks'], none: 'There is no ready-made task at this address, or its file can’t be used.'}
}
