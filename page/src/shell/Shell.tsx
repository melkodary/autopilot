// What stays while you go from screen to screen: the top, the menu, and what reads the queue again.
import {useEffect} from 'react'
import {Outlet, useLocation} from 'react-router'
import {undoLine} from '../api/actions'
import {check, isLoading, load, queueNow, running, useIdeas, useMarks, useNights, useProgram, useProgramRead, useQueue, useSessions, useSettings, useUsage} from '../api/queries'
import {dropped} from '../lib/dragging'
import {activity, canUndo} from '../lib/activity'
import {isOn} from '../lib/features'
import {$, go, here, isForPage, partsOf, taskAt} from '../lib/place'
import {said, say} from '../lib/say'
import {Wrong} from '../parts/Basics'
import {Guard} from '../parts/Guard'
import {Screen} from '../parts/Screen'
import {Menu} from './Menu'
import {Palette, openPalette} from './Palette'
import {Top} from './Top'

const ids = (list: string[]) => [...list].sort().join(' ')

/** All that is always kept up to date, whatever is on the screen. */
function useAll() {
  useUsage(); useNights(); useSettings(); useMarks(); useIdeas(); useSessions()
  const queue = useQueue(), program = useProgram(), read = useProgramRead()
  // A task started or ended since the queue was read. Each reading of the program looks again, as the queue may be from just before that.
  const behind = !!queue && !!program?.running && ids(program.running) !== ids(running(queue).map(t => t.id))
  useEffect(() => { if (behind && !isLoading() && !dropped()) void load() }, [behind, read])
}

/** J and K: the focus goes to the next or the previous row, of the list at the side if it is there, else of the screen. */
function moveRow(by: number) {
  const now = document.activeElement, from = now && $('side')?.contains(now) ? $('side')! : $('main')!
  const all = [...from.querySelectorAll<HTMLElement>('a.line, button.line, label.line:has(input[type=checkbox])')].filter(e => e.getClientRects().length)
  const at = all.findIndex(e => e.contains(now))
  const after = (e: HTMLElement) => !!now && !!(now.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING)
  const to = at >= 0 ? all[Math.max(0, Math.min(all.length - 1, at + by))] : by > 0 ? all.find(after) ?? all.at(-1) : all.findLast(e => !after(e)) ?? all[0]
  const focus = to?.matches('label') ? to.querySelector<HTMLElement>('input')! : to
  focus?.focus({preventScroll: true})
  focus?.scrollIntoView({block: 'nearest'})
}
/** What the newest "Undo" that is still offered does. */
function undoLast() {
  const lines = activity.get('lines'), last = lines.findLast(l => canUndo(l, lines, queueNow()))
  if (last) void undoLine(last.id)
}

/** The keys of the page. ⌘K works anywhere, and the others when the focus is in no field and nothing else is open. */
function useKeys() {
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        openPalette('find')
        return
      }
      const key = e.key === '?' ? '?' : e.key.toLowerCase()
      if (!isForPage(e, key === '?') || !isOn('keys') || $('activity-list') || $('bell-list')) return
      const decision = partsOf(here())?.[1] === 'decisions' && partsOf(here())?.[3]
      if (key === 'j' || key === 'k') moveRow(key === 'j' ? 1 : -1)
      else if (e.repeat) return
      else if (key === '?') openPalette('keys')
      else if (key === 'z') undoLast()
      else if (key === 'g') {
        const need = queueNow()?.needs[0]
        if (!need) return
        go(taskAt(need.task))
      } else if ((key === '1' || key === '2') && decision) $(key === '1' ? 'keep' : 'other')?.click()
      else return
      e.preventDefault()
    }
    addEventListener('keydown', press)
    return () => removeEventListener('keydown', press)
  }, [])
}

/** GitHub is asked about a task once it is opened, or its decisions are. Going from one of them to the next isn't opening it again. */
function useOpened() {
  const [, screen, id] = partsOf(useLocation().pathname) ?? [], task = id && ['queue', 'decisions'].includes(screen) ? id : ''
  useEffect(() => { if (task) void check(task) }, [task])
}

export function Shell() {
  useAll()
  useOpened()
  useKeys()
  const {pathname} = useLocation(), broken = (why: string) => <Screen trail={pathname === '/' ? [] : [['Not shown', pathname]]}><Wrong>Something went wrong on this screen: {why}</Wrong></Screen>
  const text = said.use('text'), undo = said.use('undo')
  return <><Guard at={pathname}><Top /></Guard><div className="shell"><Guard at={pathname}><Menu /></Guard><Guard at={pathname} instead={broken}><Outlet /></Guard></div><Guard at={pathname}><Palette /></Guard><p id="said" role="status">{text ? <><span>{text}</span>{undo ? <button className="key" onClick={() => { say(''); undo() }}>Undo</button> : null}</> : null}</p></>
}
