// The ready-made tasks: a button for each, which queues it for the chosen repo or opens the one that is there.
import {useQueue} from '../../api/queries'
import {chooseRepo, queueMade, undoMade, useRepo} from '../../api/ready'
import type {Made, Queue} from '../../api/server'
import {taskAt} from '../../lib/place'
import {day} from '../../lib/text'
import {Busy, Button, Head, Panel, Refusal, To} from '../../parts/Basics'
import {Icon} from '../../parts/Icon'
import {markOfTask} from '../../parts/Side'
import {doing} from '../../state'
import {find} from '../../tasks'
import s from './ReadyMade.module.css'

const Face = ({m, under, tone = 'soft'}: {m: Made, under: string, tone?: string}) => <span className="grow"><b>{m.name}</b>{under ? <span className={`small ${tone}`}>{under}</span> : null}</span>

function Pick({m, q, repo}: {m: Made, q: Queue, repo: string}) {
  const {task, last} = m.in[repo] ?? {}, starting = doing.use('starting'), busy = !!doing.use('making')[`${repo} ${m.id}`], id = `ready-${m.id}`
  if (task) {
    const found = find(q, task), [word, tone] = found ? markOfTask(q, found, starting) : ['In the queue', 'soft']
    return <To id={id} to={taskAt(task)} className={s.pick}><Face m={m} under={typeof word === 'number' ? `Next, number ${word}` : word} tone={tone} /><Icon what="go" /></To>
  }
  return <Button id={id} className={s.pick} off={busy} onClick={() => queueMade(m)}><Face m={m} under={last ? `Last ran ${day(last)}` : m.gives} /><Busy busy={busy} what="add" /></Button>
}

/** What is known of the one that was queued just now. Nothing until the queue has it. */
function standing(q: Queue, id: string) {
  const found = find(q, id)
  if (found?.kind === 'next') return ` It is number ${markOfTask(q, found)[0]} in line.`
  if (found?.kind === 'running') return ' It runs now.'
  if (found?.kind !== 'waiting') return ''
  const why = found.t.note
  return why.startsWith('Waits for ') ? ` It w${why.slice(1)}.` : ` It waits: ${why}.`
}

function After({q}: {q: Queue}) {
  const made = doing.use('made'), refused = doing.use('notMade'), busy = doing.use('busy')
  if (refused) return <div className={s.after}><Refusal text={refused} className="grow" /></div>
  if (!made) return null
  const kind = find(q, made.id)?.kind, begun = made.runs || kind && !['next', 'waiting'].includes(kind)
  return <div className={s.after}><span className="grow" id="made-said" role="status">{made.runs ? `“${made.name}” runs in ${made.repo} now, so it can’t be taken back. You can pause it there.` : `Queued “${made.name}” for ${made.repo}.${standing(q, made.id)}`}</span>
    {begun ? null : <Button id="made-undo" className="link" aria-describedby="made-said" off={!!busy[made.id]} onClick={undoMade}>Undo</Button>}
    <To id="made-open" to={taskAt(q.inside[made.id] ?? made.id)} className="link">Open it</To></div>
}

/** Not there for a server from before an update, which has no list and can't take the press. */
export function ReadyMadePanel() {
  const q = useQueue()
  return q?.ready_made && q.ready_made.all.length + q.ready_made.broken.length ? <Filled q={q} {...q.ready_made} /> : null
}
function Filled({q, all, broken}: {q: Queue, all: Made[], broken: {id: string, problem: string}[]}) {
  const repo = useRepo(q)
  return <Panel><Head name="Ready-made"><label className={s.repo}>For <select id="made-repo" value={repo} onChange={e => chooseRepo(e.target.value)}>
    {repo ? null : <option value="">Choose a repo</option>}{q.form.repos.map(r => <option key={r}>{r}</option>)}</select></label></Head>
    {all.length ? <ul className={s.picks}>{all.map(m => <li key={m.id}><Pick m={m} q={q} repo={repo} /></li>)}</ul> : null}
    <After q={q} />
    {broken.length ? <div className={`${s.after} ${s.broken}`}><p>{broken.length}{all.length ? ' more' : ''} can’t be used</p><ul className="small">{broken.map(b => <li key={b.id}><b>{b.id}</b><span className="red">: {b.problem}</span></li>)}</ul></div> : null}</Panel>
}
