// The ideas: every spec and research file on main that nobody built yet, and the ways to go on with one.
import {useEffect} from 'react'
import {post} from '../../api/client'
import {changed, client, useIdeas, useNoIdeas, useQueue} from '../../api/queries'
import type {Idea, Ideas as Answer} from '../../api/server'
import {taskAt} from '../../lib/place'
import {say} from '../../lib/say'
import {Store} from '../../lib/store'
import {clock, day, several, upper} from '../../lib/text'
import {Button, Count, Head, Outside, Panel, Refusal, Title, To} from '../../parts/Basics'
import {GROUPS, isLate, waitingIdeas} from '../../parts/ideas'
import {useForIdea} from '../../parts/Next'
import {Fold} from '../../parts/Report'
import {Row} from '../../parts/Row'
import {Screen} from '../../parts/Screen'
import {markOfTask} from '../../parts/Side'
import {doing} from '../../state'
import {find, type Kind} from '../../tasks'
import s from './Ideas.module.css'

const DAY = 864e5
const SAID = {later: 'It is back in 14 days.', left: 'It is under “Built or left” now.', back: 'It is back.'}
const filter = new Store({repo: ''})  // what the list is filtered by

const days = (at: number | null) => at ? Date.now() - at < DAY ? 'today' : several(Math.floor((Date.now() - at) / DAY), 'day') : ''
const when = (at: number) => day(at) === day(Date.now()) ? clock(at) : `${day(at)}, ${clock(at)}`

async function act(i: Idea, path: string, body: object, done: string) {
  if (doing.get('ideas')[i.id]) return
  doing.put('ideas', i.id, true)
  doing.put('notIdeas', i.id)
  const {problem} = await post(path, {repo: i.repo, file: i.file, ...body})
  if (problem) doing.put('notIdeas', i.id, problem)
  say(problem ? '' : done)
  await client.refetchQueries({queryKey: ['ideas']})  // until then its buttons would look as if they can be pressed again
  doing.put('ideas', i.id)
  void changed()  // the queue takes longer
}

function Hide({i, how, children}: {i: Idea, how: keyof typeof SAID, children: string}) {
  const busy = !!doing.use('ideas')[i.id]
  return <button className="key" id={`${how}-${i.id}`} aria-label={how === 'back' ? `${children}: ${i.name}` : undefined} aria-disabled={busy ? 'true' : undefined} onClick={() => act(i, '/idea', {how}, SAID[how])}>{children}</button>
}
const NotDone = ({i}: {i: Idea}) => <Refusal text={doing.use('notIdeas')[i.id]} className="refusal" />

// What an unfolded row holds. One that is also the next step of a finished task has that one's phases, changes and button.
function Inside({i, approved}: {i: Idea, approved: string}) {
  const queue = useQueue(), stuck = !!doing.use('ideas')[i.id], step = useForIdea(i.step)
  const what = i.type === 'spec' ? 'build' : 'spec', {model, effort} = queue?.form.chosen ?? {}
  const more = <>{i.url ? <Outside id={`read-${i.id}`} to={i.url} className="key">Read it</Outside> : null}<Hide i={i} how="later">Not now</Hide></>
  return <><p className="small soft"><span className="mono">{i.file}</span>{step?.phases ? ` · ${several(step.phases, 'phase')}` : ''}
    {i.from ? <> · from the task “<To id={`from-${i.id}`} to={taskAt(i.from.id)} className="link">{i.from.name}</To>”</> : null}</p>
    <NotDone i={i} />
    {step ? step.front({also: i.draft ? approved : '', more}) : i.step ? <p className="soft">Reading the queue…</p> : <>
      <div className="row"><Button className="act" id={`build-${i.id}`} off={stuck} onClick={() => act(i, '/build-idea', {}, 'Added to the queue. It is on its way now.')}>{stuck ? 'One moment…' : upper(`${what} this`)}</Button>
        {more}<Hide i={i} how="left">Leave it</Hide></div>
      <p className="small soft">{i.draft ? 'This approves the draft, and the task says so. ' : ''}{model ? `It runs with ${upper(model)}, ${effort} effort, when it’s next. ` : ''}You can remove it again.</p></>}</>
}

const Group = ({state, name, hint, list, approved}: {state: Idea['state'], name: string, hint: string, list: Idea[], approved: string}) => list.length ? <Panel className={state === 'approve' ? 'alert' : ''}>
  <Head name={name}><Count>{list.length}</Count><span className="push soft">{hint}</span></Head>
  <ul className="lines">{list.map(i => <Row key={i.id} t={i} isTask={false} under={i.line ? <span className="clamp">{i.line}</span> : ''} last={<span className={isLate(i) ? 'amber' : ''}>{days(i.at)}</span>}><Inside i={i} approved={approved} /></Row>)}</ul></Panel> : null

const Hidden = ({i, note}: {i: Idea, note: string}) => <li className="row"><span className="grow">{i.name}<span className="soft"> · {i.repo}{note}</span></span>
  {i.until || i.state === 'left' ? <Hide i={i} how="back">Bring it back</Hide> : null}<NotDone i={i} /></li>
function Folded({list}: {list: Idea[]}) {
  const off = list.filter(i => i.until).sort((a, b) => a.until! - b.until!), over = list.filter(i => i.state === 'left' || i.state === 'built')
  return off.length || over.length ? <Panel>
    {off.length ? <Fold of="off" name="ideas" what="clock" title="Not now" note={`${off.length} · back on ${day(off[0].until!)}`}><ul className={s.hidden}>{off.map(i => <Hidden key={i.id} i={i} note={` · put off on ${day(i.off!)}`} />)}</ul></Fold> : null}
    {over.length ? <Fold of="over" name="ideas" what="passed" title="Built or left" note={over.length}><ul className={s.hidden}>{over.map(i => <Hidden key={i.id} i={i} note={i.state === 'left' ? ' · left' : ' · built'} />)}</ul></Fold> : null}</Panel> : null
}

// Where a file is that is on its way: its task, as the queue has it.
const ENDS: Record<string, string> = {Review: 'is done, and waits for you', 'To read': 'is done, and waits for you', Question: 'has a question'}
const DOES: Partial<Record<Kind, string>> = {running: 'is running', paused: 'is paused', next: 'is queued', waiting: 'is queued', needs: 'needs you'}
const NOUN: Record<string, string> = {build: 'build', spec: 'spec', research: 'research', review: 'review'}
const ORDER: (Kind | undefined)[] = ['running', 'needs', 'paused', 'next', 'waiting']

function Way({i}: {i: Idea}) {
  const queue = useQueue(), starting = doing.use('starting')
  const rank = (p: {at: ReturnType<typeof find>}) => (ORDER.indexOf(p.at?.kind) + 9) % 9
  const [{w, at}] = i.tasks.map(w => ({w, at: find(queue, w.id) ?? find(queue, queue?.inside?.[w.id])})).sort((a, b) => rank(a) - rank(b))
  const [word, tone] = w.merged ? ['Merged', 'purple'] : at && at.kind !== 'done' ? markOfTask(queue!, at, starting) : ['In line', 'soft']
  const does = w.merged ? 'is merged. Main is being read again' : (at?.kind === 'needs' && ENDS[at.t.kind]) || (at && DOES[at.kind]) || 'is in line'
  return <li><To id={`way-${i.id}`} to={taskAt(w.id)} className="line"><span className="grow">{i.name}<span className="under small soft">Its {NOUN[w.type] || 'task'} {does}{i.tasks.length > 1 ? ` · ${i.tasks.length} tasks` : ''}</span></span>
    <span className={`chip ${tone}`}>{at?.kind === 'next' && typeof word === 'number' ? `Next ${word}` : word}</span></To></li>
}
function OnTheirWay({ideas}: {ideas: Answer | null}) {
  const list = (ideas?.ideas ?? []).filter(i => i.state === 'way')
  return list.length ? <Panel><Head name="Already on their way"><Count>{list.length}</Count></Head><ul className="lines">{list.map(i => <Way key={i.id} i={i} />)}</ul></Panel> : null
}

const From = ({ideas}: {ideas: Answer | null}) => <Panel><Head name="Where these come from">{ideas?.reading ? <span className="push soft">Reading…</span> : null}</Head>
  {ideas ? <dl className="body">{ideas.repos.map(r => <Source key={r.name} r={r} />)}</dl> : <p className="body soft">Reading the repos…</p>}</Panel>
const Source = ({r}: {r: Answer['repos'][number]}) => <><dt>{r.name}</dt><dd>{r.folders.map(f => <div key={f} className="mono">{f}</div>)}<small>{r.at ? `Read at ${when(r.at)}` : r.failed ? 'Can’t be read now' : 'Not read yet'}</small></dd></>

const Reads = () => <Panel className="body"><p className="soft">Reading the repos…</p></Panel>

function List({ideas, none}: {ideas: Answer, none: string}) {
  const chosen = filter.use('repo'), open = waitingIdeas(ideas), repos = ideas.repos.map(r => r.name).filter(name => open.some(i => i.repo === name))
  const repo = repos.includes(chosen) ? chosen : '', mine = (i: Idea) => !repo || i.repo === repo, pending = ideas.repos.some(r => !r.at && !r.failed)
  useEffect(() => { if (chosen !== repo) filter.set({repo}) }, [chosen, repo])
  return <>
    <div className="row" role="group" aria-label="Show one repo" hidden={repos.length < 2}>{['', ...repos].map(r =>
      <button key={r} className="key pill" id={`ideas-of-${r}`} aria-pressed={r === repo} onClick={() => filter.set({repo: r})}>{r || 'All repos'}<span className="mono">{open.filter(i => !r || i.repo === r).length}</span></button>)}</div>
    {none ? <p className="notice" role="status">The ideas can’t be read now, so this is how they were. {none}</p> : null}
    {ideas.repos.filter(r => r.failed).map(r => <p key={r.name} className="notice" role="status">Can’t read {r.name} now.{r.at ? ` This is from ${when(r.at)}.` : ''}</p>)}
    {GROUPS.map(([state, name, hint]) => <Group key={state} state={state} name={name} hint={hint} list={open.filter(i => i.state === state && mine(i))} approved={ideas.approved} />)}
    {pending ? <Reads /> : !open.length && ideas.repos.some(r => r.at) ? <Panel className="body"><p>Nothing waits. Every spec on main is built, on its way, or left.</p></Panel> : null}
    <Folded list={ideas.ideas.filter(mine)} /></>
}

export function Ideas() {
  const ideas = useIdeas(), none = useNoIdeas()
  return <Screen trail={[['Ideas', '/ideas']]} side={<><OnTheirWay ideas={ideas} /><From ideas={ideas} /></>}>
    <div className="stack"><Title>Ideas</Title><p className="soft text">Every spec and research file on main that isn’t built yet, whoever wrote it. It stays here until you build it or leave it.</p></div>
    {ideas ? <List ideas={ideas} none={none} /> : <Panel className="body"><p className="soft">{none ? `The ideas can’t be read now. ${none}` : 'Reading the repos…'}</p></Panel>}</Screen>
}
