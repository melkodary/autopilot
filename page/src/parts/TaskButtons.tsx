// The buttons of a task, the same wherever it shows.
import type {ComponentProps, ReactNode} from 'react'
import {act, beside, mergeByItself, move, runNow, stopNow} from '../api/actions'
import {useProgram, useQueue, useRunning} from '../api/queries'
import type {Member, Run, Task} from '../api/server'
import {ask, editAt, taskAt} from '../lib/place'
import {doing} from '../state'
import {sentFirst} from '../tasks'
import {Button, Refusal, To, between} from './Basics'
import {Icon, type IconName} from './Icon'

type One = {id: string, name: string}
/** Why the last button of this task was refused. */
export const TaskRefusal = ({id}: {id: string}) => <Refusal text={doing.use('refused')[id]} className="refusal" />

/** `off` by itself while something is being done with the task. */
export function TaskButton({what, t, className = 'key', children, ...props}: {what: IconName, t: {id: string}} & ComponentProps<'button'>) {
  const busy = !!doing.use('busy')[t.id]
  return <Button className={className} id={`${what}-${t.id}`} off={busy} {...props}><Icon what={what} />{children}</Button>
}
/** `place` tells it apart where a task has two on one screen. */
export function PauseButton({t, place = ''}: {t: One & Pick<Run, 'asked' | 'pausing' | 'stopping'>, place?: string}) {
  if (t.stopping) return null
  const label = t.asked ? 'Don’t pause' : t.pausing ? 'Keep it paused' : 'Pause'
  return <TaskButton what="pause" t={t} id={`${place}pause-${t.id}`} aria-label={`${label}: ${t.name}`} onClick={() => act('/pause', t.id, !t.asked)}>{label}</TaskButton>
}
/** Ends it at once. */
export const StopButton = ({t}: {t: Run}) => t.stopping ? <Button className="key" id={`stop-${t.id}`} off><Icon what="spin" className="spin" />Stopping…</Button>
  : <TaskButton what="stop" t={t} className="key danger" aria-label={`Stop now: ${t.name}`} onClick={() => stopNow(t)}>Stop now</TaskButton>
/** What a running task is said to do. */
export const runWord = (t: Run) => t.stopping ? 'Stopping' : t.pausing ? 'Pausing' : 'Running'
/** Whether its PR merges by itself. */
export function MergeSwitch({t}: {t: {id: string, name: string, auto_merge?: boolean, can_merge?: boolean}}) {
  const on = !!t.auto_merge
  return t.can_merge ? <TaskButton what="auto" t={t} aria-pressed={on} aria-label={`Merge by itself: ${t.name}`}
    title="Merged into main without your review, once no CI check fails or still runs." onClick={() => mergeByItself(t, !on)}>Merge by itself</TaskButton> : null
}
export const Spinning = ({id, children}: {id: string, children: ReactNode}) => <Button className="act" id={`run-${id}`} off><Icon what="spin" className="spin" />{children}</Button>
export function RunButton({t, className = 'act', children = 'Run now'}: {t: Task, className?: string, children?: ReactNode}) {
  const starting = !!doing.use('starting')[t.id], busy = !!doing.use('busy')[t.id]
  return starting ? <Spinning id={t.id}>Starting…</Spinning> : <Button className={className} id={`run-${t.id}`} off={busy} onClick={() => runNow(t)}><Icon what="run" />{children}</Button>
}
/** Of changes that were sent. */
export const TakeBack = ({t}: {t: {id: string, sent?: {conflict: boolean}}}) => <TaskButton what="back" t={t} onClick={() => act('/take-back', t.id)}>{t.sent?.conflict ? 'Take it back' : 'Take them back'}</TaskButton>
/** Of a group. */
export const BreakUp = ({t}: {t: One & {by_owner?: boolean}}) => <TaskButton what="apart" t={t} onClick={() => {
  if (t.by_owner !== undefined && !ask(`Break up “${t.name}”?\n\nIt gives up the paused session. Its branch stays, and the tasks start again on their own.`)) return
  void act('/ungroup', t.id)
}}>Break up</TaskButton>
export const Remove = ({t}: {t: One}) => <TaskButton what="remove" t={t} className="key danger" onClick={() => act('/remove', t.id)}>Remove</TaskButton>
export function EditLink({t, className, children}: {t: One, className: string, children: ReactNode}) {
  return useQueue()?.edit[t.id] ? <To id={`edit-${t.id}`} to={editAt(t.id)} className={className}><Icon what="edit" />{children}</To> : null
}

/** What can be done with a task in the queue. In the row of a group, opening it comes first. */
export function Tools({t, open}: {t: Task & {group?: Member[] | true}, open?: ReactNode}) {
  const queue = useQueue(), starting = !!doing.use('starting')[t.id]
  if (!queue) return null
  return <div className="row">{t.group ? open : null}
    {t.able || starting ? <RunButton t={t} className={t.group && open ? 'key' : 'act'} /> : null}<EditLink t={t} className="key">Edit</EditLink>
    {t.ready && queue.tonight.findIndex(x => x.id === t.id) > sentFirst(queue) ? <TaskButton what="top" t={t} onClick={() => move(t.id, 0)}>Move to the top</TaskButton> : null}
    {t.group ? <BreakUp t={t} /> : <Remove t={t} />}{t.group ? null : open}<MergeSwitch t={t} /><TaskRefusal id={t.id} /></div>
}
/** What runs now, next to which this one can. Nothing while something else is said of it. */
export function useBeside(t: Task) {
  const list = useRunning(), refused = doing.use('refused')[t.id], starting = doing.use('starting')[t.id]
  return (can?: string) => refused || starting ? '' : beside(t, list, can)
}
/** The names of the tasks that run next to this one, each with the way to it. */
export function useNextTo(t: {id: string}) {
  const list = useRunning().filter(o => o.id !== t.id)
  return list.length ? between(list.map(o => <To key={o.id} id={`beside-${o.id}`} to={taskAt(o.id)} className="link">{o.name}</To>)) : null
}
export const goOn = (running: {id: string}[], id: string) => running.some(o => o.id !== id) ? ` The other ${running.length > 2 ? 'tasks go' : 'task goes'} on.` : ''

/** Whether autopilot starts tasks by itself, for who only needs that. */
export const useAuto = () => !!useProgram()?.auto
