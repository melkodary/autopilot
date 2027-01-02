// The overview: what runs, what needs you and what is next.
import {useIdeas, useProgram, useQueue, useTrouble} from '../../api/queries'
import {useNextDrag} from '../../hooks/useNextDrag'
import {say} from '../../lib/say'
import {HOW_TO_ADD, ago, several} from '../../lib/text'
import {Count, Head, Panel, Title, To} from '../../parts/Basics'
import {BrakePanel} from '../../parts/Brake'
import {Label} from '../../parts/Chip'
import {Front} from '../../parts/Front'
import {Icon} from '../../parts/Icon'
import {isLate, waitingIdeas} from '../../parts/ideas'
import {QuickPanel} from '../../parts/Quick'
import {RoomPanel} from '../../parts/Room'
import {Row} from '../../parts/Row'
import {Blank, RunningPanel, turn, underNeed} from '../../parts/Running'
import {Screen} from '../../parts/Screen'
import {DonePanel} from '../../parts/Side'
import {NeedRows} from '../../parts/Stack'
import {doing} from '../../state'
import {rows, type Kind, type NeedRow, type Rows} from '../../tasks'
import {ReadyMadePanel} from './ReadyMade'
import s from './Home.module.css'

const MOST = 3
const More = ({kind, children}: {kind: Kind, children: string}) => <To id={`more-${kind}`} to="/queue" aim={kind}>{children}</To>
const All = ({kind, n}: {kind: Kind, n: number}) => <To id={`open-${kind}`} to="/queue" aim={kind}>{n > MOST ? `All ${n}` : 'In the queue'}</To>

const need = (n: NeedRow) => <Row key={n.id} t={n} first={<Label>{n.kind}</Label>} under={n.on ? underNeed(n) : null} last={n.at ? ago(n.at) : ''}><Front of={{kind: 'needs', t: n}} /></Row>

function Needs({list}: {list: NeedRow[]}) {
  // One line for the ideas that have waited long.
  const late = waitingIdeas(useIdeas()).filter(isLate).length
  const ideas = late ? <To id="late-ideas" to="/ideas" className="line"><span className="grow soft">{several(late, 'idea')} {late === 1 ? 'has' : 'have'} waited more than a week to be built</span>See the ideas<Icon what="go" /></To> : null
  if (!list.length) return ideas && <Panel>{ideas}</Panel>
  return <Panel className="alert"><Head name="Needs you"><Count>{list.length}</Count><span className="push"><All kind="needs" n={list.length} /></span></Head>
    <ul className={`lines short ${s.short}`}><NeedRows list={list} draw={need} most={MOST} />{ideas ? <li>{ideas}</li> : null}</ul></Panel>
}

function Next({q}: {q: Rows}) {
  const queue = useQueue()!, program = useProgram(), {next: list, paused, waiting, ready, ...rest} = q
  doing.use('starting')
  const drag = useNextDrag(Math.min(list.length, MOST), to => {
    if (to >= MOST) say('The overview shows only the first ones. Open the queue to move it further down.')
    return to >= MOST
  })
  const empty = !paused.length && !waiting.length && !ready.length && !list.length && !Object.values(rest).flat().length
  return <Panel><Head name="Next"><Count>{list.length}</Count><span className="push">
    {paused.length ? <More kind="paused">{`${paused.length} paused`}</More> : null}{waiting.length ? <More kind="waiting">{`${waiting.length} waiting`}</More> : null}
    {ready.length ? <More kind="ready">{`${ready.length} to spec or build`}</More> : null}<All kind="next" n={list.length} /></span></Head>
    {list.length ? <ol className={`lines short ${s.short}`} id="tonight" ref={drag.list}>{list.slice(0, MOST).map((t, i) =>
      <Row key={t.id} t={t} first={<span className="n">{i + 1}</span>} last={turn(t, queue, program, true)} grip={drag.grip(t)} className={drag.look(t.id)}><Front of={{kind: 'next', t}} /></Row>)}</ol>
      : <p className="body">Nothing is ready to run.{empty ? <span className="soft"> The queue is empty. {HOW_TO_ADD}</span> : null}</p>}</Panel>
}

export function Home() {
  const queue = useQueue(), trouble = useTrouble(), q = queue && rows(queue)
  return <Screen side={<><QuickPanel /><RoomPanel /><BrakePanel /><DonePanel /></>}><Title className="sr">Overview</Title>
    {q ? <><RunningPanel list={q.running} full /><Needs list={q.needs} /><Next q={q} /><ReadyMadePanel /></> : trouble ? null : <Blank />}</Screen>
}
