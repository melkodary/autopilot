// The ready-made tasks: a button for each, which queues it for the chosen repo or opens the one that is there.
import {useQueue} from '../../api/queries'
import {queueMade, useRepo} from '../../api/ready'
import type {Made, Queue, ReadyMade} from '../../api/server'
import {taskAt} from '../../lib/place'
import {day} from '../../lib/text'
import {Busy, Button, Head, Panel, To} from '../../parts/Basics'
import {Icon} from '../../parts/Icon'
import {After, RepoChoice, useWhere} from '../../parts/Made'
import {doing} from '../../state'
import {canChangeMade} from '../../tasks'
import shared from '../../parts/Made.module.css'
import s from './ReadyMade.module.css'

const Face = ({m, under, tone = 'soft'}: {m: Made, under: string, tone?: string}) => <span className="grow"><b>{m.name}</b>{under ? <span className={`small ${tone}`}>{under}</span> : null}</span>

function Pick({m, q, repo}: {m: Made, q: Queue, repo: string}) {
  const {task, word = '', tone, last} = useWhere(m, q, repo), busy = !!doing.use('making')[`${repo} ${m.id}`], id = `ready-${m.id}`
  if (task) return <To id={id} to={taskAt(task)} className={s.pick}><Face m={m} under={word} tone={tone} /><Icon what="go" /></To>
  return <Button id={id} className={s.pick} off={busy} onClick={() => queueMade(m)}><Face m={m} under={last ? `Last ran ${day(last)}` : m.gives} /><Busy busy={busy} what="add" /></Button>
}

/** Not there for a server from before an update, which has no list and can't take the press. */
export function ReadyMadePanel() {
  const q = useQueue()
  return q?.ready_made ? <Filled q={q} {...q.ready_made} /> : null
}
function Filled({q, all, broken}: {q: Queue} & ReadyMade) {
  const repo = useRepo(q)
  return <Panel><Head name="Ready-made"><RepoChoice q={q} />{canChangeMade(q) ? <span className="push"><To id="change-made" to="/ready" className={s.change}>Change them</To></span> : null}</Head>
    {all.length ? <ul className={s.picks}>{all.map(m => <li key={m.id}><Pick m={m} q={q} repo={repo} /></li>)}</ul>
      : broken.length ? null : <p className="body soft">You removed them all. “Change them” has the examples and makes new ones.</p>}
    <After q={q} />
    {broken.length ? <div className={`${shared.after} ${s.broken}`}><p>{broken.length}{all.length ? ' more' : ''} can’t be used</p><ul className="small">{broken.map(b => <li key={b.id}><b>{b.id}</b><span className="red">: {b.problem}</span></li>)}</ul></div> : null}</Panel>
}
