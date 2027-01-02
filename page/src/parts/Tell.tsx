// What the owner tells a running task: a field, when its worker reads that, and the notes it got.
import {useLayoutEffect, useRef, useState} from 'react'
import {tell, untell} from '../api/actions'
import {queueNow, running, settingsNow} from '../api/queries'
import type {Live, Run} from '../api/server'
import {clock} from '../lib/text'
import {doing, drafts, mayBeUnsent} from '../state'
import {Button, Refusal, Small} from './Basics'
import {Info} from './Info'
import {useSetting} from '../api/settings'

// What is typed for a run that is over can't be sent any more.
// With notes switched off there is no field, so what was typed there can't be lost by leaving.
mayBeUnsent(() => settingsNow()?.find(s => s.key === 'features.notes')?.value !== false && running(queueNow()).some(t => drafts.get('notes')[t.session]?.trim()))

export function Tell({t, said}: {t: Run, said: Live}) {
  const [pause, setPause] = useState(false), typed = drafts.use('notes')[t.session] ?? '', busy = !!doing.use('telling')[t.session], refused = doing.use('notTold')[t.session]
  const notes = said.notes ?? [], waits = notes.find(n => n.read === null), read = notes.filter(n => n.read !== null), on = useSetting('features.notes')?.value, field = useRef<HTMLTextAreaElement>(null), back = useRef<HTMLButtonElement>(null), pressed = useRef(false)
  // The field and the note take each other's place, and the focus goes along.
  useLayoutEffect(() => {
    if (pressed.current) (waits ? back : field).current?.focus()
    pressed.current = false
  }, [!waits])
  if (on === false) return null
  if (!said.can_tell) return said.can_tell === false && on ? <div className="tell body"><Small>This task started before notes could be sent.</Small></div> : null
  const off = busy || !typed.trim()
  async function press(what: Promise<boolean>) {
    pressed.current = true
    if (!await what) pressed.current = false
  }
  const send = () => { if (!off) void press(tell(t, typed, pause)) }
  return <div className="tell">
    <div className="head"><h2 id="tell">Tell it</h2>{waits ? null : <><Info>It reads your note before its next step. While it only waits for its agents, that can take a while.</Info><span className="seg push" role="group" aria-label="When it reads it">{([[false, 'At its next step'], [true, 'Pause first']] as const).map(([first, name]) =>
      <button key={name} type="button" id={first ? 'tell-paused' : 'tell-next'} aria-pressed={pause === first} onClick={() => setPause(first)}>{name}</button>)}</span></>}</div>
    <div className="body stack">
      {read.map(n => <p key={n.at} className="note"><span dir="auto">{n.words}</span><span className="small soft">read {clock(n.read!)}</span></p>)}
      {waits ? <div className="note"><span dir="auto">{waits.words}</span><span className="row"><span className="small amber">sent {clock(waits.at)} · not read yet</span>
        <Button ref={back} className="link small" id="untell" off={busy} onClick={() => press(untell(t, waits.words))}>Take back</Button></span></div>
        : <><textarea id="note" ref={field} rows={2} dir="auto" maxLength={2000} aria-labelledby="tell" placeholder="Such as: the reviewer looks stuck, check on it" value={typed}
          onChange={e => drafts.put('notes', t.session, e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && e.metaKey) { e.preventDefault(); send() } }} />
          <div><Button className="act" id="send-note" off={off} onClick={send}>Send <kbd>⌘↵</kbd></Button></div></>}
      <Refusal text={refused} /></div></div>
}
