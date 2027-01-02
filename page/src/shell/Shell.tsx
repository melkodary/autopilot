// What stays while you go from screen to screen: the top, the menu, and what reads the queue again.
import {useEffect} from 'react'
import {Outlet, useLocation} from 'react-router'
import {check, isLoading, load, running, useIdeas, useMarks, useNights, useProgram, useProgramRead, useQueue, useSessions, useSettings, useUsage} from '../api/queries'
import {dropped} from '../lib/dragging'
import {partsOf} from '../lib/place'
import {said, say} from '../lib/say'
import {Wrong} from '../parts/Basics'
import {Guard} from '../parts/Guard'
import {Screen} from '../parts/Screen'
import {Menu} from './Menu'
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

/** GitHub is asked about a task once it is opened, or its decisions are. Going from one of them to the next isn't opening it again. */
function useOpened() {
  const [, screen, id] = partsOf(useLocation().pathname) ?? [], task = id && ['queue', 'decisions'].includes(screen) ? id : ''
  useEffect(() => { if (task) void check(task) }, [task])
}

export function Shell() {
  useAll()
  useOpened()
  const {pathname} = useLocation(), broken = (why: string) => <Screen trail={pathname === '/' ? [] : [['Not shown', pathname]]}><Wrong>Something went wrong on this screen: {why}</Wrong></Screen>
  const text = said.use('text'), undo = said.use('undo')
  return <><Guard at={pathname}><Top /></Guard><div className="shell"><Guard at={pathname}><Menu /></Guard><Guard at={pathname} instead={broken}><Outlet /></Guard></div><p id="said" role="status">{text ? <><span>{text}</span>{undo ? <button className="key" onClick={() => { say(''); undo() }}>Undo</button> : null}</> : null}</p></>
}
