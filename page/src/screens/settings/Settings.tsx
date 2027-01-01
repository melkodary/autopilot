// The settings.
import {useEffect, useLayoutEffect, useRef, type FormEvent} from 'react'
import {post} from '../../api/client'
import {load, settingsNow, settled, useSettings, useUnread} from '../../api/queries'
import type {Setting, Value} from '../../api/server'
import {cameFrom, go, here} from '../../lib/place'
import {say} from '../../lib/say'
import {Store} from '../../lib/store'
import {several, upper} from '../../lib/text'
import {Head, Panel, Reading, Title, Wrong} from '../../parts/Basics'
import {MarksPanel} from '../../parts/Room'
import {Screen} from '../../parts/Screen'
import {drafts} from '../../state'
import css from './Settings.module.css'

type Typed = Value | null  // nothing for a number that is empty
// What each is called, its limits and its default come from settings.py.
const shown = (s: Setting) => s.kind === 'tick' ? (s.default ? 'on' : 'off') : s.kind === 'choice' ? upper(String(s.default)) : s.unit![0] === '$' ? `$${s.default}` : `${s.default}${s.unit === '%' ? '' : ' '}${s.unit}`

const last = new Store({problem: ''})  // why it wasn't saved, which stays until the next try
let sent: Record<string, Typed> = {}  // what is on its way
const draftOf = (s: Setting, all = drafts.get('settings')) => (s.key in all ? all[s.key] : s.value) as Typed
const differing = (list: Setting[], all: Record<string, unknown>) => list.filter(s => draftOf(s, all) !== s.value)

/** Keeps what is typed, unless it is what is saved. While it is being sent, going back to the old value is a change too. */
const type = (s: Setting, value: Typed) => drafts.put('settings', s.key, value === s.value && !(s.key in sent) ? undefined : value)

type Field = HTMLInputElement & HTMLSelectElement
const readField = (s: Setting, field: Field): Typed => s.kind === 'tick' ? field.checked : s.kind === 'choice' ? field.value : field.value === '' ? null : +field.value

function One({s, value}: {s: Setting, value: Typed}) {
  const id = `t-${s.key}`, field = useRef<Field>(null)
  // Only what is not in it yet is written into the field, so that a number stays as it is typed.
  useLayoutEffect(() => {
    const f = field.current!
    if (readField(s, f) === value) return
    if (s.kind === 'tick') f.checked = !!value
    else f.value = value === null ? '' : String(value)
  }, [value])
  const about = {id, name: s.key, ref: field, 'aria-describedby': s.note ? `${id}-note` : undefined, onChange: () => type(s, readField(s, field.current!))}
  return <div className={`setting${value !== s.value ? ' changed' : ''}`}>
    <div><label htmlFor={id}>{s.label}</label>{s.note ? <p className="small soft" id={`${id}-note`}>{s.note}</p> : null}
      <button type="button" className="link small" id={`${id}-back`} hidden={value === s.default} onClick={() => { type(s, s.default); field.current!.focus() }}>Back to the default, {shown(s)}</button></div>
    <div className="value">{s.kind === 'tick' ? <input type="checkbox" className="tick" {...about} />
      : s.kind === 'choice' ? <select {...about}>{s.options!.map(o => <option key={o} value={o}>{upper(o)}</option>)}</select>
        : <input type="number" inputMode="decimal" min={s.low} max={s.high} step={s.whole ? 1 : 'any'} {...about} />}
      {s.kind === 'number' ? <span className="small soft">{s.unit}</span> : null}</div></div>
}

function leave() {
  last.set({problem: ''})
  if (here() === '/settings') go(cameFrom() || '/')
}

async function save(list: Setting[]) {
  const changes = differing(list, drafts.get('settings'))
  if (Object.keys(sent).length || !changes.length) return
  const values = Object.fromEntries(changes.map(s => [s.key, draftOf(s)]))
  sent = values
  const {problem} = await post('/settings', values)
  sent = {}
  last.set({problem})
  if (problem) {
    if (here() !== '/settings') return say(`Not saved. ${problem}`)
    return void setTimeout(() => document.querySelector('#main [role=alert]')?.scrollIntoView({block: 'center'}))
  }
  say('Settings saved.')
  settled(values)
  for (const [key, value] of Object.entries(values)) if (drafts.get('settings')[key] === value) drafts.put('settings', key)  // what was changed since then is still a change
  leave()
  void load()
}

function Fields({list}: {list: Setting[]}) {
  const typed = drafts.use('settings'), problem = last.use('problem'), n = differing(list, typed).length
  // One that was saved elsewhere as it is typed here is no change any more.
  useEffect(() => { for (const s of list) if (s.key in drafts.get('settings') && !(s.key in sent) && draftOf(s) === s.value) drafts.put('settings', s.key) }, [list])
  useEffect(() => { if (!n && problem) last.set({problem: ''}) }, [n])
  const submit = (e: FormEvent) => {
    e.preventDefault()
    void save(list)
  }
  function discard() {
    for (const s of list) drafts.put('settings', s.key)
    leave()
  }
  return <form className={`stack ${css.form}`} style={{gap: 16}} noValidate onSubmit={submit}>
    <div className="stack" style={{gap: 16}}>{[...new Set(list.map(s => s.group))].map(g => <Panel key={g}>
      <Head name={g}><span className="soft push">{several(list.filter(s => s.group === g).length, 'setting')}</span></Head>
      {list.filter(s => s.group === g).map(s => <One key={s.key} s={s} value={draftOf(s, typed)} />)}</Panel>)}</div>
    <p className="notice bad" role="alert" hidden={!problem || !n}>{problem}</p>
    <div className="foot" hidden={!n}><span className="grow amber" role="status">{several(n, 'change')}, not saved yet</span>
      <button type="button" className="key" id="discard" onClick={discard}>Discard</button><button className="act" id="save">Save settings</button></div></form>
}

export function Settings() {
  const settings = useSettings(), unread = useUnread(), typed = drafts.use('settings')
  const list = settings ?? (Object.keys(typed).length ? settingsNow() : null)  // what is changed stays, also while they can't be read
  return <Screen trail={[['Settings', '/settings']]} side={<MarksPanel />}>{list ? <>
    <div className="stack"><Title>Settings</Title><p className="soft">A task that runs now keeps the settings it started with.</p></div><Fields list={list} /></>
    : unread ? <Wrong>The settings can’t be read. {unread}</Wrong> : <Reading what="Settings">Reading the settings…</Reading>}</Screen>
}
