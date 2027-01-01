// A night, and a task that ran in it.
import {useParams} from 'react-router'
import {useMarks, useNights, useTrouble} from '../../api/queries'
import type {Night, Ran} from '../../api/server'
import {nightAt} from '../../lib/place'
import {HOW_TO_ADD, clock, length, several} from '../../lib/text'
import {Count, Facts, Head, Panel, Reading, Title, To, Wrong} from '../../parts/Basics'
import {BrakePanel} from '../../parts/Brake'
import {AutoTag, Chip, Label, TypeTag} from '../../parts/Chip'
import {Icon} from '../../parts/Icon'
import {MockupButton, Point, PrLink, Report, RunPanels, SessionPanel, details, ends, reported, runList, type Part} from '../../parts/Report'
import {RoomPanel} from '../../parts/Room'
import {Screen} from '../../parts/Screen'
import {NightsList, RanList} from '../../parts/Side'
import {Shape, Summary, useLit} from './Shape'

const span = (night: Night) => `${clock(Math.min(...night.tasks.map(t => t.from)))} to ${ends(night.tasks.reduce((last, t) => t.to > last.to ? t : last))}`
const sums = (night: Night) => {
  const prs = new Set(night.tasks.map(t => t.pr).filter(Boolean)).size
  return `${prs ? `${several(prs, 'PR')} · w` : 'W'}orked ${length(night.tasks.reduce((sum, t) => sum + t.to - t.from, 0))}`
}

/** The night at this address, or the screen that says why there is none. */
function useChosen(id: string | undefined) {
  const nights = useNights(), trouble = useTrouble()
  const at = id ? nights?.findIndex(n => n.id === id) ?? -1 : 0, night = nights?.[at], side = <><NightsList at={at} /><RoomPanel /><BrakePanel /></>
  if (night) return {nights: nights!, night, at, side}
  const other = !nights ? <Screen trail={[['Nights', '/nights']]} side={side}>{trouble ? <Wrong>The nights can’t be read now.</Wrong> : <Reading what="Reading the nights…" />}</Screen>
    : id ? <Screen trail={[['Not found', '/nights']]} side={side}><Wrong>That night isn’t here. Only the latest ones are kept on this page.</Wrong></Screen>
      : <Screen trail={[['Nights', '/nights']]} side={side}><Reading what="No nights yet">{HOW_TO_ADD} What it does shows up here.</Reading></Screen>
  return {other}
}

function WhatRan({night}: {night: Night}) {
  const on = useLit(night)
  return <Panel><Head name="What ran"><Count>{night.tasks.length}</Count></Head><ol className="lines">{night.tasks.map((t, i) =>
    <li key={i}><To id={`ran-${i + 1}`} to={nightAt(night, i + 1)} className={`line ran${i === on ? ' on' : ''}`} data-ran={nightAt(night, i + 1)}>
      <span className="n">{i + 1}</span><span className="grow"><span className="name"><b>{t.name}</b><TypeTag type={t.type} /><AutoTag on={t.auto_merge} /></span><span className="one-line small soft">{t.question.ask || t.built}</span></span>
      <span className="mono soft when">{clock(t.from)} · {length(t.to - t.from)}</span><Label>{t.status}</Label><Icon what="go" /></To></li>)}</ol></Panel>
}

export function NightScreen() {
  const chosen = useChosen(useParams().id)
  if (chosen.other !== undefined) return chosen.other
  const {nights, night, at, side} = chosen
  return <Screen trail={[[night.label, nightAt(night)]]} side={side} lines={{all: nights.map(n => nightAt(n)), at}}>
    <div className="stack"><p className="mono small soft">{night.label}{night.tasks.length ? ` · ${span(night)}` : ''}</p><Title>{night.headline}</Title>
      <Summary night={night} text={night.tasks.length ? `${night.summary} ${sums(night)}.` : night.summary} /></div>
    <Shape night={night} />
    {night.tasks.length ? <WhatRan night={night} /> : null}</Screen>
}

const question = ({question: q}: Ran): Part | null => q.ask ? {what: 'question', name: 'It needs your answer', count: '', inside: <ul><Point what="question" tone="amber" text={q.ask} more={q.why} />
  {q.recommend ? <Point what="dot" tone="soft" text={`It recommends: ${q.recommend}`} /> : null}</ul>} : null

/** The parts of the report. The decisions lead to the task, and a folded task of a group is told apart by the run. */
function parts(t: Ran) {
  const all = reported({...t, id: t.task})
  all[2] = reported({...t, id: String(t.from)})[2]
  return all
}

export function RanScreen() {
  const {id, n = ''} = useParams(), chosen = useChosen(id)
  useMarks()
  if (chosen.other !== undefined) return chosen.other
  const {night} = chosen, at = /^[1-9]\d*$/.test(n) ? +n - 1 : -1, t: Ran | undefined = night.tasks[at], up: [string, string] = [night.label, nightAt(night)]
  const side = <><RunPanels t={t} /><SessionPanel runs={t ? [t] : []} />{night.tasks.length ? <RanList night={night} at={at} /> : null}</>
  if (!t) return <Screen trail={[up, ['Not found']]} side={side}><Wrong>That night has no task {n}.</Wrong></Screen>
  return <Screen trail={[up, [`Task ${at + 1} of ${night.tasks.length}`]]} side={side} lines={{all: night.tasks.map((_, i) => nightAt(night, i + 1)), at}}>
    <Panel className="lead stack"><div className="row"><Chip>{t.status}</Chip><TypeTag type={t.type} /><AutoTag on={t.auto_merge} /><span className="mono soft">{`${t.repo} · ${clock(t.from)} to ${ends(t)} · ${length(t.to - t.from)}${t.by_hand ? ' · started by hand' : ''}`}</span></div>
      <Title>{t.name}</Title><p>{t.built}</p>{t.pr ? <div className="row"><PrLink t={{pr: t.pr}} /><MockupButton t={{id: t.task, pr: t.pr}} /></div> : null}</Panel>
    <Report of={t.from} parts={[question(t), ...parts(t), details(<Facts of={[['Changes', t.changed], ...runList(t)]} />)]} /></Screen>
}
