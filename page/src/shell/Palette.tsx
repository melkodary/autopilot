// "Find or do anything": the field at the top, the list that ⌘K opens, and the list of the keys that ? shows.
import {useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode} from 'react'
import {flushSync} from 'react-dom'
import {useLocation} from 'react-router'
import {useNights, useProgram, useQueue, useSettings} from '../api/queries'
import {commands, find, type Command} from '../lib/commands'
import {$, here, partsOf} from '../lib/place'
import {Store} from '../lib/store'
import {Icon} from '../parts/Icon'
import css from './Palette.module.css'

export const palette = new Store({open: null as 'find' | 'keys' | null, task: null as string | null, back: null as HTMLElement | null})

/** The task whose row has the focus, or else the one that is open. */
function taskHere() {
  const e = document.activeElement, row = e?.closest('li[data-to]')?.getAttribute('data-to') ?? e?.closest('a[href^="/queue/"]')?.getAttribute('href')
  const [, screen, id] = partsOf(row ?? here()) ?? []
  return (screen === 'queue' || screen === 'decisions') && id ? id : null
}
export function openPalette(which: 'find' | 'keys') {
  if (palette.get('open') === which) return
  const back = palette.get('open') ? palette.get('back') : document.activeElement as HTMLElement
  palette.set({open: which, back, task: palette.get('open') ? palette.get('task') : taskHere()})
}
/** Closes it, puts the focus where it was, and then does what was chosen. */
function close(then?: () => void) {
  const back = palette.get('back')
  flushSync(() => palette.set({open: null}))
  back?.focus({preventScroll: true})
  then?.()
}

export const FindField = () => <button className={css.field} id="find" onClick={() => { $('find')?.focus(); openPalette('find') }}>
  <Icon what="research" /><span className={css.label}>Find or do anything</span><kbd className={css.label}>⌘K</kbd></button>

/** A `dialog` that is open for as long as it is drawn. The browser keeps the focus in it. */
function Dialog({label, onKey, children}: {label: string, onKey?: (e: KeyboardEvent) => void, children: ReactNode}) {
  const box = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => {
    box.current!.showModal()
    box.current!.querySelector('input')?.focus()
  }, [])
  function press(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault()  // so that the page doesn't go up a level with it
      close()
    } else onKey?.(e)
  }
  const beside = (e: MouseEvent) => { if (e.target === box.current) close() }
  return <dialog ref={box} className={css.dialog} aria-label={label} onKeyDown={press} onMouseDown={beside} onCancel={e => { e.preventDefault(); close() }}>{children}</dialog>
}

const HEADS: Record<string, string> = {here: 'Here', anywhere: 'Anywhere'}
function Find() {
  const queue = useQueue(), nights = useNights(), settings = useSettings(), program = useProgram(), task = palette.use('task')
  const [typed, setTyped] = useState(''), [chosen, choose] = useState<string>()
  const lines = find(commands(queue, nights, settings, program, task), typed), at = Math.max(0, lines.findIndex(l => l.id === chosen))
  // The line stays the chosen one when a newer queue moves it, or Enter would do another than the one that was read.
  if (queue && lines.length && lines[at].id !== chosen) choose(lines[at].id)
  useLayoutEffect(() => { $(`palette-${at}`)?.scrollIntoView({block: 'nearest'}) }, [at])
  const type = (words: string) => { setTyped(words); choose(undefined) }
  const run = (line: Command) => close(line.run)
  function onKey(e: KeyboardEvent) {
    if (e.nativeEvent.isComposing) return
    const line = lines[at]
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') choose(lines[(at + (e.key === 'ArrowDown' ? 1 : lines.length - 1)) % Math.max(1, lines.length)]?.id)
    else if (e.key === 'Enter') { if (line && !e.repeat) run(line) }
    else if (e.key === 'Tab') { if (line?.name) type(`${line.name} `) }
    else return
    e.preventDefault()
  }
  const heading = (l: Command, i: number) => !typed.trim() && HEADS[l.group] && lines[i - 1]?.group !== l.group
    ? <li key={`head-${l.group}`} role="presentation" className={css.head}>{l.group === 'here' ? l.hint ? `Here · ${l.hint}` : 'Here' : HEADS[l.group]}</li> : null
  return <Dialog label="Find or do anything" onKey={onKey}>
    <input className={css.input} id="palette-field" type="text" role="combobox" aria-expanded="true" aria-controls="palette-list" aria-autocomplete="list" aria-label="Find or do anything"
      aria-activedescendant={lines.length ? `palette-${at}` : undefined} placeholder="Find a task, a setting, or something to do" autoComplete="off" spellCheck={false} value={typed} onChange={e => type(e.target.value)} />
    <ul className={css.list} id="palette-list" role="listbox" aria-label="What can be found and done">
      {lines.flatMap((l, i) => [heading(l, i), <li key={l.id} id={`palette-${i}`} role="option" aria-selected={i === at} data-id={l.id} className={css.option}
        onMouseMove={() => choose(l.id)} onMouseDown={e => e.preventDefault()} onClick={() => run(l)}>
        <span className={css.text} dir="auto">{l.text}</span>{l.hint && (l.group === 'task' || typed.trim()) ? <span className="small soft">{l.hint}</span> : null}{i === at ? <kbd>↵</kbd> : null}</li>])}
    </ul>
    {lines.length ? null : <p className={css.none}>Nothing found.</p>}
  </Dialog>
}

const KEYS = [['J, K', 'The focus goes to the next or the previous row of the queue, or of the list at the side'], ['Enter', 'Opens the row'],
  ['G', 'Opens the first task that needs you'], ['1, 2', 'On a decision’s screen: “Keep it” and “The other way”'], ['Z', 'What the newest “Undo” of the activity does, if it is still offered'],
  ['?', 'Shows this table, and Esc closes it']]
const KeysList = () => <Dialog label="Keys"><div className={css.keys} id="keys-list"><h2>Keys</h2>
  <table><tbody>{KEYS.map(([key, does]) => <tr key={key}><th scope="row"><kbd>{key}</kbd></th><td>{does}</td></tr>)}</tbody></table></div></Dialog>

export function Palette() {
  const open = palette.use('open'), {pathname} = useLocation()
  useEffect(() => { palette.set({open: null}) }, [pathname])  // such as by the browser's own buttons
  return open === 'find' ? <Find /> : open === 'keys' ? <KeysList /> : null
}
