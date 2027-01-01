// A mockup in a task's PR.
import {useLayoutEffect, useState} from 'react'
import {useParams} from 'react-router'
import {query} from '../../api/client'
import {useMockups, useNights, useQueue} from '../../api/queries'
import {cameFrom, here, mockupAt, nightAt, taskAt, type Crumb} from '../../lib/place'
import {Reading, Title, To, Wrong} from '../../parts/Basics'
import {Screen} from '../../parts/Screen'
import {NightsList} from '../../parts/Side'
import {find} from '../../tasks'
import s from './Mockup.module.css'

const number = (t: {pr?: string | null}) => t.pr?.split('/').pop()
const backs: Record<string, string> = {}  // {what names the PR: the address of the screen it was opened from}

/** The screen it was opened from. Else the task's own, in the queue or where it ran, as the queue forgets what was done long ago. */
function useHome(id: string, pr: string): [Crumb, Crumb] {
  const key = `${id}/${pr}`, queue = useQueue(), nights = useNights(), [, again] = useState('')
  useLayoutEffect(() => {  // where it came from is known once it is open
    const came = cameFrom() ?? ''
    if (/^\/(queue|nights)\/./.test(came)) again(backs[key] = came)
  })
  const ran = (nights ?? []).flatMap(night => night.tasks.map((t, i) => ({t, at: nightAt(night, i + 1), up: [night.label, nightAt(night)] as Crumb})))
  const shown = find(queue, queue?.inside[id] ?? id) ?? find(queue, id)
  const run = ran.find(r => r.at === backs[key] && r.t.task === id) ?? (!(shown && number(shown.t as {pr?: string}) === pr) ? ran.findLast(r => r.t.task === id && number(r.t) === pr) : undefined)
  return run ? [run.up, [run.t.name, run.at]] : [['Queue', '/queue'], [shown?.t.name || 'A task', taskAt(id)]]
}

// Whether the mockup has the keys: the page then hears none, not even Escape.
const keys = () => { document.documentElement.dataset.keys = document.activeElement?.id === 'mockup' ? 'mockup' : '' }
addEventListener('blur', keys)
addEventListener('focus', keys)
addEventListener('focusin', keys)

const file = (path: string) => path.replace(/^(.*\/)?mockups\//i, '').replace(/\.html$/i, '')

export function Mockup() {
  const {id, pr, n} = useParams() as {id: string, pr: string, n: string}, {list, asked} = useMockups(id, pr, false), up = useHome(id, pr), at = /^[1-9]\d*$/.test(n) ? +n - 1 : -1, one = list?.[at]
  if (!one) return <Screen trail={[...up, ['Mockup', here()]]} side={<NightsList />}>{asked ? <Wrong more={<To id="to-task" to={up[1][1]!} className="key">Back to the task</To>}>{list ? 'There is no such mockup in this task’s PR.' : 'GitHub can’t be read now, so the mockup can’t be shown.'}</Wrong>
    : <Reading what="Looking for the mockup">Asking GitHub…</Reading>}</Screen>
  const src = `/api${query('/mockup', {task: id, pr, blob: one.blob})}`, many = list!.length > 1
  return <Screen full trail={[...up, [many ? `Mockup ${at + 1} of ${list!.length}` : 'Mockup', here()]]} lines={{all: list!.map((_, i) => mockupAt(id, pr, i + 1)), at}}>
    <div className={s.shown}><Title className="sr">{file(one.path)}</Title>{many ? list!.map((m, i) => <To key={i} id={`mockup-${i + 1}`} to={mockupAt(id, pr, i + 1)} className="key" aria-current={i === at ? 'page' : undefined}>{file(m.path)}</To>) : null}</div>
    {/* It is code that a worker wrote. Without `allow-same-origin`, it can't reach this page or what it can do. */}
    <iframe key={src} className={s.frame} id="mockup" title={`Mockup: ${file(one.path)}`} sandbox="allow-scripts" src={src} /></Screen>
}
