import React, { useId, useState } from 'react'
import { Bookmark, Heart, ImageOff, X } from 'lucide-react'
import { artworkStyle } from '../discovery'
import useImpressions from '../hooks/useImpressions'
import useMasonry from '../hooks/useMasonry'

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

export function likeCountLabel(count = 0) {
  return count.toLocaleString() + (count === 1 ? ' like' : ' likes')
}

function CardMedia({ image, onOpen, onLike, busy }) {
  const [loaded, setLoaded] = useState(null)
  const countId = useId()
  return <div className={'pin-media shape-' + image.shape} data-impression-id={image.id} data-preview-ready={loaded === image.url}>
    <button type="button" className="pin-open" aria-label={'Open ' + image.title}
      onClick={() => onOpen(image.id)}>
      <Photo src={image.url} alt="" onLoad={() => setLoaded(image.url)} />
    </button>
    <button type="button" className={'like-button ' + (image.liked ? 'liked' : '')}
      aria-label={(image.liked ? 'Unlike ' : 'Like ') + image.title} aria-pressed={image.liked} aria-describedby={countId}
      disabled={busy === image.id} onClick={() => onLike(image)}>
      <Heart size={15} fill={image.liked ? 'currentColor' : 'none'} />
      <span id={countId}>{likeCountLabel(image.like_count)}</span>
    </button>
  </div>
}

export function Gallery({ images, onLike, onSave, onRemove, onOpen, busy, onImpression, impressionsPaused }) {
  const grid = useImpressions(images, onImpression, impressionsPaused)
  useMasonry(grid, images.map(image => image.id).join(','))
  return <div className="gallery" ref={grid}>
    {images.map(image => <article key={image.id} className="pin">
      <CardMedia image={image} onOpen={onOpen} onLike={onLike} busy={busy} />
      <div className="pin-info">
        <div className="min-w-0">
          <h3>{image.title}</h3>
          <p className="pin-style">{artworkStyle(image)}</p>
          {image.attribution && image.source_url && <a className="pin-credit" href={image.source_url} target="_blank" rel="noreferrer">{image.attribution}</a>}
          {image.attribution && !image.source_url && <span className="pin-credit">{image.attribution}</span>}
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
