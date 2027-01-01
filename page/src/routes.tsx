// Which screen each address shows.
import type {ComponentType} from 'react'
import {createBrowserRouter} from 'react-router'
import {moveWith} from './lib/place'
import {Wrong} from './parts/Basics'
import {Screen} from './parts/Screen'
import {NightsList} from './parts/Side'
import {Card} from './screens/decisions/Card'
import {Changes} from './screens/decisions/Changes'
import {Add, AddChanges, AddNext, Edit} from './screens/form/Form'
import {Queue} from './screens/queue/Queue'
import {Task} from './screens/task/Task'
import {Shell} from './shell/Shell'

const Unmoved = () => <Screen trail={[['Not moved yet', location.pathname]]}><Wrong>Not moved yet</Wrong></Screen>
const NotFound = () => <Screen trail={[['Not found', location.pathname]]} side={<NightsList />}><Wrong>There is nothing at this address.</Wrong></Screen>

const SCREENS: Record<string, ComponentType> = {
  '/': Unmoved, queue: Queue, 'queue/:id': Task, ideas: Unmoved, nights: Unmoved, 'nights/:id': Unmoved, 'nights/:id/:n': Unmoved, sessions: Unmoved, room: Unmoved, brake: Unmoved, stats: Unmoved, settings: Unmoved,
  add: Add, 'add/:id': AddChanges, 'add/:id/:part': AddChanges, 'next/:id': AddNext, 'edit/:id': Edit, 'decisions/:id': Changes, 'decisions/:id/:n': Card,
  'session/:id': Unmoved, 'session/:id/:agent': Unmoved, 'mockup/:id/:pr/:n': Unmoved, '*': NotFound
}

export const router = createBrowserRouter([{element: <Shell />, children: Object.entries(SCREENS).map(([path, Component]) => ({path, element: <Component />}))}])
moveWith(address => { void router.navigate(address) })
