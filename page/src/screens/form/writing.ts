// The forms that are being written: a new task, one edit, a new task that is filled in, a new ready-made one, and one edit of those. Each keeps what is typed in it
// until that is sent or discarded, whatever screen is open.
import {post} from '../../api/client'
import {changed, load, showQueue} from '../../api/queries'
import {showMade} from '../../api/ready'
import type {Item, MadeText, Queue} from '../../api/server'
import {$, ask, go, here, readyAt, taskAt} from '../../lib/place'
import {say} from '../../lib/say'
import {Store} from '../../lib/store'
import {upper} from '../../lib/text'
import {forgetTold, mayBeUnsent} from '../../state'
import {madeOf} from '../../tasks'
import {today, type From, type Given} from './given'

export type Values = {name: string, gives: string, repo: string, type: string, task: string, sources: string, after: string, stack: boolean, model: string, effort: string}
export type Field = keyof Values
export type Form = {
  n: number, id?: string, at?: string, group: boolean, made: boolean  // which one it is: the task that is edited, or the address of what it is filled in from. `made` is a ready-made one
  values: Values, base: Partial<Values> | null, labels: Partial<Record<Field, string>>  // `base` is what it was given, for the fields it has
  named: boolean, stamp?: string, of?: string, picked?: boolean, changes?: object | null, open: boolean, sending: boolean, problem: string
}
export type Slot = 'adding' | 'editing' | 'filling' | 'making' | 'changing'
export const forms = new Store<Record<Slot, Form | null>>({adding: null, editing: null, filling: null, making: null, changing: null})

const EMPTY: Values = {name: '', gives: '', repo: '', type: '', task: '', sources: '', after: '', stack: false, model: '', effort: ''}
let made = 0
export const make = (q: Queue, id?: string, at?: string, isMade = false): Form => ({n: ++made, id, at, group: !isMade && !!(id && q.edit[id]?.group), made: isMade, values: EMPTY, base: null, labels: {}, named: false, open: false, sending: false, problem: ''})

/** The fields that hold something typed or chosen here. A name counts once it isn't the suggested one, which a ready-made one doesn't get. */
export const touched = (f: Form | null) => f?.base ? (Object.keys(f.base) as Field[]).filter(k => f.values[k] !== f.base![k] && (k !== 'name' || f.named || f.made)) : []
mayBeUnsent(() => (['adding', 'editing', 'filling', 'making', 'changing'] as const).some(slot => touched(forms.get(slot)).length))

/** Gives every field that wasn't touched here its value, and leaves the others. */
function fill(f: Form, given: Partial<Values>): Form {
  const mine = touched(f)
  return {...f, base: given, values: {...EMPTY, ...given, ...Object.fromEntries(mine.map(k => [k, f.values[k]]))}, labels: Object.fromEntries(mine.map(k => [k, f.labels[k]]))}
}

function suggestedName(f: Form) {
  if (f.at) return f.base?.name ?? ''
  const said = f.values.task.trim(), source = f.values.sources.trim().split('\n')[0], pr = source.match(/\/pull\/(\d+)/)
  const from = pr ? `review pr ${pr[1]}` : source.replace(/[?#].*$/, '').replace(/\/+$/, '').split('/').pop()!.replace(/\.\w+$/, '').replace(/^\d{4}-\d\d-\d\d-|-design$/g, '')
  const words = (said || from).normalize('NFKD').replace(/[\u0300-\u036f\u2019']/g, '').match(/[a-z0-9]+/gi) ?? []  // what a name can hold
  return words.slice(0, 5).join(' ').slice(0, 50)
}
const withName = (f: Form): Form => f.id || f.named || f.made ? f : {...f, values: {...f.values, name: suggestedName(f)}}

/** What the queue says of the task that is edited. */
function asked(q: Queue, id: string) {
  const edit = q.edit[id]
  if (!edit) return null
  const {task, model, effort, stamp} = edit
  return {stamp, given: edit.group ? {task, model, effort} : {task, model, effort, type: edit.type, sources: edit.sources, after: edit.after, stack: !!edit.stack}}
}
/** The same of a ready-made one, or nothing if that is gone. Without an `id` it is a new one. */
function ofMade(q: Queue, id?: string) {
  if (!id) return {stamp: 'new', given: {...EMPTY, type: 'custom'}}
  const m = madeOf(q, id)
  return m ? {stamp: m.stamp, given: textOf(m)} : null
}
const textOf = ({name, gives, type, task, sources, model, effort}: MadeText) => ({name, gives, type, task, sources, model, effort})
function blank(q: Queue, given: Given | null, filling: boolean) {
  const {changes: _, of: __, ...rest} = given ?? {changes: null}, {repos, chosen, stack} = q.form
  return {stamp: JSON.stringify(filling ? given : [repos[0], chosen, stack]), given: {...EMPTY, repo: repos[0], stack, model: chosen.model, effort: chosen.effort, ...rest}}
}
/** What is known now that the form could be given. */
export const nowFor = (f: Form, q: Queue, from?: From) => f.made ? ofMade(q, f.id) : f.id ? asked(q, f.id) : from && !from.given ? null : blank(q, from?.given ?? null, !!from)

/** The form with what is known now, without touching what was typed in it. The same one if nothing is new. */
export function renewed(f: Form, q: Queue, from?: From): Form {
  // What a ready-made one is filled in for, such as the repo, can change while its text is the same. Then that follows.
  const now = nowFor(f, q, from), anew = f.id || from ? now && (!f.base || !touched(f).length || !!f.of && from?.given?.of === f.of) : true
  if (!now || !anew || now.stamp === f.stamp) return f
  const next = withName({...fill(f, now.given), stamp: now.stamp, of: from?.given?.of, changes: from?.given?.changes})
  return f.of && f.picked ? {...next, values: {...next.values, repo: f.values.repo}} : next  // also if it was the given one for a while
}
/** Keeps what was typed here, and takes the rest from the task as it is now. */
export function rebase(slot: Slot, f: Form, q: Queue) {
  const now = nowFor(f, q)
  if (now) forms.set({[slot]: {...fill(f, now.given), stamp: now.stamp, problem: ''}})
}

/** Something was typed or chosen. `label` is what the list calls it. */
export function write<K extends Field>(slot: Slot, k: K, value: Values[K], label?: string) {
  const f = forms.get(slot)
  if (!f) return
  const next: Form = {...f, values: {...f.values, [k]: value}, labels: {...f.labels, [k]: label}}
  if (k === 'name') next.named = value !== ''
  if (k === 'repo') next.picked = true
  forms.set({[slot]: k === 'name' || f.group ? next : withName(next)})
}
export const change = (slot: Slot, now: Partial<Form>) => { const f = forms.get(slot); if (f) forms.set({[slot]: {...f, ...now}}) }

/** Opens the form of a new ready-made task with what is typed in this one, which stays as it is. */
export function keepAsMade(slot: Slot, q: Queue) {
  const f = forms.get(slot), blank = renewed(make(q, undefined, undefined, true), q)
  if (!f || touched(forms.get('making')).length && !ask('You are writing another new ready-made task, which isn’t saved yet. The page keeps one at a time.\n\nDrop that one and go on with this?')) return
  const {name, type, task, sources} = f.values, chosen = touched(f).filter(k => k === 'model' || k === 'effort')
  forms.set({making: {...blank, labels: Object.fromEntries(chosen.map(k => [k, f.labels[k]])), values: {...blank.values, task, sources, ...Object.fromEntries(chosen.map(k => [k, f.values[k]])),
    type: type === 'research' || type === 'spec' ? type : 'custom', name: (name.endsWith(` ${today()}`) ? name.slice(0, -today().length) : name).slice(0, 40).trim()}}})  // its tasks get their own day
  go('/ready/new')
}

/** What can be chosen, with what is chosen now even if it isn't there any more. */
export const choices = (f: Form, k: Field, all: [value: string, name: string][]): [value: string, name: string][] => {
  const value = String(f.values[k])
  return all.some(o => o[0] === value) ? all : [...all, [value, f.labels[k] ?? value.split('\n').join(' and ')]]
}
export const titled = (list: string[]) => list.map((x): [string, string] => [x, upper(x)])

/** Whether it can start from the PR of the task before it: only one in the same repo leaves a branch for that. */
export function canStack(f: Form, q: Queue) {
  const repo = f.id ? q.edit[f.id]?.repo : f.values.repo, before = f.values.after.split('\n')
  return q.form.earlier.some(t => before.includes(t.id) && t.repo === repo)
}
/** Shows the task as it was just saved. */
function edited(id: string, said: string) {
  let now: {edit?: Queue['edit'][string], about?: object}
  try { now = JSON.parse(said) } catch { return }  // the server from before an update says only that it is done
  const {edit, about} = now, of = <T extends {id: string}>(t: T): T => t.id === id ? {...t, ...about} : t, all = (list: Item[]) => list.map(t => of(t.group ? {...t, group: t.group.map(of)} : t))
  if (edit) showQueue(q => ({...q, edit: {...q.edit, [id]: edit}, tonight: all(q.tonight), waiting: all(q.waiting)}))
}

export async function submit(slot: Slot, q: Queue, from?: From) {
  const f = forms.get(slot)
  if (!f || f.sending) return
  const at = here(), {name, repo, type, task, sources, after, stack, model, effort} = f.values, sent = JSON.stringify(f.values)
  change(slot, {problem: '', sending: true})
  const own = f.id ? {} : {name, repo}, rest = f.group ? {} : {...type ? {type} : {}, sources, after, ...canStack(f, q) && stack ? {stack: 'on'} : {}}
  const {problem, said} = await post(f.id ? '/edit' : '/add', {...own, task, model, effort, ...rest, ...f.id ? {id: f.id, stamp: f.stamp} : {}, ...from ? {changes: f.changes} : {}})
  const now = forms.get(slot), mine = now?.n === f.n
  if (problem) {
    if (mine) change(slot, {problem, sending: false})
    if (f.id) void load()  // the file may have changed
    if (here() !== at) return say(`Not ${f.id ? 'saved' : 'added'}. ${problem}`)
    return void setTimeout(() => $('f-problem')?.scrollIntoView({block: 'center'}))
  }
  if (f.id) {
    forgetTold(f.id)
    edited(f.id, said)
  }
  say(f.id ? 'Saved.' : 'Added to the queue.')
  void changed()
  if (here() === at) go(taskAt(f.id ?? said))
  if (!mine) return from?.added?.()  // it was discarded meanwhile, and is in the queue all the same
  if (JSON.stringify(now.values) !== sent) return change(slot, {sending: false})  // more was typed since, which isn't sent
  forms.set({[slot]: null})
  from?.added?.()
}

/** Writes the file of a ready-made task. */
export async function submitMade(slot: Slot) {
  const f = forms.get(slot)
  if (!f || f.sending) return
  const at = here(), {name, gives, type, task, sources, model, effort} = f.values, sent = JSON.stringify(f.values)
  change(slot, {problem: '', sending: true})
  const {problem, said} = await post('/ready-made', {do: 'save', name, gives, type, task, sources, model, effort, ...f.id ? {id: f.id, stamp: f.stamp} : {}})
  const now = forms.get(slot), mine = now?.n === f.n
  if (problem) {
    if (mine) change(slot, {problem, sending: false})
    void load()  // the file may have changed
    if (here() !== at) return say(`Not saved. ${problem}`)
    return void setTimeout(() => $('f-problem')?.scrollIntoView({block: 'center'}))
  }
  const saved: MadeText = JSON.parse(said), more = mine && JSON.stringify(now.values) !== sent  // more was typed since, which isn't sent
  showMade(saved)
  say(more ? 'Saved, without what you typed since.' : 'Saved.')
  void changed()
  if (more) {  // it goes on as an edit of what was saved. Every field stays as it is now, also one that was put back
    const goesOn: Form = {...now, id: saved.id, base: textOf(saved), stamp: saved.stamp, sending: false}
    if (f.id) return forms.set({[slot]: goesOn})
    if (touched(forms.get('changing')).length) return change(slot, {sending: false})  // another edit is there, so this stays a new one
    forms.set({changing: goesOn})
    if (here() === at) go(readyAt(saved.id))
    return forms.set({making: null})
  }
  if (here() === at) go('/ready')
  if (mine) forms.set({[slot]: null})
}
