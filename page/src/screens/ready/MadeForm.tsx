// Writing a ready-made task: a new one, and an edit of one.
import {useParams} from 'react-router'
import {useQueue} from '../../api/queries'
import type {Queue} from '../../api/server'
import {go, readyAt, type Crumb} from '../../lib/place'
import {Line, List, To, Title, Wrong} from '../../parts/Basics'
import {TypeMark} from '../../parts/Chip'
import {Screen} from '../../parts/Screen'
import {TYPES, known, type TypeName} from '../../parts/types'
import {canChangeMade, madeOf} from '../../tasks'
import {Field, Hint, News, Other, Select, Types, useForm, useNoQueue} from '../form/Form'
import {forms, make, renewed, submitMade, titled, touched, write, type Form, type Slot} from '../form/writing'

export const LIST: Crumb = ['Ready-made tasks', '/ready']
/** Before there is a queue, or from a server that can't change them yet. Else nothing. */
export function useNoMade(what: string) {
  const queue = useQueue(), none = useNoQueue(what)
  return none ?? (canChangeMade(queue) ? null : <Wrong>The page is still the one from before an update, which can’t change the ready-made tasks. It starts again by itself.</Wrong>)
}

/** All of them, with the open one marked. */
function Around({id, fresh}: {id?: string, fresh?: Form | null}) {
  const q = useQueue()
  if (!canChangeMade(q)) return null
  const {all} = q!.ready_made!
  return <List name="Ready-made tasks" more={<To id="side-ready" to="/ready" className="push">All {all.length}</To>}>
    {all.map(m => <Line key={m.id} id={`side-made-${m.id}`} to={readyAt(m.id)} on={m.id === id}><span className="grow">{m.name}</span><TypeMark type={m.type} /></Line>)}
    {id ? null : <li><span className="line" aria-current="true"><span className="grow">{fresh?.values.name || 'The new one'}</span><TypeMark type={fresh?.values.type} /><span className="chip green">New</span></span></li>}</List>
}

function Fields({f, slot, queue}: {f: Form, slot: Slot, queue: Queue}) {
  const {values: v} = f, words = TYPES[known(v.type) as TypeName] ?? TYPES.custom, {models, efforts} = queue.form
  function discard() {
    go('/ready')
    forms.set({[slot]: null})
  }
  return <form className="stack" style={{gap: 16}} onSubmit={e => { e.preventDefault(); void submitMade(slot) }}>
    <News f={f} slot={slot} queue={queue} />
    <Types f={f} slot={slot} all={['research', 'spec', 'custom']} required><p className="small soft">A build needs a spec and a PR review needs a PR. Those differ each time, so they can’t be ready-made.</p></Types>
    <div className="panel body stack fields">
      <div className="some"><Field of="name" label="Name"><input id="f-name" name="name" maxLength={40} required autoComplete="off" aria-describedby="h-name" value={v.name} onChange={e => write(slot, 'name', e.target.value)} />
        <Hint id="h-name">Its button says this, and each task gets it with the day after it.</Hint></Field>
        <Field of="gives" label="What you get"><input id="f-gives" name="gives" maxLength={60} autoComplete="off" aria-describedby="h-gives" value={v.gives} onChange={e => write(slot, 'gives', e.target.value)} />
          <Hint id="h-gives">Optional. A few words under the name, such as “One PR with the safe updates”.</Hint></Field></div>
      <Field of="task" label={words.ask}><textarea id="f-task" name="task" rows={f.id ? 12 : 6} required aria-describedby="h-task" dir="auto" value={v.task} onChange={e => write(slot, 'task', e.target.value)} />
        <Hint id="h-task">It has to make sense in each of your repos. Say also what to do when there is nothing to change.</Hint></Field>
      <Field of="sources" label="Sources"><textarea id="f-sources" name="sources" className="mono" rows={2} aria-describedby="h-sources" spellCheck={false} dir="auto" value={v.sources} onChange={e => write(slot, 'sources', e.target.value)} />
        <Hint id="h-sources">Optional, one per line: a link, or a path that exists in each repo you use this for.</Hint></Field>
      <div className="some"><Field of="model" label="Model"><Select f={f} slot={slot} name="model" all={[['', 'Your default'], ...titled(models)]} /></Field>
        <Field of="effort" label="Effort"><Select f={f} slot={slot} name="effort" all={[['', 'Your default'], ...titled(efforts)]} /></Field></div></div>
    {f.problem ? <p className="notice bad" role="alert" id="f-problem">{f.problem}</p> : null}
    <div className="row"><button className="act" id="f-send">{f.sending ? 'Saving…' : f.id ? 'Save' : 'Keep it'}</button><button type="button" className="key" id="f-discard" onClick={discard}>Discard</button>
      {f.id ? <span className="soft">Tasks that are queued already don’t change.</span> : null}</div></form>
}

export function NewMade() {
  const name = 'New ready-made task', queue = useQueue(), none = useNoMade(name), shows = !none
  const f = useForm('making', () => true, () => shows ? make(queue!, undefined, undefined, true) : null, f => shows ? renewed(f, queue!) : f)
  return <Screen trail={[LIST, [name, readyAt('new')]]} side={<Around fresh={f} />}>{none ?? <><Title>{name}</Title><Fields key={f!.n} f={f!} slot="making" queue={queue!} /></>}</Screen>
}

export function EditMade() {
  const id = useParams().id!, queue = useQueue(), none = useNoMade('Edit a ready-made task'), kept = forms.use('changing'), m = madeOf(queue, id)
  const other = kept && kept.id !== id && touched(kept).length > 0 ? kept : null, mine = kept?.id === id && touched(kept).length > 0, shows = !none && !other && (!!m || mine)
  const f = useForm('changing', f => !shows || f.id === id, () => shows ? make(queue!, id, undefined, true) : null, f => shows ? renewed(f, queue!) : f), name = m?.name ?? id
  const all = queue?.ready_made?.all.map(m => m.id) ?? []
  const main = none ?? (other ? <Other slot="changing" to={readyAt(other.id!)} text="You have an edit of another ready-made task that isn’t saved. The page keeps one edit at a time." go="Go to that edit" drop="Discard it and edit this one" />
    : !shows ? <Wrong more={<To id="back" to="/ready" className="key">See the ready-made tasks</To>}>There is no ready-made task at this address, or its file can’t be used.</Wrong>
      : <><Title>Edit “{name}”</Title><Fields key={f!.n} f={f!} slot="changing" queue={queue!} /></>)
  return <Screen trail={[LIST, [name, readyAt(id)]]} lines={{all: all.map(readyAt), at: all.indexOf(id)}} side={<Around id={id} />}>{main}</Screen>
}
