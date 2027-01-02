// What is done with the decisions of a finished task: saying what is wanted, asking the session about one, and sending the changes.
import {alongside, did, question, refusal} from '../../api/actions'
import {post} from '../../api/client'
import {changed, load, marked, marksNow, readMarksOf} from '../../api/queries'
import type {Mark, Marks, Question, Task} from '../../api/server'
import {$, ask, decisionsAt, go, here} from '../../lib/place'
import {say} from '../../lib/say'
import {several} from '../../lib/text'
import {OPEN, answers, markOf, those, waits} from '../../parts/decisions'
import type {SentTask} from '../../parts/Sent'
import {doing, drafts, mayBeUnsent} from '../../state'

/** A decision of a finished task: its name is the session and the number. */
export type At = {t: SentTask, session: string, n: number, key: string}
export const at = (t: SentTask, n: number): At => ({t, session: t.cards!, n, key: `${t.cards}/${n}`})
const markAt = (key: string) => { const i = key.lastIndexOf('/'); return markOf(key.slice(0, i), +key.slice(i + 1)) }

export const talks = (session: string, marks = marksNow()): Question[] => Object.values(marks?.[session] ?? {}).flatMap(m => m.thread ?? [])
export const everyone = (marks: Marks | null) => Object.keys(marks ?? {}).flatMap(session => talks(session, marks))
/** Whether a question to this session isn't answered yet. */
export const isWaiting = (session: string, marks = marksNow()) => talks(session, marks).some(waits)

// In a new task it can't be sent any more, and what was only put back is no news.
mayBeUnsent(() => Object.values(doing.get('asked')).some(a => a.again === undefined)
  || Object.entries(drafts.get('words')).some(([key, words]) => words.trim() && words !== drafts.get('back')[key] && markAt(key).mark !== 'task')
  || Object.entries(drafts.get('edits')).some(([key, words]) => { const {mark, want} = markAt(key); return mark === 'change' && words !== want }))

const body = ({t, session, n}: At) => ({task: t.id, session, number: n})
const typed = (key: string) => drafts.get('words')[key] ?? ''
let busy = false

/** Returns whether it was done. */
export async function decide(c: At, mark: string, want = '', suggested = false) {
  if (busy) return false
  busy = true
  const before = markOf(c.session, c.n), from = here(), d = c.t.decisions[c.n - 1]
  const {problem, said} = await post('/decide', {...body(c), mark, want})
  busy = false
  doing.put('notDecided', c.key, problem || undefined)
  if (problem) {
    if (here() !== from) say(problem)
    void load()  // it may have changed elsewhere
    return false
  }
  drafts.put('edits', c.key)
  const theirs = before.mark === 'change' && before.want !== d.other_way && !answers(before).some(q => q.change === before.want)
  if ((mark !== 'change' || suggested) && theirs && !typed(c.key)) {  // their own words aren't lost
    drafts.put('words', c.key, before.want)
    drafts.put('back', c.key, before.want)
  }
  marked(c.session, JSON.parse(said))
  return true
}

export async function keep(c: At) {
  const kept = markOf(c.session, c.n).mark === 'kept', from = here()
  if (!await decide(c, kept ? 'open' : 'kept') || kept || here() !== from) return
  onward(c)
}

/** To the next decision that is open, or to what you want changed. */
export function onward(c: At) {
  const open = those(c.t, ...OPEN), next = open.find(x => x.n > c.n) ?? open[0]
  go(decisionsAt(c.t.id, next?.n), next ? 'keep' : 'title')
}

export async function own(c: At) {
  const words = typed(c.key)
  if (!words.trim()) return $('want')?.focus()
  if (!await decide(c, 'change', words)) return
  doing.put('notAsked', c.key)
  if (typed(c.key) === words) drafts.put('words', c.key)
}

/** Puts what was typed to the session, or an earlier question once more, or a `quick` one, which leaves the field as it is. */
export async function askSession(c: At, again?: number, quick?: string) {
  const words = quick ?? typed(c.key), from = here(), anew = again === undefined, fromField = anew && quick === undefined
  if (doing.get('asked')[c.key]) return
  if (anew && !words.trim()) return $('want')?.focus()
  doing.put('asked', c.key, {q: words, at: Date.now() / 1000, again})  // shown at once: looking at the usage takes seconds
  doing.put('notAsked', c.key)
  if (fromField) drafts.put('words', c.key)
  const {problem, said} = await post('/ask', {...body(c), ...anew ? {words} : {again}})
  doing.put('asked', c.key)
  if (!problem) return marked(c.session, JSON.parse(said))
  doing.put('notAsked', c.key, problem)
  if (fromField) drafts.put('words', c.key, [words, typed(c.key)].filter(Boolean).join('\n\n'))
  if (here() !== from) say(problem)
}

export async function stopAsking(c: At, place: number) {
  const {problem, said} = await post('/stop-asking', {...body(c), place})
  if (problem) doing.put('notAsked', c.key, problem)
  else marked(c.session, JSON.parse(said))
}

const seeing = new Set<string>()
/** The owner has the card in front of them, so its answers are no news any more. */
export async function saw(c: At, m: Mark) {
  if (seeing.has(c.key) || document.hidden || !answers(m).some(q => !q.seen)) return
  seeing.add(c.key)
  const {problem, said} = await post('/saw', body(c))
  seeing.delete(c.key)
  if (!problem) marked(c.session, JSON.parse(said))
}

// While a question is open, the server is asked for the answer every other second, whatever screen is open.
setInterval(() => {
  if (document.hidden) return
  for (const session of Object.keys(marksNow() ?? {}).filter(s => isWaiting(s))) void (async () => {
    const before = talks(session).filter(waits).map(q => q.place)
    await readMarksOf(session)
    const there = talks(session).find(q => before.includes(q.place) && q.a !== undefined)
    if (there && !document.querySelector(`[data-card="${session}/${there.number}"]`)) say(`The session answered what you asked about decision ${there.number}.`)  // else it is on the screen
  })()
}, 2000)

/** The changes go to the session that made this, now or when it's next. */
export async function send(t: SentTask, now: boolean) {
  if (doing.get('sending')[t.id]) return
  const list = those(t, 'change'), asked = Object.fromEntries(list.map(c => [c.n, c.want])), task = t as unknown as Task
  if (now && !ask(question(task, `Make ${several(list.length, 'change')} to`, 'It goes on in the session that made this, which uses your Claude usage.'))) return
  doing.put('sending', t.id, true)
  if (now) doing.put('starting', t.id, task)
  doing.put('notSent', t.id)
  const at = Date.now(), {problem} = await post('/send', {task: t.id, session: t.cards, asked, now})
  const text = now ? `Your changes are being made now${alongside(t.id)}.` : 'Queued. They go before new tasks.'
  if (problem) {
    refusal('/send', t.id, task.name, at, problem)
    doing.put('notSent', t.id, problem)
  } else did({path: '/send', task: t.id, name: task.name, at, text})
  await changed()  // until then its buttons would look as if they can be pressed again
  doing.put('sending', t.id)
  doing.put('starting', t.id)
}
