// What the running worker does now, and what it can be told. Only the words that differ change, so that what is selected stays.
import type {ReactNode} from 'react'
import {useLive, useRunning, useUsedLately} from '../api/queries'
import type {Live as Said, Run} from '../api/server'
import {useSeconds} from '../hooks/useSeconds'
import {useSetting} from '../api/settings'
import {useFeature} from '../lib/features'
import {sessionAt, taskAt, usedAt} from '../lib/place'
import {SECRETS, brief, clock, lasted, length} from '../lib/text'
import {view} from '../state'
import {Count, Figure, Head, Panel, Small, To} from './Basics'
import {Icon} from './Icon'
import {Info} from './Info'
import {PauseButton, StopButton} from './TaskButtons'
import {Tell} from './Tell'
import {SoFar} from './Time'

const QUIET = 'A long command or a long answer is quiet too, so this can be fine. What a command prints shows when it ends.'
const UNREAD = 'What it does now can’t be read. Claude Code may have changed how it keeps its sessions. The task goes on as usual.'
const STUCK = 'An agent that is quiet this long may be stuck, or in a long command. You can tell the worker to check on it, or stop the task. Its work is kept.'
const STUCK_UNTOLD = 'An agent that is quiet this long may be stuck, or in a long command. You can stop the task. Its work is kept.'
const STOPS = 'Pause waits for its next step and lets its agents finish, which can take minutes. Stop now ends it at once: a step in the middle and its agents are lost. Both keep its work and its session.'
const LONG = 300000  // without anything new, from which on that is said
const nothingNew = (still: number) => `Nothing new for ${Math.floor(still / 60000)} min`
const sofar = (from: number) => `for ${lasted(Date.now() - from)}`

const Step = ({children}: {children: ReactNode}) => <li className="step">{children}</li>
const Code = ({text}: {text: string}) => text ? <span className="under mono soft">{text}</span> : null

/** An agent that may be stuck. */
function Quiet({newest}: {newest?: number}) {
  const said = useFeature('quiet'), notes = useSetting('features.notes'), still = newest ? Date.now() - newest : 0
  return said && still >= LONG ? <span className="row small amber">{nothingNew(still)}<Info>{notes?.value === false ? STUCK_UNTOLD : STUCK}</Info></span> : null
}

export function Live({t, said}: {t: Run, said: Said | null}) {
  useSeconds()
  const {session} = t, used = useUsedLately(session)
  const now = said?.state === 'now' ? said : null, still = now ? Date.now() - now.newest : 0
  const beside = now ? [...now.agents, ...now.commands.map(c => ({...c, role: 'A command', on: '', newest: undefined}))] : []
  const line = now ? now.line : said?.state === 'starting' ? 'It is starting' : said ? '' : 'Reading what it does…', code = now?.code
  const quiet = !now ? '' : still >= 60000 ? nothingNew(still) : now.ended ? `${now.by_agent ? 'A subagent’s last step' : 'Last step'} ended ${lasted(Date.now() - now.ended)} ago` : `It ${now.again ? 'went on' : 'started'} a moment ago`
  const note = said?.state === 'unread' ? UNREAD : still >= LONG ? QUIET : now?.unsure ? 'It may also be thinking, which can’t be seen.' : ''
  return <section className="now-panel" id="now-panel" aria-label="What it does now" data-session={session}><div className="body stack">
    <p className="doing">{line ? <span className="big" dir="auto">{line}</span> : null}{now ? <span className="mono soft">{sofar(now.from)}</span> : null}{quiet ? <span className="soft push">{quiet}</span> : null}</p>
    {code ? <pre className="code" tabIndex={0}>{code}</pre> : null}{now?.more ? <Small>{`${now.more} more after it`}</Small> : null}{note ? <Small>{note}</Small> : null}</div>
    {beside.length ? <div><Head name={now!.commands.length ? 'At work in the background' : 'Subagents at work'}><Count>{beside.length}</Count></Head><ul className="lines">{beside.map(a => <Step key={a.id}>
      <span className="who"><b dir="auto">{a.role}</b>{a.on ? <span className="mono soft">{a.on}</span> : null}</span><span className="grow">{a.line ? <span className="does" dir="auto">{a.line}</span> : null}<Code text={a.code ?? ''} /><Quiet newest={a.newest} /></span><span className="mono soft took">{sofar(a.from)}</span></Step>)}</ul></div> : null}
    {said?.worked === undefined ? null : <div className="facts"><Figure name="Worked">{length(said.worked)}</Figure><Figure name="Used so far">{said.cost}</Figure><Figure name="May work">{`${brief(said.left ?? 0)} more`}</Figure></div>}
    {used ? <SoFar used={used} worked={said?.worked ?? 0} /> : null}
    {now?.steps.length ? <div><Head name={now.steps.length < 5 ? 'Its steps so far' : 'Its last five steps'} /><ol className="lines">{now.steps.map(x => <Step key={x.n}>
      <time className="mono soft">{clock(x.at)}</time><span className="grow"><span dir="auto">{x.line}</span><Code text={x.code} /></span>
      {x.how === 'running' ? <span className="chip green">Running</span> : <span className={`mono soft took ${x.how === 'failed' ? 'red' : ''}`}>{x.how === 'cut' ? 'didn’t finish' : `${x.how === 'failed' ? 'failed · ' : ''}${lasted(x.took ?? 0)}`}</span>}</Step>)}</ol></div> : null}
    <div className="secrets row"><To id="now-whole" to={sessionAt(session)} className="key">Everything it wrote and ran<Icon what="go" /></To><To id="now-used" to={usedAt(session)} className="key">What it used<Icon what="go" /></To><p className="grow small soft">{SECRETS}</p></div>
    {said ? <Tell t={t} said={said} /> : null}
    <div className="row ends"><PauseButton t={t} place="panel-" /><StopButton t={t} /><Info>{STOPS}</Info></div></section>
}

/** The same beside the queue, of the first running task or the one that was chosen. */
export function LivePanel() {
  const beside = useFeature('beside'), list = useRunning(), chosen = view.use('live'), t = list.find(r => r.id === chosen) ?? list[0]
  return beside && t?.session ? <Beside key={t.session} t={t} /> : null
}
const Beside = ({t}: {t: Run}) => <Panel><Head name={t.name}><span className="push"><To id="open-live" to={taskAt(t.id)}>Open</To></span></Head><Live t={t} said={useLive(t.session, true)} /></Panel>
