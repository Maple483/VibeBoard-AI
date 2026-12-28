import React, { useState } from 'react'
import { Bookmark, Heart, ImageOff, X } from 'lucide-react'
import { artworkStyle } from '../discovery'
import useImpressions from '../hooks/useImpressions'

export function Photo({ src, fallbackSrc, alt, className = '', eager = false, referrerPolicy, style, onLoad }) {
  const [failed, setFailed] = useState(null)
  const [fallbackFailed, setFallbackFailed] = useState(null)
  const active = failed === src && fallbackSrc !== src ? fallbackSrc : src
  const unavailable = !active || (active === src && failed === src) || fallbackFailed === active
  return !unavailable
    ? <img className={className} src={active} alt={alt} referrerPolicy={referrerPolicy} style={style}
        loading={eager ? 'eager' : 'lazy'} decoding="async" onLoad={onLoad}
        onError={() => active === src ? setFailed(src) : setFallbackFailed(active)} />
    : <div className={'photo-fallback ' + className} role="img" aria-label={alt || 'No cover image'}>
        <ImageOff size={24} />
      </div>
}

export function Gallery({ images, onLike, onSave, onRemove, onOpen, busy, onImpression, impressionsPaused, paged = false }) {
  const grid = useImpressions(images, onImpression, impressionsPaused)
  return <div className={paged ? "gallery gallery-paged" : "gallery"} ref={grid}>
    {images.map(image => <article key={image.id} className="pin">
      <div className={'pin-media shape-' + image.shape} data-impression-id={image.id}>
        <button type="button" className="pin-open" aria-label={'Open ' + image.title}
          onClick={() => onOpen(image.id)}>
          <Photo src={image.url} alt="" />
        </button>
        <button type="button" className={'like-button ' + (image.liked ? 'liked' : '')}
          aria-label={(image.liked ? 'Unlike ' : 'Like ') + image.title} aria-pressed={image.liked}
          disabled={busy === image.id} onClick={() => onLike(image)}>
          <Heart size={18} fill={image.liked ? 'currentColor' : 'none'} />
        </button>
      </div>
      <div className="pin-info">
        <div className="min-w-0">
          <h3>{image.title}</h3>
          <p className="pin-style">{artworkStyle(image)}</p>
          {image.attribution && <a className="pin-credit" href={image.source_url} target="_blank" rel="noreferrer">{image.attribution}</a>}
        </div>
        <button type="button" className="icon-button" disabled={busy === image.id}
          aria-label={(onRemove ? 'Remove ' : 'Save ') + image.title}
          title={onRemove ? 'Remove from moodboard' : 'Save to moodboard'}
          onClick={() => onRemove ? onRemove(image) : onSave(image)}>
          {onRemove ? <X size={18} /> : <Bookmark size={18} />}
        </button>
      </div>
    </article>)}
  </div>
}
