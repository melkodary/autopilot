// The quick controls: the settings that are changed most, beside the overview and the queue.
import {saveSetting, useSetting} from '../api/settings'
import {useSettings} from '../api/queries'
import {upper} from '../lib/text'
import {Head, Panel, To} from './Basics'

export const UNSAVED = 'Changed in the settings, not saved yet'
const QUICK = [['features.wait_until_away', 'Wait until I’m away'], ['features.pause_when_back', 'Pause when I’m back'], ['features.stack_by_default', 'Start before the earlier task is merged'],
  ['orchestrator.model', 'Model'], ['orchestrator.effort', 'Effort']]

function Control({of, name}: {of: string, name: string}) {
  const s = useSetting(of), id = `quick-${of}`
  return s ? <li><label className="line"><span className="grow">{name}{s.unsaved ? <span className="under small amber">{UNSAVED}</span> : null}</span>
    {s.kind === 'tick' ? <input type="checkbox" className="tick" role="switch" id={id} disabled={s.unsaved} checked={!!s.value} onChange={e => saveSetting(of, e.target.checked)} />
      : <select id={id} disabled={s.unsaved} value={String(s.value)} onChange={e => saveSetting(of, e.target.value)}>{s.options?.map(o => <option key={o} value={o}>{upper(o)}</option>)}</select>}</label></li> : null
}
export const QuickPanel = () => useSettings() ? <Panel className="quick"><Head name="Quick controls"><To id="all-settings" to="/settings" className="push">Limits and defaults</To></Head>
  <ul className="lines">{QUICK.map(([key, name]) => <Control key={key} of={key} name={name} />)}</ul></Panel> : null
