// Which screen each address shows.
import type {ComponentType} from 'react'
import {createBrowserRouter} from 'react-router'
import {moveWith} from './lib/place'
import {Wrong} from './parts/Basics'
import {Screen} from './parts/Screen'
import {NightsList} from './parts/Side'
import {Home} from './screens/home/Home'
import {Ideas} from './screens/ideas/Ideas'
import {NightScreen, RanScreen} from './screens/nights/Nights'
import {Queue} from './screens/queue/Queue'
import {Sessions} from './screens/sessions/Sessions'
import {Settings} from './screens/settings/Settings'
import {Shell} from './shell/Shell'

const Unmoved = () => <Screen trail={[['Not moved yet', location.pathname]]}><Wrong>Not moved yet</Wrong></Screen>
const NotFound = () => <Screen trail={[['Not found', location.pathname]]} side={<NightsList />}><Wrong>There is nothing at this address.</Wrong></Screen>

const SCREENS: Record<string, ComponentType> = {
  '/': Home, queue: Queue, 'queue/:id': Unmoved, ideas: Ideas, nights: NightScreen, 'nights/:id': NightScreen, 'nights/:id/:n': RanScreen, sessions: Sessions, room: Unmoved, brake: Unmoved, stats: Unmoved, settings: Settings,
  add: Unmoved, 'add/:id': Unmoved, 'add/:id/:part': Unmoved, 'next/:id': Unmoved, 'edit/:id': Unmoved, 'decisions/:id': Unmoved, 'decisions/:id/:n': Unmoved,
  'session/:id': Unmoved, 'session/:id/:agent': Unmoved, 'mockup/:id/:pr/:n': Unmoved, '*': NotFound
}

export const router = createBrowserRouter([{element: <Shell />, children: Object.entries(SCREENS).map(([path, Component]) => ({path, element: <Component />}))}])
moveWith(address => { void router.navigate(address) })
