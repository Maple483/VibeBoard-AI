import { useLayoutEffect } from 'react'
import { masonryPositions } from '../masonry'

export default function useMasonry(ref, images) {
  useLayoutEffect(() => {
    const gallery = ref.current
    if (!gallery || !window.ResizeObserver) return
    const cards = [...gallery.children]
    let frame = 0

    function layout() {
      const width = gallery.clientWidth
      if (!width) return
      const style = getComputedStyle(gallery)
      const columns = Number(style.getPropertyValue('--gallery-columns'))
      const gap = Number.parseFloat(style.getPropertyValue('--gallery-gap'))
      const cardWidth = (width - gap * (columns - 1)) / columns
      gallery.dataset.masonry = 'true'
      for (const card of cards) card.style.width = cardWidth + 'px'

      const heights = cards.map(card => card.getBoundingClientRect().height)
      const result = masonryPositions(heights, columns, gap)
      result.positions.forEach(({ column, top }, index) => {
        cards[index].style.left = column * (cardWidth + gap) + 'px'
        cards[index].style.top = top + 'px'
      })
      gallery.style.height = result.height + 'px'
    }

    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(layout)
    })
    layout()
    observer.observe(gallery)
    for (const card of cards) observer.observe(card)
    return () => {
      observer.disconnect()
      cancelAnimationFrame(frame)
    }
  }, [ref, images])
}
