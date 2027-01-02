// Which screen each address shows.
import type {ComponentType} from 'react'
import {createBrowserRouter, useLocation} from 'react-router'
import {moveWith, partsOf} from './lib/place'
import {Wrong} from './parts/Basics'
import {Screen} from './parts/Screen'
import {NightsList} from './parts/Side'
import {Brake} from './screens/brake/Brake'
import {Card} from './screens/decisions/Card'
import {Changes} from './screens/decisions/Changes'
import {Add, AddAdjusted, AddChanges, AddNext, Edit} from './screens/form/Form'
import {Home} from './screens/home/Home'
import {Ideas} from './screens/ideas/Ideas'
import {Mockup} from './screens/mockups/Mockup'
import {NightScreen, RanScreen} from './screens/nights/Nights'
import {Queue} from './screens/queue/Queue'
import {Features} from './screens/features/Features'
import {EditMade, NewMade} from './screens/ready/MadeForm'
import {Ready} from './screens/ready/Ready'
import {Room} from './screens/room/Room'
import {Session} from './screens/session/Session'
import {Sessions} from './screens/sessions/Sessions'
import {Settings} from './screens/settings/Settings'
import {Stats} from './screens/stats/Stats'
import {Task} from './screens/task/Task'
import {Used} from './screens/used/Used'
import {Shell} from './shell/Shell'

const NotFound = () => <Screen trail={[['Not found', location.pathname]]} side={<NightsList />}><Wrong>There is nothing at this address.</Wrong></Screen>
const Shown = ({Is}: {Is: ComponentType}) => partsOf(useLocation().pathname) ? <Is /> : <NotFound />

const SCREENS: Record<string, ComponentType> = {
  '/': Home, queue: Queue, 'queue/:id': Task, ready: Ready, 'ready/new': NewMade, 'ready/:id': EditMade, ideas: Ideas, nights: NightScreen, 'nights/:id': NightScreen, 'nights/:id/:n': RanScreen, sessions: Sessions, room: Room, brake: Brake, stats: Stats, features: Features, settings: Settings,
  add: Add, 'add/:id': AddChanges, 'add/:id/:part': AddChanges, 'adjust/:id': AddAdjusted, 'next/:id': AddNext, 'edit/:id': Edit, 'decisions/:id': Changes, 'decisions/:id/:n': Card,
  'session/:id': Session, 'session/:id/:agent': Session, 'used/:id': Used, 'mockup/:id/:pr/:n': Mockup, '*': NotFound
}

export const router = createBrowserRouter([{element: <Shell />, children: Object.entries(SCREENS).map(([path, Is]) => ({path, element: <Shown Is={Is} />}))}])
moveWith(address => { void router.navigate(address) })
