// What an unfolded row shows: what its task's screen shows first, with the main buttons and the way to the rest.
import type {ReactNode} from 'react'
import {act} from '../api/actions'
import {useQueue} from '../api/queries'
import type {Done, Item, Paused, Run} from '../api/server'
import {taskAt} from '../lib/place'
import {since} from '../lib/text'
import {membersOf, type NeedRow, type Placed} from '../tasks'
import {Small, To} from './Basics'
import {failedText} from './decisions'
import {InShort, Mind, type Group} from './Group'
import {Icon} from './Icon'
import {MergeParts, MergedNote, TypeLines} from './Merge'
import {NextFront} from './Next'
import {MockupButton, PrLink} from './Report'
import {SentOn} from './Sent'
import {BreakUp, EditLink, MergeSwitch, TakeBack, TaskButton, TaskRefusal, Tools, useBeside} from './TaskButtons'

export const Note = ({children}: {children: ReactNode}) => children ? <Small>{children}</Small> : null
/** What runs now, next to which this one can. */
export const Beside = ({t}: {t: Item}) => <Note>{useBeside(t)()}</Note>

/** What a task needs the owner for, and what can be done about it. `links` go beside its buttons. */
export function Needed({n, links}: {n: NeedRow, links?: ReactNode}) {
  const failed = failedText(n), merges = n.kind === 'Review' && n.pr, pr = <><PrLink t={n} className={merges ? 'key' : undefined} /><MockupButton t={n} /></>
  return <>{n.ask ? <><p className="label amber">It asks</p><p className="mid" dir="auto">{n.ask}</p></> : null}{n.text ? <p className={n.ask ? 'soft' : ''}>{n.text}</p> : null}
    {n.came ? <p className="small"><b className="blue">{n.came.text}</b><span className="soft"> · {since(n.came.at)} ago</span></p> : null}
    {failed ? <div className="row"><p className="small red">{failed}</p>{n.sent?.conflict ? <TakeBack t={n} /> : null}</div> : null}
    {n.recommend ? <p><b className="amber">It recommends: </b>{n.recommend}</p> : null}
    {merges ? <MergeParts t={n} links={<>{pr}{links}</>} /> : <div className="row">{n.kind === 'To read' ? <TaskButton what="passed" t={n} className="act" onClick={() => act('/leave', n.id)}>Got it</TaskButton> : null}{pr}
      {n.stuck ? <>{n.group ? null : <EditLink t={n} className="act">Edit the task</EditLink>}<TaskButton what="retry" t={n} className={n.group ? 'act' : 'key'} onClick={() => act('/retry', n.id)}>Try again</TaskButton>{n.group ? <EditLink t={n} className="key">Edit</EditLink> : null}
        <TaskButton what="open" t={n} onClick={() => act('/open', n.id)}>Open its files</TaskButton>{n.group ? <BreakUp t={n} /> : null}</> : null}<MergeSwitch t={n} />{links}<TaskRefusal id={n.id} /></div>}
    {merges ? null : <TypeLines t={n} />}<Note>{n.hint}</Note></>
}

export const Gone = ({t}: {t: Paused}) => <Small>It can’t be changed while it is paused. {t.group ? 'Breaking it up' : 'Removing it'} gives up the session, and leaves its branch.</Small>

const Words = ({t}: {t: Item | Run}) => <>{t.task ? <p className="text clamp" dir="auto">{t.task}</p> : t.sources?.length ? <p className="mono soft">{t.sources.join(', ')}</p> : null}
  {t.group ? <InShort t={t as Group} /> : null}{t.warnings?.map(w => <Mind key={w}>{w}</Mind>)}</>
const Over = ({t, open, children}: {t: Done, open: ReactNode, children?: ReactNode}) => <>{t.built ? <p>{t.built}</p> : null}{children}<div className="row"><PrLink t={t} className="key" /><MockupButton t={t} />{open}</div><MergedNote t={t} /></>

export function Front({of: {kind, t}}: {of: Placed}) {
  const sent = useQueue()?.sent[t.id], first = !!membersOf(t) && ['next', 'waiting', 'paused'].includes(kind)
  const open = <To id={`go-${t.id}`} to={taskAt(t.id)} className={first ? 'act' : 'key'} aria-label={`Open ${t.name}`}>{first ? 'Open the group' : 'Open'}<Icon what="go" /></To>
  if (sent && t.changes) return <SentOn t={sent} pausing={kind === 'running'} open={open} />
  switch (kind) {
    case 'needs': return <Needed n={t} links={open} />
    case 'running': return <><Words t={t} /><div className="row">{open}<MergeSwitch t={t} /><TaskRefusal id={t.id} /></div></>  // its Pause is beside the row
    case 'paused': return <><Words t={t} /><Tools t={t} open={open} /><Beside t={t} /><Gone t={t} /></>
    case 'next': return <><Words t={t} /><Tools t={t} open={open} /><Beside t={t} /></>
    case 'waiting': return <><Words t={t} /><Tools t={t} open={open} />{t.able ? <Beside t={t} /> : null}</>
    case 'done': return <Over t={t} open={open} />
    case 'ready': return <Over t={t} open={open}><NextFront t={t} /></Over>
  }
}
