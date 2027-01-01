// Ticking the tasks of a new group, and the bar that makes it.
import {useEffect, type ReactNode} from 'react'
import {useQueue, useWouldBe} from '../../api/queries'
import type {Item, Queue} from '../../api/server'
import {taskAt} from '../../lib/place'
import {say} from '../../lib/say'
import {several} from '../../lib/text'
import {Busy, Button, Head, Panel, Refusal, Small} from '../../parts/Basics'
import {Mind} from '../../parts/Group'
import {Icon} from '../../parts/Icon'
import {Face, type Says} from '../../parts/Row'
import {chosen, grouping, makeGroup, offered, startTicking, stopTicking, tick} from './ticked'
import s from './Queue.module.css'

const Cancel = ({id}: {id: string}) => <button className="key" id={id} onClick={stopTicking}>Cancel</button>
/** In the head of Next: the way to ticking, and while that goes on, the way out. */
export function GroupButton() {
  const queue = useQueue(), ticking = grouping.use('ticking')
  return ticking ? <Cancel id="stop-ticking" /> : !queue || offered(queue).filter(t => !t.unfit).length < 2 ? null
    : <button className="key" id="group-tasks" onClick={() => startTicking()}><Icon what="group" />Group tasks</button>
}

/** A row while tasks are ticked: all of it is the label of its box. */
export function TickRow({t, queue, first, under, last}: {t: Item, queue: Queue} & Says) {
  const ticked = grouping.use('ticked'), making = grouping.use('making'), repo = chosen(queue, ticked)[0]?.repo
  const why = t.unfit ? `It ${t.unfit}.` : repo && t.repo !== repo ? `One group works in one repo, and this is in ${t.repo}` : '', on = !why && ticked.includes(t.id)
  return <li className={on ? s.ticked : why ? s.barred : ''} data-to={taskAt(t.id)}><label className="line">
    <input type="checkbox" className="box" id={`tick-${t.id}`} checked={on} disabled={!!why || making} onChange={() => tick(t.id)} /><Face t={t} first={first} under={why || under} last={last} /></label></li>
}

/** The bar at the bottom while tasks are ticked. */
export function GroupBar() {
  const queue = useQueue(), ticking = grouping.use('ticking'), ticked = grouping.use('ticked')
  const gone = queue ? ticked.filter(id => !offered(queue).some(t => t.id === id && !t.unfit)) : []
  useEffect(() => {
    if (!ticking || !gone.length) return
    grouping.set({ticked: ticked.filter(id => !gone.includes(id)), refused: ''})
    say(`${several(gone.length, 'ticked task')} can’t be in a group any more.`)  // one started or was changed meanwhile
  }, [ticking, gone.join()])
  return ticking && queue ? <Bar queue={queue} /> : null
}
function Bar({queue}: {queue: Queue}) {
  const ticked = grouping.use('ticked'), making = grouping.use('making'), refused = grouping.use('refused')
  // A group that others join stays as it is, and they come after its tasks.
  const list = chosen(queue, ticked).filter(t => !t.unfit), groups = list.filter(t => t.group), ids = [...groups, ...list.filter(t => !t.group)].map(t => t.id)
  const n = list.reduce((sum, t) => sum + (t.group?.length || 1), 0), enough = list.length > 1, said = useWouldBe(ids, enough)
  const place = !list[0]?.group && list.every(t => queue.tonight.includes(t)) ? `, in the place of ${list[0]?.name}` : ''
  return <section id="grouping" className={`foot ${s.grouping}`} role="group" aria-label="The group you are making">
    <p className="grow" role="status">{!list.length ? 'Tick the tasks that go together' : !enough ? 'Tick at least one more' : `${n} tasks in ${list[0].repo}`}
      <span className="under small soft">{!enough ? 'One worker does them, in one PR.' : <>One worker, one PR{place}.{said.led ? <> Led by <span className="mono">{said.led}</span>{said.own_lead ? ', as you set for the group.' : ', the strongest of them.'}</> : null}</>}</span></p>
    <div className="row"><Cancel id="stop-grouping" /><Button className="act" id="make-group" off={!enough || making || !!said.refused} onClick={() => makeGroup(ids, n)}><Busy busy={making} what="group" />
      {making ? 'Grouping…' : groups.length > 1 ? 'Make them one group' : groups.length ? 'Add to the group' : enough ? `Group ${n} tasks` : 'Group'}</Button></div>
    <Refusal text={refused || said.refused} className="refusal" />{said.warnings?.map(w => <Mind key={w}>{w}</Mind>)}</section>
}

export const AboutGroups = (): ReactNode => <><Panel className="body stack"><h2 className="row"><Icon what="group" />A group</h2>
  <Small>Several tasks of one repo, done by one worker, in one PR. It has one place in line, where its first task was.</Small>
  <Small>You choose what goes together. Autopilot never suggests a group.</Small></Panel>
<Panel><Head name="It warns, and still lets you" /><p className="body small soft">When a task waits for something, when a spec or research is with a build, when there are more than four tasks, or when only some are led by Fable.</p></Panel></>
