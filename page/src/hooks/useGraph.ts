// What the two graphs share: how wide there is room for one, and the steps of their lines.
import {useLayoutEffect, useRef, useState} from 'react'

/** The box a graph is drawn in, and how wide the graph can be. That is 0 until it is known. */
export function useGraph(around = 40) {
  const box = useRef<HTMLDivElement>(null), [wide, setWide] = useState(0)
  useLayoutEffect(() => {
    const look = () => setWide(Math.max(0, box.current!.clientWidth - around)), watch = new ResizeObserver(look)
    look()
    watch.observe(box.current!)
    return () => watch.disconnect()
  }, [])
  return {box, wide}
}

/** A step between round numbers, for about `most` lines up to `top`. */
export function step(top: number, most: number) {
  const rough = top / most, ten = 10 ** Math.floor(Math.log10(rough))
  return ten * [1, 2, 5, 10].find(n => n * ten >= rough)!
}
/** The dollars of each line across, without those that the limit would cover. */
export function lines(most: number, each: number, isFree: (v: number) => boolean) {
  const all: number[] = []
  for (let i = 0; i * each <= most; i++) all.push(+(i * each).toFixed(6))
  return all.filter(isFree)
}
/** Whether a key is meant for the graph: the arrows, and Escape while something is pointed at. Gives where an arrow goes, or 0 for Escape. */
export function graphKey(e: React.KeyboardEvent, pointing: boolean) {
  const by = {ArrowLeft: -1, ArrowRight: 1}[e.key] ?? 0
  if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || !(by || e.key === 'Escape' && pointing)) return null
  e.preventDefault()
  return by
}
