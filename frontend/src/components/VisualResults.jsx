import React, { useMemo } from 'react'
import { Photo } from './Gallery'
import { artworkStyle } from '../discovery'
import useImpressions from '../hooks/useImpressions'

export default function VisualResults({ result, open, onInteraction, paused }) {
  const { reference_styles: styles, same_style: same, other_styles: other } = result
  const images = useMemo(() => [...same, ...other], [same, other])
  const grid = useImpressions(images, onInteraction, paused)
  const groups = styles.length ? [
    ['Similar in the same style', same, 'No results in ' + styles.join(' or ') + '.'],
    ['Similar across other styles', other, 'No results in other styles.'],
  ] : [['Similar across other styles', other, 'Generate gallery embeddings to find visually similar artwork.']]

  if (!result.catalog_ready) return <p className="muted">Generate gallery embeddings to find visually similar artwork.</p>

  return <div ref={grid} className="visual-results">
    {groups.map(([heading, items, empty]) => <section key={heading} aria-label={heading}>
      <h3>{heading}</h3>
      {items.length ? <div className="similar-grid">{items.map(image =>
        <button type="button" key={image.id} className="similar-card" data-impression-id={image.id}
          aria-label={'Open ' + image.title} onClick={() => open(image.id)}>
          <Photo src={image.url} alt="" />
          <span>{image.title}<small className="similar-style">{artworkStyle(image)}</small></span>
        </button>)}</div> : <p className="muted">{empty}</p>}
    </section>)}
  </div>
}
