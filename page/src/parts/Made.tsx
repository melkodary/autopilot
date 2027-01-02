// What the overview and the screen of the ready-made tasks share: the chosen repo, where one is now, and what came of the last press.
import {chooseRepo, undoMade, useRepo} from '../api/ready'
import type {Made, Queue} from '../api/server'
import {taskAt} from '../lib/place'
import {doing} from '../state'
import {find} from '../tasks'
import {Button, Refusal, To} from './Basics'
import {markOfTask} from './Side'
import s from './Made.module.css'

export function RepoChoice({q}: {q: Queue}) {
  const repo = useRepo(q)
  return <label className={s.repo}>For <select id="made-repo" value={repo} onChange={e => chooseRepo(e.target.value)}>
    {repo ? null : <option value="">Choose a repo</option>}{q.form.repos.map(r => <option key={r}>{r}</option>)}</select></label>
}

/** The task of it that is there for this repo now, in words, or when it last ran. */
export function useWhere(m: Made, q: Queue, repo: string): {task?: string, word?: string, tone?: string, last?: number} {
  const {task, last} = m.in[repo] ?? {}, starting = doing.use('starting')
  if (!task) return {last}
  const found = find(q, task), [word, tone] = found ? markOfTask(q, found, starting) : ['In the queue', 'soft']
  return {task, tone, word: typeof word === 'number' ? `Next, number ${word}` : word}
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

export function After({q}: {q: Queue}) {
  const made = doing.use('made'), refused = doing.use('notMade'), busy = doing.use('busy')
  if (refused) return <div className={s.after}><Refusal text={refused} className="grow" /></div>
  if (!made) return null
  const kind = find(q, made.id)?.kind, begun = made.runs || kind && !['next', 'waiting'].includes(kind)
  return <div className={s.after}><span className="grow" id="made-said" role="status">{made.runs ? `“${made.name}” runs in ${made.repo} now, so it can’t be taken back. You can pause it there.` : `Queued “${made.name}” for ${made.repo}.${standing(q, made.id)}`}</span>
    {begun ? null : <Button id="made-undo" className="link" aria-describedby="made-said" off={!!busy[made.id]} onClick={undoMade}>Undo</Button>}
    <To id="made-open" to={taskAt(q.inside[made.id] ?? made.id)} className="link">Open it</To></div>
}
