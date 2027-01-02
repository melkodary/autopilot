// What is being done now and what came of it, and what is typed and not sent yet. Both outlive their screen.
import {Store, keep, kept} from './lib/store'
import type {Task} from './api/server'

type Flags = Record<string, true>
type Texts = Record<string, string>

export const doing = new Store({
  busy: {} as Flags, refused: {} as Texts,  // the tasks something is being done with, and why something was refused
  starting: {} as Record<string, Task>,  // the tasks that “Run now” was pressed on, until the queue shows them as running
  merging: {} as Flags, both: {} as Flags,  // the tasks whose PRs are being merged, alone or together with others
  solving: {} as Flags,  // the tasks whose conflicts are being sent to their sessions, until the queue shows them
  notMerged: {} as Texts, merged: {} as Record<string, [tone: string, text: string, name: string]>,  // why it wasn't merged, and what is said of one that just was
  adding: {} as Flags, notAdded: {} as Texts,  // the same for the next steps of finished tasks
  ideas: {} as Flags, notIdeas: {} as Texts,
  saving: {} as Record<string, {value: unknown}>, notSaved: {} as Texts,  // what is on its way for each setting, and why a mark was refused
  making: {} as Flags,  // the ready-made tasks that are being queued
  made: null as {id: string, of: string, name: string, repo: string, runs?: true} | null, notMade: '',  // the one that was queued last, as the line under them says, and why one wasn't. `runs` is once it was too late to undo it
  changing: {} as Flags,  // the ready-made tasks that are being removed or opened. `put back` is for all that were removed
  letting: {} as Flags,  // the sessions that are being let go on
  sending: {} as Flags, notSent: {} as Texts,  // the tasks whose changes are being sent, and why they weren't
  notDecided: {} as Texts, notAsked: {} as Texts,  // the same for one decision: the name is its session and number
  telling: {} as Flags, notTold: {} as Texts,  // the sessions a note is being sent to or taken back from, and why it wasn't
  asked: {} as Record<string, {q: string, at: number, again?: number}>  // what is on its way to the session, for each decision
})

/** What was refused is said until you go elsewhere or unfold something. With `leaving` it is another screen. */
export function forget(leaving: boolean) {
  const there = (id: string) => !leaving && !!document.getElementById(`stack-${id}`)  // its head is still on the screen
  const left = Object.fromEntries(Object.entries(doing.get('notMerged')).filter(([id]) => there(id)))
  doing.set({refused: {}, notMerged: left, notAdded: {}, notIdeas: {}, ...leaving ? {made: null, notMade: '', merged: {}, notSaved: {}, notDecided: {}, notAsked: {}, notSent: {}, notTold: {}} : {}})
}

export const drafts = new Store({
  answers: {} as Texts,  // {task: what the owner typed about a conflict that was left to them}
  told: {} as Texts,  // {task, when its last run ended, and whether its session goes on: what that or the new one is told}
  replies: {} as Texts,  // {task, and when it asked: what is typed as the answer to its question}
  next: {} as Texts, off: {} as Record<string, number[]>,  // {task: what was typed for the next one} and {task: the phases that aren't ticked}, until it is queued
  notes: {} as Texts,  // {session of a running task: the note that is typed for it}
  marks: {} as Texts,  // {setting: what is typed in the field of a mark}
  settings: {} as Record<string, unknown>,  // {setting: what it was changed to}
  words: {} as Texts, back: {} as Texts,  // {decision: what is typed under it} and {decision: the words of theirs that were put back there}
  edits: {} as Texts  // {decision: what it is being changed to}
})

/** Once a task has left "Needs you", what was typed about its last run can't be sent any more. */
export function forgetTold(id: string) {
  for (const all of ['told', 'replies'] as const) for (const key of Object.keys(drafts.get(all))) if (key.startsWith(`${id} `)) drafts.put(all, key)
}

/** What was unfolded, and the tab that was chosen for each task. They stay over a reload. */
export const view = new Store({unfolded: kept<string>('unfolded'), tabs: kept<Texts>('tabs') ?? {}, folds: {} as Record<string, boolean>,
  live: null as string | null})  // the running task that the panel on the queue is about, once one was chosen
export function unfold(id: string | null) {
  view.set({unfolded: id})
  keep('unfolded', id)
}
export function chooseTab(of: string, what: string) {
  view.put('tabs', of, what)
  keep('tabs', view.get('tabs'))
}

/** What is typed or changed and not sent yet. The page keeps it until then, and asks before it is left. */
const unsent: (() => boolean)[] = [
  () => [drafts.get('answers'), drafts.get('told'), drafts.get('replies')].some(all => Object.values(all).some(w => w.trim())),
  () => Object.keys(drafts.get('marks')).length + Object.keys(drafts.get('settings')).length > 0
]
/** Adds something else that may not be sent yet. */
export const mayBeUnsent = (is: () => boolean) => { unsent.push(is) }
addEventListener('beforeunload', e => { if (unsent.some(is => is())) e.preventDefault() })
