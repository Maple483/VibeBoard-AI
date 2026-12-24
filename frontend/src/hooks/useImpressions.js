import { useEffect, useRef } from 'react'

const VISIBLE_MS = 700

export default function useImpressions(images, onImpression, paused) {
  const grid = useRef(null)
  const sent = useRef(new Set())

  useEffect(() => {
    if (paused || !grid.current || !onImpression || !window.IntersectionObserver) return
    const cards = [...grid.current.querySelectorAll('[data-impression-id]')]
    const timers = new Map()

    function cancel(card) {
      clearTimeout(timers.get(card))
      timers.delete(card)
    }

    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        const card = entry.target
        if (document.hidden || entry.intersectionRatio < 0.5) {
          cancel(card)
          continue
        }
        if (timers.has(card)) continue
        timers.set(card, setTimeout(async () => {
          timers.delete(card)
          const id = Number(card.dataset.impressionId)
          if (document.hidden || sent.current.has(id)) return
          sent.current.add(id)
          observer.unobserve(card)
          if (!await onImpression(id, 'impression')) sent.current.delete(id)
        }, VISIBLE_MS))
      }
    }, { threshold: 0.5 })

    function watchVisibleTab() {
      observer.disconnect()
      for (const card of timers.keys()) cancel(card)
      if (!document.hidden) {
        for (const card of cards) {
          if (!sent.current.has(Number(card.dataset.impressionId))) observer.observe(card)
        }
      }
    }

    watchVisibleTab()
    document.addEventListener('visibilitychange', watchVisibleTab)
    return () => {
      document.removeEventListener('visibilitychange', watchVisibleTab)
      observer.disconnect()
      for (const card of timers.keys()) cancel(card)
    }
  }, [images, onImpression, paused])

  return grid
}
