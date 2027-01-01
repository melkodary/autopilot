// Changes that were sent to the session of a finished task, or its conflicts: what becomes of them, and their buttons.
import type {ReactNode} from 'react'
import {countdown, running, useProgram, useQueue} from '../api/queries'
import type {Program, Queue} from '../api/server'
import {changesAt} from '../lib/place'
import {clock, several, since} from '../lib/text'
import {Small, To} from './Basics'
import type {Decided} from './decisions'
import {PrLink, MockupButton} from './Report'
import {PauseButton, RunButton, TakeBack, TaskRefusal, goOn, useNextTo} from './TaskButtons'

export type SentTask = Decided & {sent?: {n: number, conflict: boolean, failed: boolean, error: string}, hindered?: {kind: string, text: string} | null}
/** Whether only a new task can make the changes: the session can't go on. Else what stands in the way is for the owner to solve. */
export const isAnew = (t: SentTask) => !!t.hindered && t.hindered.kind !== 'switch'

/** Where the changes can still go: what the page says of it, and how the new task begins. */
export function placeOf(t: SentTask, queue: Queue | null): [says: string, begins: string] {
  const became = ({merged: 'merged', closed: 'closed'} as Record<string, string>)[t.hindered?.kind ?? ''] || queue?.became[t.id]
  if (!became) return ['Reading the queue…', '']
  if ('only_report' in t && t.only_report) return ['A new task makes these changes.', 'An earlier task answered with a report only, and changed no files. Make these changes to its answer.']
  if (isAnew(t) && became === 'open') return [`${t.hindered!.text}. A new task can still make these changes${t.pr ? ' in the same PR' : ''}.`, t.pr ? 'Make these changes in this PR, on its own branch.' : `Make these changes on the branch ${t.branch}, which has no PR.`]
  if (t.pr) return ({merged: ['The PR is merged, so these need a PR of their own.', 'This PR is merged. Make these changes in a new PR.'],
    closed: ['The PR was closed without a merge. A new task can start from its branch, and open a new PR.', 'This PR was closed. Start from its branch, make these changes, and open a new PR.'],
    open: ['A new task makes these changes in the same PR.', 'Make these changes in this PR, on its own branch.']} as Record<string, [string, string]>)[became]
  return became === 'open' && t.branch ? ['A new task makes these changes on the same branch.', `Make these changes on the branch ${t.branch}, which has no PR.`]
    : ['A new task makes these changes.', became === 'merged' ? 'The work this is about is merged. Make these changes on top of it.' : 'Make these changes.']
}

/** When changes that wait are made, or the conflicts solved. */
function starts(t: SentTask, queue: Queue, program: Program | null) {
  const it = t.sent?.conflict, now = it ? 'Resolve them now' : 'Make them now', [they, wait, go, start] = it ? ['It', 'waits', 'goes', 'starts'] : ['They', 'wait', 'go', 'start'], list = running(queue)
  if (!program?.on) return `${they} ${wait} until you press “${now}”: autopilot isn’t set up to start tasks by itself.`
  if (!program.auto) return `Autopilot is switched off, so ${they.toLowerCase()} ${wait} until you switch it on or press “${now}”.`
  if (list.length) return `${they} ${go} once ${list.length > 1 ? 'the running tasks have' : `“${list[0].name}” has`} ended, before new tasks.`
  return countdown(program) ? `${they} ${start} ${countdown(program)}, before new tasks.` : `${they} ${go} before new tasks.${program.kind === 'waiting' ? ` ${program.text}.` : ''}`
}

/** What is said of changes that wait, are being made or are paused, and the same for solving conflicts. */
export function useSent(t: SentTask): {state: string, name: string, text: string, tools: ReactNode, foot: ReactNode} {
  const queue = useQueue()!, program = useProgram(), nextTo = useNextTo(t), run = running(queue).find(r => r.id === t.id), paused = queue.paused.find(p => p.id === t.id), it = !!t.sent?.conflict, refusal = <TaskRefusal id={t.id} />
  if (run) return {state: run.pausing ? 'Pausing' : 'Running', name: it ? 'Its conflicts are being resolved' : 'Your changes are being made', text: `Started at ${clock(run.from)}, ${since(run.from)} ago. The same session${t.pr ? ', in the same PR' : ''}.`, tools: <><PauseButton t={run} />{refusal}</>,
    foot: nextTo ? <>Runs next to {nextTo}.{goOn(running(queue), t.id)}</> : ''}
  const back = <TakeBack t={t} />
  if (t.hindered) return {state: 'Waiting', name: it ? 'Its conflicts wait' : 'Your changes wait', text: isAnew(t) ? it ? `${t.hindered.text}. Take it back.${['merged', 'closed'].includes(t.hindered.kind) ? '' : ' Then queue a task that links this PR.'}` : placeOf(t, queue)[0] : `${t.hindered.text}. Then ${it ? 'it goes on by itself' : 'they go on by themselves'}.`,
    tools: <>{isAnew(t) && !it ? <To id="queue-changes" to={changesAt(t.id)} className="act">Queue as a new task</To> : null}{back}{refusal}</>, foot: ''}
  const now = <RunButton t={t as never}>{paused ? 'Run now' : it ? 'Resolve them now' : 'Make them now'}</RunButton>, tools = <>{now}{back}{refusal}</>
  if (paused) return {state: 'Paused', name: it ? 'Resolving its conflicts is paused' : 'Your changes are paused', text: `${paused.note}. ${it ? 'It goes' : 'They go'} on ${paused.by_owner ? 'when you press “Run now”' : it ? 'by itself' : 'by themselves'}, in the same session.`, tools,
    foot: it ? 'What it has pushed already stays in the PR.' : t.pr ? 'Taking them back keeps your words. What it has pushed already stays in the PR.' : 'Taking them back keeps your words. What it has committed already stays.'}
  const waiting = queue.waiting.find(p => p.id === t.id)
  return {state: 'Next', name: it ? 'Its conflicts go next' : 'Your changes go next', text: waiting ? `${waiting.note}.` : starts(t, queue, program), tools, foot: t.pr ? 'Until then the PR can’t be merged here.' : ''}
}

/** What becomes of them, in the row and on the screen of the task. `pausing` is whether its Pause is beside it already. */
export function SentOn({t, pausing, open}: {t: SentTask, pausing?: boolean, open?: ReactNode}) {
  const s = useSent(t)
  return <><p>{t.sent?.conflict ? 'Its session was asked to resolve the conflicts of its PR' : `Making ${several(t.sent?.n ?? 0, 'change')} ${t.pr ? 'to its PR' : 'on its branch'}`}. {s.text}</p>
    <div className="row">{pausing ? null : s.tools}<PrLink t={t} className="key" /><MockupButton t={t} />{open}</div>{s.foot ? <Small>{s.foot}</Small> : null}</>
}
