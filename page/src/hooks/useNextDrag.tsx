// Moving the tasks that are next, in the queue and on the overview.
import type {ReactNode} from 'react'
import {move} from '../api/actions'
import {useQueue} from '../api/queries'
import type {Task} from '../api/server'
import {sentFirst} from '../tasks'
import {useDrag} from './useDrag'

/** `shown` is how many of them are on the screen. `before` is called before one is moved to a place by key, and returns whether it can't be. */
export function useNextDrag(shown: number, before?: (to: number) => boolean) {
  const queue = useQueue(), line = queue?.tonight ?? [], movable = line.filter(t => !t.changes).length > 1
  const drag = useDrag<HTMLOListElement>({ids: line.map(t => t.id), shown, least: queue ? sentFirst(queue) : 0, move, before})
  /** The handle of a row, if its task can be moved: it is ready, and there is another one that can. */
  const grip = (t: Pick<Task, 'id' | 'name' | 'ready' | 'changes'>): ReactNode => t.ready && !t.changes && movable ? drag.grip(t) : null
  return {...drag, grip, movable}
}
