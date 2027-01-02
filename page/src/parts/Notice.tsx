// What the page has to say above every screen.
import {useLocation} from 'react-router'
import {post, version} from '../api/client'
import {look, readBrake, useProgram, useQueue, useTrouble, useUsage} from '../api/queries'
import {say} from '../lib/say'
import {doing} from '../state'

/** The ones merged from the overview whose main was not pulled: their rows are gone from there. */
function NotPulled() {
  const merged = doing.use('merged')
  return useLocation().pathname === '/' ? Object.entries(merged).filter(([, [tone]]) => tone === 'amber').map(([id, [, text, name]]) => <p key={id} className="notice" role="status">{name}: {text}</p>) : null
}

/** That there is a newer page, or why there is none. */
function Update() {
  const updated = version.use('updated'), {building, failed} = useProgram()?.page ?? {}
  return <>
    {building ? <p className="notice" role="status">Autopilot was updated. The new page is being built.</p> : null}
    {failed && !building ? <div className="notice bad" role="status"><span className="grow">The new page couldn’t be built, so this is the one before it. <span className="text">{failed}</span></span></div> : null}
    {updated && !building ? <div className="notice" role="status"><span className="grow">Autopilot was updated. Refresh to see the new version.</span>
      <button className="key" id="refresh" onClick={() => location.reload()}>Refresh</button></div> : null}</>
}

async function letGo(session: string) {
  if (doing.get('letting')[session]) return
  doing.put('letting', session, true)
  say((await post('/let-go', {session})).problem || 'It can go on. Tell it to continue in that session.')
  doing.put('letting', session)
  void look()
  void readBrake()
}

export function Notices() {
  const trouble = useTrouble(), queue = useQueue(), usage = useUsage(), program = useProgram()
  const over = usage?.limits.find(l => l.warning && (l.key !== 'fable' || queue?.fable_next))?.warning
  return <><Update />
    {trouble ? <p className="notice bad" role="alert">Can’t load the queue{queue ? ', so this is how it was before' : ''}. {trouble}. Check that “autopilot.py page” is still running, then reload.</p> : null}
    <NotPulled />
    {over && queue?.tonight.length ? <p className="notice">{over}</p> : null}
    {program?.stopped_sessions?.map(s => <div key={s.session} id={`stopped-${s.session}`} tabIndex={-1} className="notice bad" role="status"><span className="grow"><b>{s.title}</b> was stopped: {s.used}.</span>
      <button className="key" id={`let-go-${s.session}`} onClick={() => letGo(s.session)}>Let it go on</button></div>)}</>
}
