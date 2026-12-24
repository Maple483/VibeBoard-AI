import React, { useState } from 'react'
import { Bookmark, Heart, ImageOff, X } from 'lucide-react'

export function Photo({ src, alt, className = '', eager = false, referrerPolicy }) {
  const [failed, setFailed] = useState(false)
  return src && !failed
    ? <img className={className} src={src} alt={alt} referrerPolicy={referrerPolicy} loading={eager ? 'eager' : 'lazy'} decoding="async" onError={() => setFailed(true)} />
    : <div className={'photo-fallback ' + className} role="img" aria-label={alt || 'No cover image'}>
        <ImageOff size={24} />
      </div>
}

export function Gallery({ images, onLike, onSave, onRemove, onOpen, busy }) {
  return <div className="gallery">
    {images.map(image => <article key={image.id} className="pin">
      <div className={'pin-media shape-' + image.shape}>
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
          <p>{image.category} <span>·</span> <a href={image.source_url} target="_blank" rel="noreferrer">{image.attribution}</a></p>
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
