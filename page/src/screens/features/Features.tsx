// What can be switched on and off. A switch saves at once, and says from when it counts.
import {useSettings, useUnread} from '../../api/queries'
import {saveSetting, useSetting} from '../../api/settings'
import type {Setting} from '../../api/server'
import {FEATURES, setFeature, useFeature, type Feature} from '../../lib/features'
import {Head, Panel, Reading, Title, To, Wrong} from '../../parts/Basics'
import {Info} from '../../parts/Info'
import {Screen} from '../../parts/Screen'
import css from './Features.module.css'

function Line({id, label, note, when, on, change}: {id: string, label: string, note: string, when?: string, on: boolean, change: (on: boolean) => void}) {
  return <li className="line"><span className={css.name}><label htmlFor={id}>{label}</label>{note ? <Info>{note}</Info> : null}</span><span className="chip">{when}</span>
    <input type="checkbox" className="tick" role="switch" id={id} checked={on} onChange={e => change(e.target.checked)} /></li>
}
/** One that is kept on the Mac. */
function Kept({s}: {s: Setting}) {
  const now = useSetting(s.key) ?? s
  return <Line id={`f-${s.key}`} label={s.label} note={s.note} when={s.when} on={!!now.value} change={on => saveSetting(s.key, on)} />
}
/** One that is kept in this browser. */
function Here({name}: {name: Feature}) {
  const {label, note} = FEATURES[name]
  return <Line id={`f-${name}`} label={label} note={note} when="this browser" on={useFeature(name)} change={on => setFeature(name, on)} />
}

export function Features() {
  const settings = useSettings(), unread = useUnread(), switches = settings?.filter(s => s.kind === 'tick') ?? []
  return <Screen trail={[['Features', '/features']]} wide>
    <div className="stack"><Title>Features</Title><p className="row soft">A switch works at once.<To id="to-limits" to="/settings" className="link push">Limits and defaults</To></p></div>
    {settings ? [...new Set(switches.map(s => s.group))].map(g => <Panel key={g}><Head name={g} />
      <ul className="lines">{switches.filter(s => s.group === g).map(s => <Kept key={s.key} s={s} />)}</ul></Panel>)
      : unread ? <Wrong>The settings can’t be read. {unread}</Wrong> : <Reading what="Features">Reading the settings…</Reading>}
    <Panel><Head name="The page" /><ul className="lines">{(Object.keys(FEATURES) as Feature[]).map(name => <Here key={name} name={name} />)}</ul></Panel></Screen>
}
