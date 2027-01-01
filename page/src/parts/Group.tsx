// Groups: the tasks of one on its own screen, in short in its row, and what to know of it.
import type {ReactNode} from 'react'
import {act, arrange} from '../api/actions'
import {queueNow} from '../api/queries'
import type {Member} from '../api/server'
import {go, here, taskAt} from '../lib/place'
import {say} from '../lib/say'
import {clock, date} from '../lib/text'
import {find} from '../tasks'
import {useDrag} from '../hooks/useDrag'
import {Count, Facts, Head, Panel, To} from './Basics'
import {TypeTag} from './Chip'
import {Icon} from './Icon'
import {TaskButton, TaskRefusal} from './TaskButtons'

export type Group = {id: string, name: string, group: Member[], led?: string, own_lead?: boolean, queued?: string, warnings?: string[]}

/** What to know before. It doesn't stop anything. */
export const Mind = ({children}: {children: ReactNode}) => <p className="mind small"><span className="tag">Mind</span><span>{children}</span></p>

/** Takes a task out. With one left there is no group any more. */
export async function takeOut(m: {id: string, name: string}, group: {id: string}) {
  if (!await act('/ungroup', m.id, undefined, `${m.name} is out of the group.`) || find(queueNow(), group.id)) return
  say(`${m.name} is out. One task is left, so the group is gone.`)
  if (here() === taskAt(group.id)) go('/queue')
}

/** A group's tasks in order, and what can be done with them. `fixed` is while it runs or is paused, `join` lets
 * others join it, and `stuck` is whether it waits for the owner. */
export function ItsTasks({t, fixed, join, stuck}: {t: Group, fixed?: boolean, join?: () => void, stuck?: boolean}) {
  const drag = useDrag<HTMLOListElement>({ids: t.group.map(m => m.id), move: (id, to) => arrange(t.id, id, to)})
  return <Panel><Head name="Its tasks"><Count>{t.group.length}</Count><span className="soft push">Done in this order{fixed ? '' : ' · drag to change it'}</span></Head>
    <ol className="lines" id="members" ref={drag.list}>{t.group.map((m, i) => <li key={m.id} className={fixed ? '' : `movable ${drag.look(m.id)}`}><div className="held">{fixed ? null : drag.grip(m)}
      <To id={`member-${m.id}`} to={taskAt(m.id)} className="line grow"><span className="n">{i + 1}</span><span className="grow"><b>{m.name}</b><span className="one-line small soft" dir="auto">{m.task}</span></span>
        {m.led && m.led !== t.led ? <span className="mono soft">{m.led}</span> : null}<TypeTag type={m.type} /></To>
      {fixed ? null : <TaskButton what="out" t={m} aria-label={`Take ${m.name} out`} onClick={() => takeOut(m, t)}>Take out</TaskButton>}</div><TaskRefusal id={m.id} /></li>)}</ol>
    {fixed ? null : <div className="row ends-list">{join ? <button className="key" id="join" onClick={join}><Icon what="add" />Add another task</button> : null}
      <span className="small soft grow">A task that is taken out goes back in line, right after the group.{stuck ? ' Any change here gives the group a fresh start, so it can run again.' : ''}</span></div>}</Panel>
}

const all = (t: Group) => t.group.length === 2 ? 'both' : `all ${t.group.length}`
export const ComesBack = ({t}: {t: Group}) => <Panel><Head name="What comes back" /><ul className="lines">
  <li className="line"><span className="kind blue">Review</span><span className="grow">One PR for {all(t)}, with a part for each task and its commits</span></li>
  <li className="line"><span className="kind amber">Question</span><span className="grow">A task that stops with a question also gets a row of its own in Needs you</span></li></ul></Panel>

/** The side of a group's screen. */
export function ThisGroup({t, fixed}: {t: Group, fixed?: boolean}) {
  const at = new Date(t.queued || NaN)
  return <Panel><Head name="This group" /><div className="body stack"><Facts of={[
    ['Led by', t.led && <><span className="mono">{t.led}</span><small>{fixed ? '' : t.own_lead ? 'As you set it. “Edit” changes it.' : 'The strongest of its tasks. “Edit” sets its own.'}</small></>],
    ['Worker', `One, for ${all(t)}`], ['Result', 'One PR'], ['Queued', isNaN(+at) ? '' : <span className="mono">{date(at)}, {clock(at)}</span>]]} />{fixed ? null : t.warnings?.map(w => <Mind key={w}>{w}</Mind>)}</div></Panel>
}

/** The same in short, in an unfolded row. */
export const InShort = ({t}: {t: Group}) => <><ol className="lines boxed"><li className="line small soft">One worker does them in this order, and opens one PR</li>
  {t.group.map((m, i) => <li key={m.id} className="line"><span className="n">{i + 1}</span><span className="grow one-line">{m.name}{m.task ? <span className="soft"> · {m.task}</span> : null}</span><TypeTag type={m.type} /></li>)}</ol>
  {t.led ? <p className="mono soft">Led by {t.led}{t.own_lead ? '' : ', the strongest of its tasks'}</p> : null}</>
