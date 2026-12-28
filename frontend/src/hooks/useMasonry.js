import { useLayoutEffect } from 'react'
import { masonryColumns, masonryPositions } from '../masonry'

export default function useMasonry(ref, artworkOrder) {
  useLayoutEffect(() => {
    const gallery = ref.current
    if (!gallery || !window.ResizeObserver) return
    const cards = [...gallery.children]
    let frame = 0
    let layoutWidth = 0
    let previousCardWidth = 0

    function layout() {
      const width = gallery.getBoundingClientRect().width
      if (!width) return
      const style = getComputedStyle(gallery)
      const columns = masonryColumns(width)
      const gap = Number.parseFloat(style.getPropertyValue('--gallery-gap'))
      const cardWidth = (width - gap * (columns - 1)) / columns
      layoutWidth = width
      gallery.dataset.masonry = 'true'
      if (previousCardWidth !== cardWidth) {
        for (const card of cards) card.style.width = cardWidth + 'px'
        previousCardWidth = cardWidth
      }

      const heights = cards.map(card => card.getBoundingClientRect().height)
      const result = masonryPositions(heights, columns, gap)
      result.positions.forEach(({ column, top }, index) => {
        cards[index].style.left = column * (cardWidth + gap) + 'px'
        cards[index].style.top = top + 'px'
      })
      gallery.style.height = result.height + 'px'
    }

    const observer = new ResizeObserver(entries => {
      const needsLayout = entries.some(entry =>
        entry.target !== gallery || gallery.getBoundingClientRect().width !== layoutWidth)
      if (!needsLayout || frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        layout()
      })
    })
    layout()
    observer.observe(gallery)
    for (const card of cards) observer.observe(card)
    return () => {
      observer.disconnect()
      cancelAnimationFrame(frame)
    }
  }, [ref, artworkOrder])
}
