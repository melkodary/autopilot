// Dark or light: as the Mac is set, until the owner says otherwise.
import {useSyncExternalStore} from 'react'

const system = matchMedia('(prefers-color-scheme:dark)'), themes = new Set<() => void>()
const tell = () => { for (const one of themes) one() }
system.onchange = tell
addEventListener('storage', tell)  // changed in another tab

export const themeNow = (): 'dark' | 'light' => localStorage.theme || (system.matches ? 'dark' : 'light')
export const useTheme = () => useSyncExternalStore(one => { themes.add(one); return () => { themes.delete(one) } }, themeNow)
export function switchTheme() {
  const other = themeNow() === 'dark' ? 'light' : 'dark'
  if (other === (system.matches ? 'dark' : 'light')) localStorage.removeItem('theme')  // back to what the Mac is set to: follow it again
  else localStorage.theme = other
  document.documentElement.dataset.theme = localStorage.theme || ''
  tell()
}
