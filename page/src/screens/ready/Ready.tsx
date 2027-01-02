// The ready-made tasks: what each is, with the buttons to queue, adjust, edit and remove it.
import {useQueue} from '../../api/queries'
import {openMade, putBack, queueMade, removeMade, useRepo} from '../../api/ready'
import type {Made, Queue} from '../../api/server'
import {adjustAt, readyAt, taskAt} from '../../lib/place'
import {day, several, upper} from '../../lib/text'
import {Busy, Button, Head, Panel, Title, To} from '../../parts/Basics'
import {TypeTag} from '../../parts/Chip'
import {Icon} from '../../parts/Icon'
import {After, RepoChoice, useWhere} from '../../parts/Made'
import {QuickPanel} from '../../parts/Quick'
import {RoomPanel} from '../../parts/Room'
import {Screen} from '../../parts/Screen'
import {doing} from '../../state'
import {LIST, useNoMade} from './MadeForm'
import s from './Ready.module.css'

function Own({m, q, repo}: {m: Made, q: Queue, repo: string}) {
  const {task, word, tone, last} = useWhere(m, q, repo), busy = !!doing.use('making')[`${repo} ${m.id}`], going = !!doing.use('changing')[m.id], id = `ready-${m.id}`
  return <li className={s.own}><div className="grow"><span className="name"><b>{m.name}</b><TypeTag type={m.type} /></span>{m.gives ? <span className="under small soft">{m.gives}</span> : null}
    <span className="under small soft">{m.model ? upper(m.model) : 'Your default model'} · {m.effort || 'your default'} effort{last ? ` · Last ran ${day(last)} in ${repo}` : ''}</span></div>
    <div className="row">{task ? <To id={id} to={taskAt(task)} className="key" aria-label={`${word}: ${m.name}`}><span className={tone}>{word}</span><Icon what="go" /></To>
      : <Button id={id} className="key" off={busy} aria-label={`Queue ${m.name}`} onClick={() => queueMade(m)}><Busy busy={busy} what="add" />Queue</Button>}
      <To id={`adjust-${m.id}`} to={adjustAt(m.id)} className="key" aria-label={`Adjust first: ${m.name}`}>Adjust first</To>
      <To id={`change-${m.id}`} to={readyAt(m.id)} className="icon" title="Edit" aria-label={`Edit ${m.name}`}><Icon what="edit" /></To>
      <Button id={`drop-${m.id}`} className="icon" title="Remove" off={going} aria-label={`Remove ${m.name}`} onClick={() => removeMade(m)}><Busy busy={going} what="remove" /></Button></div></li>
}
function Broken({id, problem}: {id: string, problem: string}) {
  const busy = !!doing.use('changing')[id]
  return <li className={s.own}><div className="grow"><b>{id}</b><span className="under small red">Can’t be used: {problem}</span></div>
    <div className="row"><Button id={`file-${id}`} className="key" off={busy} aria-label={`Open the file of ${id}`} onClick={() => openMade(id)}>Open the file</Button></div></li>
}

function List({q}: {q: Queue}) {
  const repo = useRepo(q), busy = !!doing.use('changing')['put back'], {all, broken, removed = 0} = q.ready_made!
  return <><div className="stack"><Title>Ready-made tasks</Title><p className="soft">Each one queues a task for the repo you choose, with the text kept here. A task that is queued already keeps the text it got.</p></div>
    <Panel><Head name={several(all.length, 'ready-made task')}><span className="push"><RepoChoice q={q} /></span></Head>
      {all.length + broken.length ? <ul className="lines">{all.map(m => <Own key={m.id} m={m} q={q} repo={repo} />)}{broken.map(b => <Broken key={b.id} {...b} />)}</ul>
        : <p className="body soft">You removed them all. Put the examples back, or make a new one.</p>}
      <After q={q} /></Panel>
    <div className="row"><To id="new-made" to={readyAt('new')} className="act"><Icon what="add" />New ready-made task</To>
      {removed ? <Button id="put-back" className="key" off={busy} onClick={putBack}><Busy busy={busy} what="back" />Put back {several(removed, 'example')} you removed</Button> : null}</div></>
}

export function Ready() {
  const q = useQueue(), none = useNoMade('Ready-made tasks')
  return <Screen trail={[LIST]} side={<><QuickPanel /><RoomPanel /></>}>{none ?? <List q={q!} />}</Screen>
}
