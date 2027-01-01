// What stays while you go from screen to screen: the top, the menu, and what reads the queue again.
import {useEffect} from 'react'
import {Outlet, useLocation} from 'react-router'
import {check, isLoading, load, running, useIdeas, useMarks, useNights, useProgram, useQueue, useSessions, useSettings, useUsage} from '../api/queries'
import {dropped} from '../lib/dragging'
import {said} from '../lib/say'
import {Menu} from './Menu'
import {Top} from './Top'

const ids = (list: string[]) => [...list].sort().join(' ')

/** All that is always kept up to date, whatever is on the screen. */
function useAll() {
  useUsage(); useNights(); useSettings(); useMarks(); useIdeas(); useSessions()
  const queue = useQueue(), program = useProgram()
  // A task started or ended since the queue was read.
  const behind = !!queue && !!program?.running && ids(program.running) !== ids(running(queue).map(t => t.id))
  useEffect(() => { if (behind && !isLoading() && !dropped()) void load() }, [behind, program])
}

/** GitHub is asked about a task once it is opened, or its decisions are. Going from one of them to the next isn't opening it again. */
function useOpened() {
  const [, screen, id] = useLocation().pathname.split('/'), task = id && ['queue', 'decisions'].includes(screen) ? id : ''
  useEffect(() => { if (task) void check(decodeURIComponent(task)) }, [task])
}

export function Shell() {
  useAll()
  useOpened()
  return <><Top /><div className="shell"><Menu /><Outlet /></div><p id="said" role="status">{said.use('text')}</p></>
}
