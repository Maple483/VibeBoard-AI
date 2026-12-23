import React, { useEffect, useRef, useState } from 'react'
import { Bookmark, Heart, Sparkles, X } from 'lucide-react'
import { api } from '../services/api'
import { Photo } from './Gallery'
import State from './State'

function useImageResource(imageId, load, revision = 0) {
  const [response, setResponse] = useState(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    load(imageId, controller.signal).then(value => {
      if (!controller.signal.aborted) setResponse({ imageId, value, error: '' })
    }).catch(error => {
      if (!controller.signal.aborted) setResponse({ imageId, value: null, error: error.message })
    })
    return () => controller.abort()
  }, [imageId, load, attempt, revision])

  function retry() {
    setResponse(null)
    setAttempt(value => value + 1)
  }

  function update(changes) {
    setResponse(previous => previous?.imageId === imageId && previous.value
      ? { ...previous, value: { ...previous.value, ...changes } }
      : previous)
  }

  const current = response?.imageId === imageId ? response : null
  return { value: current?.value, error: current?.error, retry, update }
}

export default function ImageDetail({ imageId, close, open, onLike, onSave, busy, actionError, revision, notice }) {
  const modal = useRef(null)
  const dismiss = useRef(null)
  const detail = useImageResource(imageId, api.image, revision)
  const similar = useImageResource(imageId, api.similar)
  const image = detail.value

  useEffect(() => { modal.current.showModal() }, [])
  useEffect(() => {
    modal.current.scrollTop = 0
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
            <div className="detail-preview">
              <Photo key={image.id} src={image.url} alt={image.title} eager />
            </div>
            <div className="detail-info">
              <p className="detail-category">{image.category} <span>·</span> {image.medium}</p>
              <h1>{image.title}</h1>
              <a className="detail-credit" href={image.source_url} target="_blank" rel="noreferrer">{image.attribution}</a>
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
          </div>
          <section className="detail-similar" aria-labelledby="similar-heading">
            <h2 id="similar-heading">Visually similar images</h2>
            <State loading={!similar.value} error={similar.error} retry={similar.retry}
              empty={similar.value?.length === 0 ? ['No similar images yet', image.embedding_ready
                ? 'Other images need embeddings before they can be compared.'
                : 'This image has not been analyzed yet.'] : null}>
              {similar.value && <div className="similar-grid">{similar.value.map(item =>
                <button type="button" key={item.id} className="similar-card" aria-label={'Open ' + item.title}
                  onClick={() => open(item.id)}>
                  <Photo src={item.url} alt="" />
                  <span>{item.title}</span>
                </button>)}</div>}
            </State>
          </section>
        </>}
      </State>
    </div>
  </dialog>
}
