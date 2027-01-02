// How much of your Claude plan is used, in short: beside other screens, and the pieces that the screen “Room to run” is made of too.
import type {ReactNode} from 'react'
import {useSettings, useUsage} from '../api/queries'
import type {Setting, Usage} from '../api/server'
import {Head, Panel, Small, To} from './Basics'
import {Icon} from './Icon'

export type Limit = Usage['limits'][number]
// Where tasks stop starting, and where a running one pauses, for the limits whose marks are settings. The one for Fable is not.
export const START: Record<string, string> = {five_hour: 'limits.stop_at_5_hour_percent', weekly: 'limits.stop_at_weekly_percent'}, PAUSE: Record<string, string> = {five_hour: 'limits.pause_at_5_hour_percent', weekly: 'limits.pause_at_weekly_percent'}
const saved = (settings: Setting[] | null, key: string): number | undefined => settings?.find(s => s.key === key)?.value
/** The two marks of a limit, as they are saved. */
export function useMarksOf(l: Limit) {
  const settings = useSettings()
  return {stop: saved(settings, START[l.key]) ?? l.stop, pause: saved(settings, PAUSE[l.key])}
}

export function Meter({l, className = ''}: {l: Limit, className?: string}) {
  const {stop, pause} = useMarksOf(l), at = (percent: number) => ({left: `min(${percent}%, 100% - 2px)`})
  return <div className={`meter ${className}`} aria-hidden="true"><i style={{width: `${Math.min(l.used, 100)}%`}} /><b style={at(stop)} />{pause ? <b className="pause" style={at(pause)} /> : null}</div>
}

/** Why there are no limits to show, or nothing. */
export const missing = (usage: Usage | null) => !usage ? 'Reading usage…' : usage.plan === false ? 'Plan limits are switched off in Features. The dollar limit still holds.' : usage.limits.length ? '' : 'Usage unknown'
export const isLast = (usage: Usage | null) => !!usage?.limits.length && !usage.live

const Marks = ({l}: {l: Limit}) => { const {stop, pause} = useMarksOf(l); return <>Starts below {stop}%{pause ? `, pauses at ${pause}%` : ''}</> }

function Limits({name, more, marks}: {name: string, more?: ReactNode, marks?: boolean}) {
  const usage = useUsage(), none = missing(usage)
  return <Panel><Head name={name}>{more}</Head><div className="body stack">
    {none ? <p className="soft">{none}</p> : usage!.limits.map(l => <div key={l.key}><p className="pair"><span>{l.name}</span><span className="mono">{l.used}%{marks ? ' used' : ''}</span></p><Meter l={l} />
      {marks ? <p className="small soft" style={{marginTop: 6}}><Marks l={l} /></p> : null}</div>)}
    {isLast(usage) ? <Small>From the last run.</Small> : null}</div></Panel>
}
export const RoomPanel = () => <Limits name="Room to run" more={<To id="room-open" to="/room" className="push" aria-label="Open room to run"><Icon what="go" /></To>} />
/** Beside the settings: each limit with its marks, as they are saved. */
export const MarksPanel = () => <Limits name="Where the marks are now" marks />
export const AllSettings = () => <Panel><To id="marks" to="/settings" className="line soft"><span className="grow">Limits and defaults</span><Icon what="go" /></To></Panel>
