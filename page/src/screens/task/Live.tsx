// What the running worker does now. Only the words that differ change, so that what is selected stays.
import {useEffect, useState, type ReactNode} from 'react'
import type {Live as Said} from '../../api/server'
import {Count, Head, Small, To} from '../../parts/Basics'
import {Icon} from '../../parts/Icon'
import {sessionAt} from '../../lib/place'
import {SECRETS, clock, lasted} from '../../lib/text'

const QUIET = 'A long command or a long answer is quiet too, so this can be fine. What a command prints shows when it ends.'
const UNREAD = 'What it does now can’t be read. Claude Code may have changed how it keeps its sessions. The task goes on as usual.'
const sofar = (from: number) => `for ${lasted(Date.now() - from)}`

function useSeconds() {
  const [, tick] = useState(0)
  useEffect(() => {
    const each = setInterval(() => { if (!document.hidden) tick(n => n + 1) }, 1000)
    return () => clearInterval(each)
  }, [])
}

const Step = ({children}: {children: ReactNode}) => <li className="step">{children}</li>
const Code = ({text}: {text: string}) => text ? <span className="under mono soft">{text}</span> : null

export function Live({session, said}: {session: string, said: Said | null}) {
  useSeconds()
  const now = said?.state === 'now' ? said : null, still = now ? Date.now() - now.newest : 0
  const beside = now ? [...now.agents, ...now.commands.map(c => ({...c, role: 'A command', on: ''}))] : []
  const line = now ? now.line : said?.state === 'starting' ? 'It is starting' : said ? '' : 'Reading what it does…', code = now?.code
  const quiet = !now ? '' : still >= 60000 ? `Nothing new for ${Math.floor(still / 60000)} min` : now.ended ? `${now.by_agent ? 'A subagent’s last step' : 'Last step'} ended ${lasted(Date.now() - now.ended)} ago` : `It ${now.again ? 'went on' : 'started'} a moment ago`
  const note = said?.state === 'unread' ? UNREAD : still >= 300000 ? QUIET : now?.unsure ? 'It may also be thinking, which can’t be seen.' : ''
  return <section className="now-panel" id="now-panel" aria-label="What it does now" data-session={session}><div className="body stack">
    <p className="doing">{line ? <span className="big" dir="auto">{line}</span> : null}{now ? <span className="mono soft">{sofar(now.from)}</span> : null}{quiet ? <span className="soft push">{quiet}</span> : null}</p>
    {code ? <pre className="code" tabIndex={0}>{code}</pre> : null}{now?.more ? <Small>{`${now.more} more after it`}</Small> : null}{note ? <Small>{note}</Small> : null}</div>
    {beside.length ? <div><Head name={now!.commands.length ? 'At work in the background' : 'Subagents at work'}><Count>{beside.length}</Count></Head><ul className="lines">{beside.map(a => <Step key={a.id}>
      <span className="who"><b dir="auto">{a.role}</b>{a.on ? <span className="mono soft">{a.on}</span> : null}</span><span className="grow">{a.line ? <span className="does" dir="auto">{a.line}</span> : null}<Code text={a.code ?? ''} /></span><span className="mono soft took">{sofar(a.from)}</span></Step>)}</ul></div> : null}
    {now?.steps.length ? <div><Head name={now.steps.length < 5 ? 'Its steps so far' : 'Its last five steps'} /><ol className="lines">{now.steps.map(x => <Step key={x.n}>
      <time className="mono soft">{clock(x.at)}</time><span className="grow"><span dir="auto">{x.line}</span><Code text={x.code} /></span>
      {x.how === 'running' ? <span className="chip green">Running</span> : <span className={`mono soft took ${x.how === 'failed' ? 'red' : ''}`}>{x.how === 'cut' ? 'didn’t finish' : `${x.how === 'failed' ? 'failed · ' : ''}${lasted(x.took ?? 0)}`}</span>}</Step>)}</ol></div> : null}
    <div className="secrets row"><To id="now-whole" to={sessionAt(session)} className="key">Everything it wrote and ran<Icon what="go" /></To><p className="grow small soft">{SECRETS}</p></div></section>
}
