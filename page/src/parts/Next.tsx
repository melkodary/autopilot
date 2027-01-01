// What comes after research or a spec that was merged: the panel that queues its spec or its build, and the same in short for a row.
import type {ReactNode} from 'react'
import {addNext, leaveNext, type FromIdea} from '../api/actions'
import {check, known, useChecking, useMarks, useQueue} from '../api/queries'
import type {Done, Step} from '../api/server'
import {decisionsAt, nextAt, taskAt} from '../lib/place'
import {several, upper} from '../lib/text'
import {doing, drafts} from '../state'
import {Button, Panel, Refusal, Small, To, between} from './Basics'
import {MARKS, mine, useProgress, type Card} from './decisions'
import {Icon} from './Icon'
import {headId, holder, isUnread, offered, picked, waiting} from './steps'

const TaskLink = ({s, t}: {s: Step, t: {id: string, name: string}}) => <To id={`next-${s.task}-${t.id}`} to={taskAt(t.id)} className="link">{t.name}</To>

function DecisionLine({t, s, c}: {t: Done, s: Step, c: Card}) {
  const [name, tone, what] = MARKS[c.mark], wants = c.mark === 'change' || c.mark === 'task'
  return <li><To id={`d-${s.task}-${c.n}`} to={decisionsAt(t.id, c.n)} className="line decided-line"><span className={`mark ${tone}`}><Icon what={what} /></span>
    <span className="grow"><b>{c.d.what}</b><span className={`under small ${c.mark === 'change' ? 'amber' : 'soft'}`} dir="auto">{wants ? `${c.late && c.mark === 'change' ? 'Its session made this after the merge, so it isn’t on main. ' : ''}You want: ${c.want}` : c.d.why}</span></span>
    <span className={`word ${tone}`}>{name}</span><Icon what="go" /></To></li>
}

function Phases({s}: {s: Step}) {
  const queue = useQueue(), off = drafts.use('off')[s.task] ?? []
  return <fieldset className="phases"><legend>Its phases</legend>{s.phases.map((p, i) => <label key={i} className="choice">
    <input type="checkbox" className="tick" id={`phase-${s.task}-${i + 1}`} checked={!off.includes(i + 1)} onChange={e => drafts.put('off', s.task, e.target.checked ? off.filter(n => n !== i + 1) : [...off, i + 1])} /><span>{p}</span></label>)}
    <Small>One task and one PR for each. {queue?.form.stack ? 'Each starts from the PR of the one before it, once that is done.' : 'Each waits until the one before it is merged.'}</Small></fieldset>
}

/** What a later review did to the file, as far as it is known. */
const ChangedLater = ({s}: {s: Step}) => s.later ? <p className="small amber">“<TaskLink s={s} t={s.later} />” changed this PR later, so the file may say something else by now.</p> : null

/** The button with what belongs to it. Only the panel has a way to the form. */
function Acting({t, s, form = true, idea}: {t: Done, s: Step, form?: boolean, idea?: FromIdea}) {
  const queue = useQueue(), checking = useChecking(), far = useProgress(t, s.numbers), off = drafts.use('off'), stuck = !!doing.use('adding')[s.task], refused = doing.use('notAdded')[s.task]
  if (!queue) return null
  const n = mine(t, s, 'change').length, chosen = queue.form.chosen, count = s.phases.length ? picked(s, off).length : 1, many = count > 1, blind = isUnread(s), held = s.waits.reduce((sum, w) => sum + w.n, 0)
  return <>
    {!blind ? null : !s.unread && checking ? <Small>Reading what you said of its decisions…</Small> : <Refusal text="What you said of its decisions can’t be read now. The button is back once it can." />}
    <Refusal text={refused} />
    {held ? <p className="small amber">{several(held, 'change')} {held === 1 ? 'is' : 'are'} in {between(s.waits.map(w => <>“<TaskLink s={s} t={w} />”</>))}. The {s.type} waits until {s.waits.length > 1 ? 'those are' : 'that is'} merged.</p> : null}
    <div className="row"><Button className="act" id={`queue-next-${s.task}`} off={!count || blind || stuck} onClick={() => addNext(t, s, idea)}>
      {stuck ? 'One moment…' : !count ? 'Tick a phase first' : `${s.type === 'build' ? 'Build this' : 'Spec this'}${many ? `, ${count} tasks` : ''}${n ? ` with ${several(n, 'change')}` : ''}`}</Button>
      {form && count === 1 && !blind ? <To id={`form-${s.task}`} to={nextAt(s.task)} className="key">Open it in the form</To> : null}{idea?.more}
      {s.left ? null : <Button className="key" id={`leave-${s.task}`} off={stuck} onClick={() => leaveNext(s, waiting(holder(queue, s.task) ?? t).length < 2, idea)}>Leave it</Button>}</div>
    <Small>{many ? 'They run' : 'It runs'} with {upper(chosen.model)}, {chosen.effort} effort, when {many ? 'they’re' : 'it’s'} next. {n && far?.open ? 'What is still open stays as the file has it. ' : ''}You can remove {many ? 'them' : 'it'} again.</Small></>
}

/** The offer itself. */
function Offer({t, s, heading}: {t: Done, s: Step, heading: ReactNode}) {
  const far = useProgress(t, s.numbers), words = drafts.use('next')[s.task] ?? ''
  return <Panel className="next"><div className="head">{heading}{s.numbers.length && far ? <span className="push"><To id={`far-${s.task}`} to={far.to}>{far.label}</To></span> : null}</div>
    <div className="body stack"><p>You approved this {s.from} by merging it. Its worker decided {s.numbers.length ? 'the following without you. Open one to change it, or to ask about it.' : 'nothing without you.'}</p><ChangedLater s={s} /></div>
    {s.numbers.length ? <ul className="lines">{mine(t, s, ...Object.keys(MARKS)).map(c => <DecisionLine key={c.n} t={t} s={s} c={c} />)}</ul> : null}
    <div className="body stack" style={{gap: 16}}>{s.phases.length ? <Phases s={s} /> : null}
      <div className="field"><label htmlFor={`more-${s.task}`}>Anything else it should know</label>
        <textarea id={`more-${s.task}`} rows={2} dir="auto" value={words} placeholder={s.from === 'spec' ? 'Such as: keep the menu as it is on phones' : 'Such as: I want the link, not the account'} onChange={e => drafts.put('next', s.task, e.target.value)} /></div>
      <Acting t={t} s={s} /></div></Panel>
}

/** What an unfolded row shows of an offer: the same in short. The decisions are on their cards, and the rest on the screen. */
function InBrief({t, s, idea}: {t: Done, s: Step, idea?: FromIdea}) {
  useMarks()
  const n = mine(t, s, 'change').length, more = (drafts.use('next')[s.task] || '').trim()
  return <div className="stack">{t.group ? <p className="label">{s.name}</p> : null}<ChangedLater s={s} />{s.phases.length ? <Phases s={s} /> : null}
    {n ? <p className="small"><To id={`changes-${s.task}`} to={decisionsAt(t.id)} className="link">{several(n, 'change')}</To> {n === 1 ? 'goes' : 'go'} into {t.group ? 'it' : `its ${s.type}`}.</p> : null}
    {more ? <p className="small soft" dir="auto">Also: {more}</p> : null}<Acting t={t} s={s} form={false} idea={idea} /></div>
}
export const NextFront = ({t}: {t: Done}) => <>{waiting(t).map(s => <InBrief key={s.task} t={t} s={s} />)}</>
/** The same for a file among the ideas: of how many phases its spec is, and the offer. Nothing until the queue has its task. */
export function useForIdea(step: string | null) {
  const queue = useQueue(), t = step ? holder(queue, step) : undefined, s = t && offered(t).find(s => s.task === step)
  return t && s ? {phases: s.phases.length, front: (idea: FromIdea) => <InBrief t={t} s={s} idea={idea} />} : null
}

function One({t, s}: {t: Done, s: Step}) {
  const checking = useChecking(), asking = known.use('asking')
  useMarks()
  const heading = <h2 id={headId(s)} tabIndex={-1}>Next: {s.type === 'build' ? 'build it' : 'a spec'}{t.group ? ` · ${s.name}` : ''}</h2>
  const only = (inside: ReactNode) => <Panel><div className="head">{heading}</div><div className="body stack">{inside}</div></Panel>, file = <span className="mono">{s.file}</span>
  if (s.state === 'offered') return <Offer t={t} s={s} heading={heading} />
  if (s.state === 'queued') {
    const names = s.queued.map(q => q.id), n = mine(t, s, 'task').filter(c => names.includes(c.task!.id)).length, many = names.length
    return only(<><p>Queued as {between(s.queued.map(q => <TaskLink s={s} t={q} />))}{n ? `, with ${several(n, 'change')}` : ''}.</p>
      <Small>{[s.queued.some(q => q.over) ? '' : `If you remove ${many > 2 ? 'all of them' : many > 1 ? 'both' : 'that task'}, you can queue ${many > 1 ? 'them' : 'it'} here again.`,  // a finished one can't be removed
        s.phases.length > many ? 'For another phase, add a task.' : ''].filter(Boolean).join(' ')}</Small></>)
  }
  if (s.state === 'gone') return only(<><p>{file} isn’t on main any more, so there is nothing to {s.type === 'build' ? 'build' : 'write a spec for'} from here.</p><Small>If it was moved, add a task with its new path.</Small></>)
  if (checking || asking) return only(<Small>Reading main…</Small>)  // also right after “Merge”, until the queue is read again
  return s.state !== 'reading' ? null : only(<><p>Main wasn’t fetched since the merge, so it can’t be told whether {file} is there.</p>
    <div className="row"><button className="key" id={`read-${s.task}`} onClick={() => check(t.id)}>Check again</button></div></>)
}
export const NextPanels = ({t}: {t: Done}) => t.how === 'merged' ? <>{t.next.map(s => <One key={s.task} t={t} s={s} />)}</> : null
