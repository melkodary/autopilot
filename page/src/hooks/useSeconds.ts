// Draws again every second, for what is said of the last seconds.
import {useEffect, useState} from 'react'

export function useSeconds() {
  const [, tick] = useState(0)
  useEffect(() => {
    const each = setInterval(() => { if (!document.hidden) tick(n => n + 1) }, 1000)
    return () => clearInterval(each)
  }, [])
}
