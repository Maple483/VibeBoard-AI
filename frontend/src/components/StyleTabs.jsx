import React, { useLayoutEffect, useRef } from 'react'
import { ART_STYLES, galleryHash } from '../discovery'

export function StyleTabs({ style, query }) {
  const active = useRef(null)
  useLayoutEffect(() => {
    const item = active.current
    if (!item) return
    const bar = item.parentElement
    const rect = item.getBoundingClientRect()
    const bounds = bar.getBoundingClientRect()
    if (rect.left < bounds.left) bar.scrollLeft += rect.left - bounds.left
    if (rect.right > bounds.right) bar.scrollLeft += rect.right - bounds.right
  }, [style])

  return <div className="gallery-style-controls">
    <nav className="style-tabs" aria-label="Art styles">
      {ART_STYLES.map(({ name }) => <a key={name} href={galleryHash(name, query)}
        ref={name === style ? active : null} aria-current={name === style ? 'page' : undefined}>{name}</a>)}
    </nav>
    <a className="style-all" href={galleryHash('', query)} aria-current={!style ? 'page' : undefined}>All artwork</a>
  </div>
}
