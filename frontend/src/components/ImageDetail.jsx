import React, { useEffect, useRef, useState } from 'react'
import { Bookmark, Crop, Heart, Sparkles, X, ZoomIn } from 'lucide-react'
import { artworkStyle } from '../discovery'
import { api } from '../services/api'
import { Photo, likeCountLabel } from './Gallery'
import State from './State'
import RelatedTutorials from './RelatedTutorials'
import RegionSearch from './RegionSearch'
import RegionPicker from './RegionPicker'
import CoachChat, { COACH_STYLES } from './CoachChat'
import ArtworkViewer from './ArtworkViewer'
import useImageResource from '../hooks/useImageResource'
import useImpressions from '../hooks/useImpressions'

export default function ImageDetail({ imageId, close, open, onLike, onSave, busy, actionError, revision, notice, onInteraction, impressionsPaused }) {
  const modal = useRef(null)
  const dismiss = useRef(null)
  const panel = useRef(null)
  const [viewing, setViewing] = useState(false)
  const [selectingRegion, setSelectingRegion] = useState(false)
  const [coaching, setCoaching] = useState(false)
  const [coachRegion, setCoachRegion] = useState(null)
  const coachButton = useRef(null)
  const lastViewed = useRef(null)
  const detail = useImageResource(imageId, api.image, revision)
  const similar = useImageResource(imageId, api.similar)
  const similarGrid = useImpressions(similar.value, onInteraction, impressionsPaused || viewing || selectingRegion || !detail.value)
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
    setSelectingRegion(false)
    setCoaching(false)
    setCoachRegion(null)
    modal.current.querySelector('.image-dialog-body').scrollTop = 0
    if (panel.current) panel.current.scrollTop = 0
    dismiss.current.focus({ preventScroll: true })
  }, [imageId])

  async function like() {
    const result = await onLike(image)
    if (result) detail.update(result)
  }

  function closeDetail() {
    modal.current.close()
    close()
  }

  function openCoach() {
    setCoaching(true)
    panel.current.scrollTop = 0
    modal.current.querySelector('.image-dialog-body').scrollTop = 0
  }

  function closeCoach() {
    setCoaching(false)
    setCoachRegion(null)
    coachButton.current?.focus()
  }

  return <dialog ref={modal} aria-label={image?.title || 'Image detail'} className="image-dialog"
    onCancel={event => { event.preventDefault(); if (coaching) closeCoach(); else closeDetail() }}>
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
            {coaching ? <div className="coach-region">
              <RegionPicker image={image} onSelection={setCoachRegion}>{({ selection, reset }) =>
                <button className="subtle-button" type="button" disabled={!selection} onClick={reset}>Reset selection</button>
              }</RegionPicker>
            </div> : <button type="button" className="detail-preview" aria-label={'Enlarge ' + image.title}
              onClick={() => setViewing(true)}>
              <Photo key={image.id} src={image.url} alt={image.title} eager />
              <span className="preview-zoom" aria-hidden="true"><ZoomIn size={19} /></span>
            </button>}
            <div ref={panel} className="detail-side">
              {coaching && <CoachChat image={image} region={coachRegion} close={closeCoach}
                onVideoClick={() => onInteraction(image.id, 'tutorial_click')} />}
              <div className="detail-info">
                <p className="detail-category">{image.category} <span>·</span> {image.medium}</p>
                <h1>{image.title}</h1>
                <p className="detail-styles">{artworkStyle(image)}</p>
                {image.artist && <p className="detail-artist">{image.artist}</p>}
                {image.source_url && <a className="detail-credit" href={image.source_url} target="_blank" rel="noreferrer">{image.attribution}</a>}
                {image.license && <span className="detail-license"> {image.source_url ? ' · ' : ''}{image.license}</span>}
                {image.description && <p className="artwork-description">{image.description}</p>}
                <div className="detail-actions">
                  <button type="button" className={'subtle-button ' + (image.liked ? 'detail-liked' : '')}
                    aria-label={image.liked ? "Unlike" : "Like"} aria-describedby="detail-like-total"
                    aria-pressed={image.liked} disabled={busy !== null} onClick={like}>
                    <Heart size={17} fill={image.liked ? 'currentColor' : 'none'} />
                    {image.liked ? 'Unlike' : 'Like'}
                    <span id="detail-like-total" className="detail-like-count">{likeCountLabel(image.like_count)}</span>
                  </button>
                  <button type="button" className="primary" onClick={() => onSave(image)}>
                    <Bookmark size={17} /> Save to moodboard
                  </button>
                  {image.styles.some(style => COACH_STYLES.includes(style)) &&
                    <button ref={coachButton} type="button" className="subtle-button"
                      aria-expanded={coaching} onClick={coaching ? closeCoach : openCoach}>
                      <Sparkles size={17} /> Ask AI Coach
                    </button>}
                </div>
                {actionError && <p role="alert" className="error">{actionError}</p>}
                <div className="detail-tags">
                  <h2><Sparkles size={17} /> AI-generated tags</h2>
                  {image.ai_tags.length ? <ul>{image.ai_tags.map(item =>
                    <li key={item.tag}>{item.tag}</li>)}</ul> : <p className="muted">No AI tags are available for this image yet.</p>}
                </div>
              </div>
              <RelatedTutorials imageId={image.id} onVideoClick={() => onInteraction(image.id, 'tutorial_click')} />
              <section className="detail-similar" aria-labelledby="similar-heading">
                <h2 id="similar-heading">Visually similar images</h2>
                <button type="button" className="subtle-button region-trigger" onClick={() => setSelectingRegion(true)}>
                  <Crop size={16} /> Find similar details
                </button>
                <State loading={!similar.value} error={similar.error} retry={similar.retry}
                  empty={similar.value?.length === 0 ? ['No similar images yet', image.embedding_ready
                    ? 'Other images need embeddings before they can be compared.'
                    : 'This image has not been analyzed yet.'] : null}>
                  {similar.value && <div className="similar-grid" ref={similarGrid}>{similar.value.map(item =>
                    <button type="button" key={item.id} className="similar-card" data-impression-id={item.id}
                      aria-label={'Open ' + item.title} onClick={() => open(item.id)}>
                      <Photo src={item.url} alt="" />
                      <span>{item.title}<small className="similar-style">{artworkStyle(item)}</small></span>
                    </button>)}</div>}
                </State>
              </section>
            </div>
          </div>
          {viewing && <ArtworkViewer image={image} close={() => setViewing(false)} />}
          {selectingRegion && <RegionSearch key={image.id} image={image} close={() => setSelectingRegion(false)} open={open} />}
        </>}
      </State>
    </div>
  </dialog>
}
