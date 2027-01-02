// What the server says: a hook for each answer, and how often each is read. Nothing is read while the tab is hidden, and all of it is once it is looked at again.
import {QueryCache, QueryClient, useQuery} from '@tanstack/react-query'
import {useSyncExternalStore} from 'react'
import {useLocation} from 'react-router'
import {dropped} from '../lib/dragging'
import {say} from '../lib/say'
import {Store} from '../lib/store'
import {STOPPED, length} from '../lib/text'
import {Refused, post, query, read} from './client'
import type {Bell, Brake, Ideas, Live, Marks, Night, Pr, Program, Queue, Run, Sessions, Setting, Stats, Usage, Used, UsedBrief, WouldBe} from './server'

const SECOND = 1000, MINUTE = 60 * SECOND

// A lost connection is tried again for some seconds: the page may just be starting again after an update.
const lostFor = (seconds: number) => (count: number, err: Error) => err instanceof TypeError && count < seconds

// Why the queue or the nights can't be read, until they can. And the task that GitHub is asked about, and the one it could not be asked about.
export const known = new Store({trouble: {} as Record<string, string>, asking: '', unasked: ''})

export const client = new QueryClient({
  queryCache: new QueryCache({
    onError: (err, {queryKey: [name]}) => { if (name === 'queue' || name === 'nights') known.put('trouble', name, err.message) },
    onSuccess: (_, {queryKey: [name]}) => { if (known.get('trouble')[String(name)]) known.put('trouble', String(name)) }
  }),
  defaultOptions: {queries: {
    networkMode: 'always',  // the server is on this Mac, so it is there also when the Mac is offline
    refetchInterval: MINUTE, refetchOnWindowFocus: 'always', refetchOnReconnect: false, staleTime: Infinity, retry: lostFor(15), retryDelay: SECOND
  }}
})

// The clock that goes on while nothing else changes, for what is said of times.
const beats = new Set<() => void>()
const beat = () => { if (!document.hidden) for (const tell of [...beats]) tell() }
setInterval(beat, 10 * SECOND)
document.addEventListener('visibilitychange', beat)
/** Draws what uses it again every 10 seconds. */
export const useClock = () => useSyncExternalStore(tell => { beats.add(tell); return () => { beats.delete(tell) } }, () => Math.floor(Date.now() / (10 * SECOND)))

// The queue

/** `fresh` is whether nothing was changed since it was read. */
type Shown = {queue: Queue, fresh: boolean}
export const QUEUE = ['queue']
const shown = () => client.getQueryData<Shown>(QUEUE)
/** The queue as it is shown now, for what happens after a press. */
export const queueNow = () => shown()?.queue ?? null

/** Shows the queue differently at once, before the server is asked. `fresh` is whether nothing has to be worked out anew. */
export const showQueue = (change: (q: Queue) => Queue, fresh = shown()?.fresh ?? false) => client.setQueryData<Shown>(QUEUE, now => now && {queue: change(now.queue), fresh})

let sending: Promise<unknown> = Promise.resolve()
/** Changes to the order go one after the other, and no reading begins before they are done: it would still have the old one. */
export const inTurn = <T>(send: () => Promise<T>) => {
  const done = sending.then(send)
  sending = done.catch(() => {})
  return done
}

// What git says takes a moment, and seconds on a busy Mac. Until then the page shows the queue as it was last worked out.
async function readSaved(signal: AbortSignal, late: () => boolean) {
  const saved = await read<Queue | null>('/queue-saved', signal).catch(() => null)
  if (saved && !signal.aborted && !late()) client.setQueryData<Shown>(QUEUE, {queue: saved, fresh: false})
}
async function readQueue(signal: AbortSignal): Promise<Shown> {
  await sending
  signal.throwIfAborted()
  let late = false
  if (!shown()?.fresh) void readSaved(signal, () => late || dropped() !== null)
  try {
    const queue = await read<Queue>('/queue', signal)
    await dropped()  // the drop needs the queue it began with
    signal.throwIfAborted()
    return {queue, fresh: true}
  } finally { late = true }
}
const useShown = () => { useClock(); return useQuery({queryKey: QUEUE, queryFn: ({signal}) => readQueue(signal)}).data }
export const useQueue = () => useShown()?.queue ?? null

/** Every task that runs, the longest-running first. */
export const running = (q: Queue | null): Run[] => q?.runs ?? []
export const useRunning = () => running(useQueue())

/** Why the queue can't be read, or nothing. */
export function useTrouble() {
  const {queue, nights} = known.use('trouble')
  return queue ?? nights ?? ''
}
/** Whether the queue that is being read may hold what the one shown here doesn't. */
export function useChecking() {
  const now = useShown(), trouble = useTrouble()
  return !now?.fresh && !trouble
}

// The program

const programQuery = {queryKey: ['program'], queryFn: ({signal}: {signal: AbortSignal}) => read<Program>('/program', signal), refetchInterval: 10 * SECOND, retry: false}
export const useProgram = () => { useClock(); return useQuery(programQuery).data ?? null }
/** When it was last read, also if it said the same as before. */
export const useProgramRead = () => useQuery(programQuery).dataUpdatedAt
export const programNow = () => client.getQueryData<Program>(['program']) ?? null
export const look = () => client.refetchQueries({queryKey: ['program']})

/** What starts next by itself: paused tasks go on first. */
export const upNext = (q: Queue | null) => q && (q.paused.find(t => !t.by_owner && !t.waits) || q.tonight[0]) || null
/** While the next task waits only for you to be away: how long that still takes, in whole minutes. Else nothing. */
export const countdown = (program: Program | null) => program?.starts ? `in ${length(Math.max(1, Math.ceil((program.starts - Date.now()) / 6e4)) * 6e4)}` : ''

// The bell

const BELL = ['bell']
/** `failed` is whether it can't be read now. What was read before stays. */
export function useBell() {
  const {data, isError} = useQuery({queryKey: BELL, queryFn: ({signal}) => read<Bell>('/bell', signal), refetchInterval: 10 * SECOND, retry: false})
  return {bell: data ?? null, failed: isError}
}
/** The owner sees all of this list now. */
export async function looked(bell: Bell) {
  void client.cancelQueries({queryKey: BELL})  // it may be from before this
  client.setQueryData<Bell>(BELL, {...bell, rows: bell.rows.map(r => ({...r, new: false}))})
  if ((await post('/looked', {upto: bell.upto})).problem) client.setQueryData<Bell>(BELL, bell)
  void client.refetchQueries({queryKey: BELL})
}

// The others

export function useUsage() {
  const {data, isError} = useQuery({queryKey: ['usage'], queryFn: async ({signal}) => {
    try { return await read<Usage>('/usage', signal) } catch (err) { if (err instanceof Refused) return {limits: []}; throw err }
  }})
  return data ?? (isError ? {limits: []} as Usage : null)
}
export const usageNow = () => client.getQueryData<Usage>(['usage']) ?? null

const SETTINGS = ['settings']
const settingsQuery = {queryKey: SETTINGS, queryFn: ({signal}: {signal: AbortSignal}) => read<Setting[]>('/settings', signal)}
export const useSettings = () => { const {data, isError} = useQuery(settingsQuery); return isError ? null : data ?? null }
export const settingsNow = () => client.getQueryData<Setting[]>(SETTINGS) ?? null
/** Why the settings can't be read, or nothing. */
export const useUnread = () => { const {error} = useQuery(settingsQuery); return error ? error instanceof Refused ? error.message : STOPPED : '' }
/** Shows what was just saved at once. */
export function settled(saved: Record<string, unknown>) {
  void client.cancelQueries({queryKey: SETTINGS})  // it may be from before this change, which is followed by a reading of its own
  client.setQueryData<Setting[]>(SETTINGS, now => now?.map(s => s.key in saved ? {...s, value: saved[s.key]} : s))
}

export const useNights = () => { useClock(); return useQuery({queryKey: ['nights'], queryFn: ({signal}) => read<Night[]>('/nights', signal)}).data ?? null }

// The server answers with its last reading of the repos. While it makes a new one, it is asked again.
const ideasQuery = {queryKey: ['ideas'], queryFn: ({signal}: {signal: AbortSignal}) => read<Ideas>('/ideas', signal),
  refetchInterval: ({state}: {state: {data?: Ideas, error: unknown}}) => state.data?.reading && !state.error ? 2 * SECOND : MINUTE}
/** The specs and research on main. */
export const useIdeas = () => { useClock(); return useQuery(ideasQuery).data ?? null }
export const readIdeas = () => client.refetchQueries({queryKey: ['ideas']})
/** Why they can't be read, or nothing. */
export const useNoIdeas = () => { const {error} = useQuery(ideasQuery); return error ? error instanceof Refused ? error.message : STOPPED : '' }

/** The sessions that are open in the repos, as autopilot last saw them. */
export const useSessions = () => { useClock(); return useQuery({queryKey: ['sessions'], queryFn: ({signal}) => read<Sessions>('/sessions', signal), refetchInterval: 10 * SECOND, retry: false}).data ?? null }
/** After 2 minutes nobody knows what the sessions do. One look that failed doesn't count yet. */
export const sessionsOld = (sessions: Sessions | null) => !sessions?.at || Date.now() - sessions.at > 12e4

/** What this adopted session does now, or that it is closed. Nothing if that isn't known. */
export function useStateOf(session: string) {
  const all = useSessions()
  return !all || sessionsOld(all) ? '' : all.sessions.find(s => s.id === session)?.state ?? (all.closed?.includes(session) ? 'Closed' : '')
}

/** How close each session is to the brake, or nothing while that can't be read. `lines` asks for the points of the graph too. */
export function useBrakeReading(lines = false) {
  const plain = useQuery({queryKey: ['brake', 'now'], queryFn: ({signal}) => read<Brake>('/brake', signal), refetchInterval: 15 * SECOND, staleTime: 15 * SECOND, retry: lostFor(5), enabled: !lines})
  const drawn = useQuery({queryKey: ['brake', 'lines'], queryFn: ({signal}) => read<Brake>('/brake?lines=1', signal), refetchInterval: 15 * SECOND, retry: lostFor(5), enabled: lines, gcTime: 0})
  const it = lines ? drawn : plain
  return {brake: it.isError ? null : it.data ?? (lines ? plain.data : null) ?? null, failed: it.isError, lines: lines && !drawn.isError && !!drawn.data}
}
export const useBrake = (lines = false) => useBrakeReading(lines).brake
export const readBrake = () => client.refetchQueries({queryKey: ['brake'], type: 'active'})

/** The brake in the last 30 days. The server answers with what it has: while it reads for the first time, it is asked again soon. */
export function useStats() {
  const {data, isError} = useQuery({queryKey: ['stats'], queryFn: ({signal}) => read<Stats>('/stats', signal), retry: lostFor(5), refetchOnMount: 'always',
    refetchInterval: ({state}) => state.data?.reading && !state.error ? 300 : MINUTE})
  return {stats: data ?? null, failed: isError}
}

// What the owner thinks of each decision

const MARKS = ['marks']
export const useMarks = () => useQuery({queryKey: MARKS, queryFn: ({signal}) => read<Marks>('/decisions', signal)}).data ?? null
export const marksNow = () => client.getQueryData<Marks>(MARKS) ?? null
/** Those of one session, while a question waits there. Nothing comes of a reading from before the last press. */
export async function readMarksOf(session: string) {
  const before = pressed, found = await read<Marks>(query('/decisions', {session})).catch(() => null)
  if (found && before === pressed) client.setQueryData<Marks>(MARKS, now => ({...now, ...found}))
}
let pressed = 0
export function marked(session: string, now: Marks[string]) {
  pressed++
  void client.cancelQueries({queryKey: MARKS})
  client.setQueryData<Marks>(MARKS, all => ({...all, [session]: now}))
}

// What one screen asks for

/** What GitHub said of a PR. `seen` is the commit it was at when the screen opened, also for those in its stack: a later one is not what the owner looked at. */
export type Looked = Pr & {seen?: string, seenIn: Record<string, string>}
const CANT: Pr = {can: false, again: true, tone: 'amber', text: 'The PR can’t be read now.'}

async function readPr(asked: Record<string, string>, before: Looked | undefined, signal: AbortSignal): Promise<Looked> {
  const said = await read<Pr | null>(query('/pr', asked), signal).catch(() => null)
  signal.throwIfAborted()
  if (said?.stack?.finished) {  // a merge that went on without this page
    say(said.stack.finished)
    void load()
  }
  const seenIn = {...before?.seenIn}, seen = before?.seen ?? (said?.can ? said.head : undefined)
  let pr = said ?? CANT
  if (said?.can && seen !== said.head) pr = {can: false, again: true, tone: 'amber', text: 'Something was pushed to it since you opened this. Look at it again first.'}
  const pushed = said?.stack?.prs.filter(p => p.head && p.state !== 'merged').find(p => (seenIn[p.task] ??= p.head!) !== p.head)
  if (pushed) pr = {...pr, stack: {...said!.stack!, can: [], again: true, says: {tone: 'amber', text: `Something was pushed to ${pushed.name} since you opened this. Look at it again first.`}}}
  return {...pr, seen, seenIn}
}
const prKey = (id: string) => ['pr', id]
const usePrOf = (id: string, asked: Record<string, string>, merging: boolean) => useQuery({
  queryKey: [...prKey(id), useLocation().pathname], enabled: !merging, retry: false, gcTime: 0,
  queryFn: ({signal, queryKey}) => readPr(asked, client.getQueryData<Looked>(queryKey), signal)
}).data ?? null
/** Nothing while it is read for the first time. It is read for as long as it is on the screen, and not while `merging`. */
export const usePr = (id: string, merging = false) => usePrOf(id, {task: id}, merging)
/** An adopted session can have several PRs, also in two repos with the same number, so what is known of each goes by its link. */
export const ownPrId = (task: string, link: string) => `${task}/${link.replace('https://github.com/', '')}`
export const useOwnPr = (task: string, link: string, merging: boolean) => usePrOf(ownPrId(task, link), {task, pr: link}, merging)
export const prNow = (id: string) => client.getQueryData<Looked>([...prKey(id), location.pathname]) ?? null
export const showPr = (id: string, change: (pr: Looked) => Looked) => client.setQueriesData<Looked>({queryKey: prKey(id)}, pr => pr && change(pr))
/** It is looked at anew. */
export const forgetPr = (id: string) => { void client.resetQueries({queryKey: prKey(id)}) }

/** The mockups in this PR, or nothing while nobody knows. Once there, they are read again only with `follow`: one that is looked at must not change under the owner's eyes. */
export function useMockups(task: string, pr: string | undefined, follow: boolean) {
  const {data, isFetched, isFetching} = useQuery<{path: string, blob: string}[] | null>({queryKey: ['mockups', task, pr], enabled: !!pr, retry: false, refetchOnMount: 'always', staleTime: 50 * SECOND, refetchOnWindowFocus: ({state}) => follow || !state.data,
    queryFn: ({signal, queryKey}) => read<{path: string, blob: string}[]>(query('/mockups', {task, pr: pr!}), signal).catch(() => client.getQueryData<{path: string, blob: string}[] | null>(queryKey) ?? null),
    refetchInterval: ({state}) => follow || !state.data ? MINUTE : false})
  return {list: data ?? null, asked: isFetched && !isFetching}
}

/** What a group of these would be. Nothing while that isn't known: pressing “Group” says what is wrong. */
export const useWouldBe = (ids: string[], on: boolean) => useQuery({queryKey: ['would-be', ...ids], enabled: on, retry: false, gcTime: 0,
  queryFn: ({signal}) => read<WouldBe>(query('/would-be', {task: ids}), signal).catch((): WouldBe => ({}))}).data ?? {}

/** What the worker does now, asked for while that is on the screen (`on`). None of it is kept in the browser. */
export const useLive = (session: string, on: boolean) => useQuery({queryKey: ['live', session], enabled: on && !!session, retry: false, staleTime: 0, gcTime: 0, refetchInterval: 5 * SECOND,
  // After an update the old server says 404 for some seconds, and then nothing changes.
  queryFn: ({signal}) => read<Live>(query('/live', {session}), signal).catch((err): Live => { if (err instanceof Refused && err.status === 500) return {state: 'unread'}; throw err })}).data ?? null

/** Done once what was just changed for it shows. */
export const readLive = (session: string) => client.refetchQueries({queryKey: ['live', session]})

type Unread = {state: 'unread', live?: undefined, worked?: undefined}  // the server couldn't read it at all
/** What a session used, every 15 seconds while it runs. `runs` is whether the queue says so. `unknown` is a session that no worker had, which an old server says of all for some seconds after an update. */
export function useUsed(session: string, runs: boolean) {
  const {data, error} = useQuery<Used | Unread>({queryKey: ['used', session], retry: false, staleTime: 0,
    refetchInterval: ({state}) => runs || !state.data || state.data.live || state.data.state === 'unread' ? 15 * SECOND : false,
    queryFn: ({signal}) => read<Used>(query('/used', {session}), signal).catch((err): Used | Unread => { if (err instanceof Refused && err.status === 500) return {state: 'unread'}; throw err })})
  return {used: data ?? null, unknown: !data && error instanceof Refused && error.status === 404}
}
/** The same, as little as the live panel shows. */
export const useUsedLately = (session: string) => useQuery({queryKey: ['used', session, 'brief'], enabled: !!session, retry: false, staleTime: 0, gcTime: 0, refetchInterval: 30 * SECOND,
  queryFn: ({signal}) => read<UsedBrief>(query('/used', {session, brief: '1'}), signal).catch((err): UsedBrief => { if (err instanceof Refused && err.status === 500) return {state: 'unread', time: [], now: null, samples: []}; throw err })}).data ?? null

// Reading all of it again

const ALL = ['queue', 'usage', 'settings', 'marks', 'program', 'sessions', 'nights', 'ideas', 'bell']
const ofAll = {predicate: ({queryKey: [name]}: {queryKey: readonly unknown[]}) => ALL.includes(String(name))}
let latest: Promise<void> | null = null

/** Done once the newest reading is, also if that began after this one. What was asked for before never shows. */
export async function load(): Promise<void> {
  void client.cancelQueries(ofAll)
  const mine: Promise<void> = latest = client.refetchQueries(ofAll)
  await mine
  if (latest !== mine) await latest
}
export const isLoading = () => client.isFetching({queryKey: QUEUE}) > 0

/** Something was just changed, so what is shown is out of date until it is read again. `removed` is a task that is gone. */
export function changed(removed?: string) {
  showQueue(q => removed ? {...q, ...Object.fromEntries(Object.entries(q).filter(([, list]) => Array.isArray(list)).map(([name, list]) =>
    [name, (list as {id?: string, task?: string}[]).filter(t => (t.id ?? t.task) !== removed)]))} : q, false)
  return load()
}

// The list never asks GitHub. Opening a task does, for that one, and then the queue goes by what it said.
let asks = 0
export async function check(id: string) {
  const mine = ++asks
  known.set({asking: id, unasked: ''})
  const said = await client.fetchQuery({queryKey: ['check', mine], queryFn: () => read<{read: boolean}>(query('/check', {task: id})), gcTime: 0}).catch(() => null)
  if (mine === asks) known.set({asking: '', unasked: said?.read ? '' : id})  // else another one was opened since
  void changed()  // so that what it said shows at once
}
