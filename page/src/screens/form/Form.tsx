// Adding and editing a task. The form of a ready-made one is made of the same pieces.
import {useLayoutEffect, type ReactNode} from 'react'
import {flushSync} from 'react-dom'
import {useParams} from 'react-router'
import {useChecking, useMarks, useNights, useQueue, useTrouble} from '../../api/queries'
import {useRepo} from '../../api/ready'
import type {Queue} from '../../api/server'
import {$, cameFrom, editAt, go, here, taskAt, type Crumb} from '../../lib/place'
import {upper} from '../../lib/text'
import {Reading, Title, To, Wrong} from '../../parts/Basics'
import {TypeMark} from '../../parts/Chip'
import {Icon} from '../../parts/Icon'
import {Screen} from '../../parts/Screen'
import {NextLines} from '../../parts/Side'
import {NO_TYPE, TYPES, known, type TypeName} from '../../parts/types'
import {drafts} from '../../state'
import {canChangeMade, find, member} from '../../tasks'
import {fromChanges, fromMade, fromNext, type From} from './given'
import {canStack, change, choices, forms, keepAsMade, make, nowFor, rebase, renewed, submit, titled, touched, write, type Field as Name, type Form, type Slot} from './writing'

export const Field = ({of, label, children}: {of: string, label: ReactNode, children: ReactNode}) => <div className="field"><label htmlFor={`f-${of}`}>{label}</label>{children}</div>
export const Hint = ({id, children}: {id?: string, children: ReactNode}) => <span className="small soft" id={id}>{children}</span>

export function Select({f, slot, name, all, ...props}: {f: Form, slot: Slot, name: Name, all: [value: string, name: string][], required?: boolean, 'aria-describedby'?: string}) {
  return <select id={`f-${name}`} name={name} value={String(f.values[name])} onChange={e => write(slot, name, e.target.value, e.target.selectedOptions[0]?.text)} {...props}>
    {choices(f, name, all).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
}
const textOf = (f: Form, name: Name, all: [value: string, name: string][]) => choices(f, name, all).find(([value]) => value === f.values[name])?.[1] ?? ''

/** One that changes the group itself: what holds for all of its tasks, and who leads them. */
function GroupFields({f, slot, queue}: {f: Form, slot: Slot, queue: Queue}) {
  const best = queue.edit[f.id!]?.best, {models, efforts} = lists(f, queue)
  const ofTasks = (k: 'model' | 'effort'): [string, string] => ['', `The ${k === 'model' ? 'strongest' : 'highest'} of its tasks${best ? `, now ${upper(best[k])}` : ''}`]
  return <div className="panel body stack fields">
    <Field of="task" label="What holds for all of them"><textarea id="f-task" name="task" rows={3} aria-describedby="h-task" dir="auto" value={f.values.task} onChange={e => write(slot, 'task', e.target.value)} />
      <Hint id="h-task">Optional, such as “They all change the same menu, so look at it as a whole.” Each task keeps its own text.</Hint></Field>
    <div className="some"><Field of="model" label="Model"><Select f={f} slot={slot} name="model" all={[ofTasks('model'), ...models]} /></Field><Field of="effort" label="Effort"><Select f={f} slot={slot} name="effort" all={[ofTasks('effort'), ...efforts]} /></Field></div>
    <p className="small soft">The model and the effort are for the worker that leads them.</p></div>
}
function lists(f: Form, {form, edit}: Queue) {
  const model = f.id ? edit[f.id]?.model : ''
  return {models: titled(model && !form.models.includes(model) ? [...form.models, model] : form.models), efforts: titled(form.efforts),
    earlier: [['', 'Nothing, run it when it’s next'], ...form.earlier.filter(t => t.id !== f.id).map(t => [t.id, t.name])] as [string, string][]}
}

/** The types, as cards. */
export const Types = ({f, slot, all, required, children}: {f: Form, slot: Slot, all: TypeName[], required: boolean, children?: ReactNode}) => <fieldset><legend className="sr">What kind of task</legend><div className="types">{all.map(key => <label key={key} className="type">
  <input type="radio" name="type" value={key} id={`f-type-${key}`} required={required} checked={f.values.type === key} onChange={() => write(slot, 'type', key)} /><span className={`tag ${key}`}><Icon what={key} />{TYPES[key].name}</span><span className="small soft">{TYPES[key].gives}</span></label>)}</div>{children}</fieldset>

/** The types are cards at the top. Then what the task is, and folded under it when and how it runs. */
function TaskFields({f, slot, queue, filling}: {f: Form, slot: Slot, queue: Queue, filling: boolean}) {
  const {values: v} = f, old = !!f.id && !queue.edit[f.id]?.type, words = TYPES[known(v.type) as TypeName] ?? NO_TYPE, stacks = canStack(f, queue), {models, efforts, earlier} = lists(f, queue)
  const count = v.after.split('\n').length
  const said = `${v.after ? `After ${count > 1 ? `${count} tasks` : textOf(f, 'after', earlier).replace(/, in [^,]*$/, '')}${stacks && v.stack ? ', before it is merged' : ''}` : 'When it’s next'} · ${textOf(f, 'model', models)}, ${textOf(f, 'effort', efforts).toLowerCase()}`
  return <>
    <Types f={f} slot={slot} all={Object.keys(TYPES) as TypeName[]} required={!old}>
      {old && !v.type ? <p className="small soft">Not set: this task is from before there were types. It runs as it always did, so you don’t have to choose.</p> : null}</Types>
    <div className="panel body stack fields">
      {f.id ? null : <div className="some"><Field of="name" label="Name"><input id="f-name" name="name" maxLength={50} required autoComplete="off" value={v.name} onChange={e => write(slot, 'name', e.target.value)} /></Field>
        <Field of="repo" label="Repo"><Select f={f} slot={slot} name="repo" required all={queue.form.repos.map(r => [r, r])} /></Field></div>}
      {/* The server writes the text of some types, so only the others have to have one. */}
      <Field of="task" label={words.ask}><textarea id="f-task" name="task" rows={filling ? 15 : 5} aria-describedby="h-task" dir="auto" value={v.task} required={!(v.type === 'build' || v.type === 'review' || v.type === 'spec' && v.sources.trim())} onChange={e => write(slot, 'task', e.target.value)} />
        {words.hint ? <Hint id="h-task">{words.hint}</Hint> : null}</Field>
      <Field of="sources" label={words.sources}><textarea id="f-sources" name="sources" className="mono" rows={2} aria-describedby="h-sources" spellCheck={false} dir="auto" value={v.sources} required={v.type === 'build' || v.type === 'review'} onChange={e => write(slot, 'sources', e.target.value)} />
        <Hint id="h-sources">{words.from}</Hint></Field></div>
    <details className="panel when" open={f.open} onToggle={e => { if (e.currentTarget.open !== f.open) change(slot, {open: e.currentTarget.open}) }}><summary className="fold" id="f-when"><Icon what="go" className="turn" /><span className="grow">When and how it runs</span><span className="said">{said}</span></summary>
      <div className="inside"><div className="some"><Field of="after" label="Run after"><Select f={f} slot={slot} name="after" aria-describedby="h-after" all={earlier} /><Hint id="h-after">It waits until that task is done{stacks && v.stack ? '' : ' and merged'}.</Hint></Field>
        <Field of="model" label="Model"><Select f={f} slot={slot} name="model" all={models} /></Field><Field of="effort" label="Effort"><Select f={f} slot={slot} name="effort" all={efforts} /></Field></div>
        {stacks ? <label className="choice"><input type="checkbox" className="tick" name="stack" id="f-stack" aria-describedby="h-stack" checked={v.stack} onChange={e => write(slot, 'stack', e.target.checked)} /><span>Start before it is merged
          <Hint id="h-stack">It starts from that task’s PR once it is done. If you then reject that PR, this work may be wasted.</Hint></span></label> : null}</div></details></>
}

/** What is different since it was begun. What is typed stays either way. */
export function News({f, slot, queue, from}: {f: Form, slot: Slot, queue: Queue, from?: From}) {
  const now = nowFor(f, queue, from)
  function anew() {
    flushSync(() => forms.set({[slot]: null}))
    ;($('f-task') ?? $('title'))?.focus()
  }
  function mine() {
    flushSync(() => rebase(slot, f, queue))
    $('f-task')?.focus()
  }
  const notice = (text: string, button?: ReactNode) => <div className="notice" role="status"><span className="grow">{text}</span>{button}</div>
  if (from) return (now?.stamp ?? 'null') === f.stamp ? null : notice('This is out of date: what it was filled in from is different since you began. What you typed is still here.', <button type="button" className="key" id="f-anew" onClick={anew}>Drop it and fill it in anew</button>)
  if (!f.id) return null
  return !now ? notice(f.made ? 'This ready-made task was removed, or its file can’t be used any more. What you typed is still here.' : 'This task can’t be edited now: it runs, is paused, or is gone. What you typed is still here.')
    : now.stamp !== f.stamp ? notice(`The ${f.made ? 'file' : 'task'} was changed elsewhere since you began. What you typed is still here, and can’t be saved over the new one just like that.`, <button type="button" className="key" id="f-mine" onClick={mine}>Keep what I typed, take the rest from the new one</button>) : null
}

function Fields({f, slot, queue, from}: {f: Form, slot: Slot, queue: Queue, from?: From}) {
  function discard() {
    const came = cameFrom()
    go(came && came !== here() ? came : '/')
    forms.set({[slot]: null})
  }
  const fresh = f.group ? 'A change gives the group a fresh start, also when it was stuck.' : f.id && queue.inside[f.id] ? 'A change gives its whole group a fresh start, also when that was stuck.' : 'A change gives the task a fresh start, also when it was stuck.'
  return <form className="stack" style={{gap: 16}} onSubmit={e => { e.preventDefault(); void submit(slot, queue, from) }}>
    <News f={f} slot={slot} queue={queue} from={from} />
    {f.group ? <GroupFields f={f} slot={slot} queue={queue} /> : <TaskFields f={f} slot={slot} queue={queue} filling={!!from} />}
    {f.id ? <p className="small soft">{fresh}</p> : null}
    {f.problem ? <p className="notice bad" role="alert" id="f-problem">{f.problem}</p> : null}
    <div className="row"><button className="act" id="f-send">{f.sending ? f.id ? 'Saving…' : 'Adding…' : f.id ? 'Save' : 'Add to the queue'}</button><button type="button" className="key" id="f-discard" onClick={discard}>Discard</button>
      <span className="soft">{f.id ? '' : f.values.after ? 'It waits for that task before it gets a place in line.' : `It would be about number ${queue.tonight.length + 1} in line.`}</span></div>
    {!f.id && canChangeMade(queue) ? <div><button type="button" className="link" style={{minHeight: 40}} id="f-keep" onClick={() => keepAsMade(slot, queue)}>Keep this as a ready-made task</button></div> : null}</form>
}

/** What is next, with the task being written in its place. */
function Lands({f}: {f: Form | null}) {
  const queue = useQueue()
  if (!queue) return null
  const {name = '', after = '', type = ''} = f?.values ?? {}, n = queue.tonight.length
  return <NextLines name="Where it lands in Next" n={n + (after ? 0 : 1)} at={n}><li><span className="line" aria-current="true"><span className="n">{after ? '–' : n + 1}</span><span className="grow">{name || 'The new task'}</span>
    <TypeMark type={type} /><span className="chip green">{after ? 'Waits' : 'New'}</span></span></li></NextLines>
}
function Edited({id}: {id: string}) {
  const queue = useQueue(), at = member(queue, id)?.t.id ?? id
  return queue && <NextLines name="Next" n={queue.tonight.length} at={queue.tonight.findIndex(t => t.id === at)} />
}

/** The form that is written here, made and kept up to date as it is shown. */
export function useForm(slot: Slot, is: (f: Form) => boolean, from: () => Form | null, renew: (f: Form) => Form) {
  const kept = forms.use(slot), mine = kept && is(kept) ? kept : from(), f = mine && renew(mine)
  useLayoutEffect(() => { if (f && f !== kept) forms.set({[slot]: f}) })
  return f
}
/** Another one is written already, and the page keeps only one. */
export function Other({slot, to, text, go: label, drop}: {slot: Slot, to: string, text: string, go: string, drop: string}) {
  function away() {
    flushSync(() => forms.set({[slot]: null}))
    $('title')?.focus()
  }
  return <Wrong more={<><To id="other" to={to} className="act">{label}</To><button className="key danger" id="drop-other" onClick={away}>{drop}</button></>}>{text}</Wrong>
}

const ADD: Crumb = ['Add a task', '/add']
/** Before there is a queue, or nothing. */
export function useNoQueue(what: string) {
  const queue = useQueue(), trouble = useTrouble()
  return queue ? null : trouble ? <Wrong>The queue can’t be read now, and a task can’t be written without it.</Wrong> : <Reading what={what}>Reading the queue…</Reading>
}

export function Add() {
  const queue = useQueue(), none = useNoQueue('Add a task'), f = useForm('adding', () => true, () => queue && make(queue), f => queue ? renewed(f, queue) : f)
  return <Screen trail={[ADD]} side={<Lands f={queue ? f : null} />}>{none ?? <><Title>Add a task</Title><Fields f={f!} slot="adding" queue={queue!} /></>}</Screen>
}

/** One that is filled in, from a finished task or a ready-made one. */
function Filled({from}: {from: From}) {
  const queue = useQueue(), none = useNoQueue('Add a task'), marks = useMarks(), checking = useChecking(), kept = forms.use('filling'), other = kept && kept.at !== from.at && touched(kept).length > 0 ? kept : null, mine = kept?.at === from.at && touched(kept).length > 0
  const shows = !!queue && !other && (!!from.given || mine)
  const f = useForm('filling', f => !shows || f.at === from.at, () => shows ? make(queue, undefined, from.at) : null, f => shows ? renewed(f, queue, from) : f)
  const main = none ?? (other ? <Other slot="filling" to={other.at!} text="You are writing another task that was filled in, which isn’t added yet. The page keeps one at a time." go="Go to that task" drop="Discard it and write this one" />
    : !shows ? !marks || checking ? <Reading what="Add a task">Reading what you want changed…</Reading> : <Wrong more={<To id="back" to={from.back[0]} className="key">{from.back[1]}</To>}>{from.none}</Wrong>
      : <><div className="stack"><Title>Add a task</Title><p className="soft">{from.says} Nothing is queued until you add it.</p></div><Fields key={f!.n} f={f!} slot="filling" queue={queue!} from={from} /></>)
  return <Screen trail={[['Add a task', from.at]]} side={<Lands f={shows ? f : null} />}>{main}</Screen>
}
export function AddChanges() {
  const {id, part} = useParams(), queue = useQueue(), nights = useNights()
  useMarks()
  return <Filled from={fromChanges(queue, nights, id!, part)} />
}
export function AddNext() {
  const {id} = useParams(), queue = useQueue()
  useMarks()
  drafts.use('off')
  drafts.use('next')
  return <Filled from={fromNext(queue, id!)} />
}

export function AddAdjusted() {
  const {id} = useParams(), queue = useQueue()
  return <Filled from={fromMade(queue, id!, useRepo(queue))} />
}

export function Edit() {
  const id = useParams().id!, queue = useQueue(), none = useNoQueue('Edit a task'), checking = useChecking(), trouble = useTrouble(), kept = forms.use('editing'), task = find(queue, id)?.t ?? member(queue, id)?.m
  const other = kept && kept.id !== id && touched(kept).length > 0 ? kept : null, mine = kept?.id === id && touched(kept).length > 0, shows = !!queue && !other && (!!queue.edit[id] || mine)
  const f = useForm('editing', f => !shows || f.id === id, () => shows ? make(queue, id) : null, f => shows ? renewed(f, queue) : f), name = task?.name || queue?.edit[id]?.name || 'A task'
  const main = none ?? (other ? <Other slot="editing" to={editAt(other.id!)} text="You have an edit of another task that isn’t saved. The page keeps one edit at a time." go="Go to that edit" drop="Discard it and edit this one" />
    : !shows ? checking ? <Reading what="Edit a task">Reading the queue…</Reading> : <Wrong more={task ? <To id="back" to={taskAt(id)} className="key">See the task</To> : null}>{trouble && !task ? 'The queue can’t be read now, so this task can’t be found.'
      : task ? 'This task can’t be edited: it runs, is paused, or is done.' : 'That task isn’t in the queue any more, so it can’t be edited.'}</Wrong>
      : <><Title>Edit “{name}”</Title><Fields key={f!.n} f={f!} slot="editing" queue={queue!} /></>)
  return <Screen trail={[['Queue', '/queue'], [name, taskAt(id)], ['Edit', editAt(id)]]} side={<Edited id={id} />}>{main}</Screen>
}
