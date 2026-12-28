import React, { useEffect, useRef, useState } from 'react'
import { Bookmark, Heart, Sparkles, X, ZoomIn } from 'lucide-react'
import { artworkStyle } from '../discovery'
import { api } from '../services/api'
import { Photo } from './Gallery'
import State from './State'
import RelatedTutorials from './RelatedTutorials'
import ArtworkViewer from './ArtworkViewer'
import useImageResource from '../hooks/useImageResource'
import ArtworkVisualSearch from './ArtworkVisualSearch'

export default function ImageDetail({ imageId, close, open, onLike, onSave, busy, actionError, revision, notice, onInteraction, impressionsPaused }) {
  const modal = useRef(null)
  const dismiss = useRef(null)
  const panel = useRef(null)
  const [viewing, setViewing] = useState(false)
  const lastViewed = useRef(null)
  const detail = useImageResource(imageId, api.image, revision)
  const image = detail.value
  const viewedId = image?.id

  useEffect(() => {
    if (viewedId && lastViewed.current !== viewedId) {
      lastViewed.current = viewedId
      onInteraction(viewedId, 'detail_view')
    }
  }, [viewedId, onInteraction])

  useEffect(() => { modal.current.showModal() }, [])
  useEffect(() => {
    setViewing(false)
    modal.current.querySelector('.image-dialog-body').scrollTop = 0
    if (panel.current) panel.current.scrollTop = 0
    dismiss.current.focus({ preventScroll: true })
  }, [imageId])

  async function like() {
    const liked = await onLike(image)
    if (typeof liked === 'boolean') detail.update({ liked })
  }

  function closeDetail() {
    modal.current.close()
    close()
  }

  return <dialog ref={modal} aria-label={image?.title || 'Image detail'} className="image-dialog"
    onCancel={event => { event.preventDefault(); closeDetail() }}>
    <div className="image-dialog-bar">
      {notice && <span className="detail-notice" role="status">{notice}</span>}
      <button ref={dismiss} type="button" className="icon-button" aria-label="Close image detail" onClick={closeDetail}>
        <X size={22} />
      </button>
    </div>
    <div className="image-dialog-body">
      <State error={detail.error} loading={!image} retry={detail.retry}>
        {image && <>
          <div className="image-detail">
            <button type="button" className="detail-preview" aria-label={'Enlarge ' + image.title}
              onClick={() => setViewing(true)}>
              <Photo key={image.id} src={image.url} alt={image.title} eager />
              <span className="preview-zoom" aria-hidden="true"><ZoomIn size={19} /></span>
            </button>
            <div ref={panel} className="detail-side">
              <div className="detail-info">
                <p className="detail-category">{image.category} <span>·</span> {image.medium}</p>
                <h1>{image.title}</h1>
                <p className="detail-styles">{artworkStyle(image)}</p>
                {image.artist && <p className="detail-artist">{image.artist}</p>}
                <a className="detail-credit" href={image.source_url} target="_blank" rel="noreferrer">{image.attribution}</a>
                {image.license && <span className="detail-license"> · {image.license}</span>}
                <div className="detail-actions">
                  <button type="button" className={'subtle-button ' + (image.liked ? 'detail-liked' : '')}
                    aria-pressed={image.liked} disabled={busy !== null} onClick={like}>
                    <Heart size={17} fill={image.liked ? 'currentColor' : 'none'} />
                    {image.liked ? 'Unlike' : 'Like'}
                  </button>
                  <button type="button" className="primary" onClick={() => onSave(image)}>
                    <Bookmark size={17} /> Save to moodboard
                  </button>
                </div>
                {actionError && <p role="alert" className="error">{actionError}</p>}
                <div className="detail-tags">
                  <h2><Sparkles size={17} /> AI-generated tags</h2>
                  {image.ai_tags.length ? <ul>{image.ai_tags.map(item =>
                    <li key={item.tag}>{item.tag}</li>)}</ul> : <p className="muted">No AI tags are available for this image yet.</p>}
                </div>
              </div>
              <RelatedTutorials imageId={image.id} onVideoClick={() => onInteraction(image.id, 'tutorial_click')} />
              <ArtworkVisualSearch key={image.id} image={image} open={open}
                onInteraction={onInteraction} paused={impressionsPaused || viewing} />
            </div>
          </div>
          {viewing && <ArtworkViewer image={image} close={() => setViewing(false)} />}
        </>}
      </State>
    </div>
  </dialog>
}
