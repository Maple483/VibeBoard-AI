import React, { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../services/api'
import { Gallery } from './Gallery'
import State from './State'

export default function GalleryFeed({ style, query, emptyMessage, likeChanges, ...actions }) {
  const [page, setPage] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const activeRequest = useRef(null)
  const sentinel = useRef(null)
  const next = style ? page?.next_cursor : null

  const load = useCallback(async (cursor = '') => {
    if (activeRequest.current) return
    const request = new AbortController()
    activeRequest.current = request
    setLoading(true)
    setError(null)
    try {
      const result = await api.gallery({ style, q: query, cursor }, request.signal)
      if (!request.signal.aborted) {
        setPage(previous => cursor && previous
          ? { ...result, images: [...previous.images, ...result.images] }
          : result)
      }
    } catch (failure) {
      if (!request.signal.aborted) setError(failure)
    } finally {
      if (activeRequest.current === request) {
        activeRequest.current = null
        setLoading(false)
      }
    }
  }, [style, query])

  useEffect(() => {
    load()
    return () => {
      activeRequest.current?.abort()
      activeRequest.current = null
    }
  }, [load])

  useEffect(() => {
    if (!next || loading || error || actions.impressionsPaused || !('IntersectionObserver' in window)) return
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) load(next)
    }, { rootMargin: '250px' })
    observer.observe(sentinel.current)
    return () => observer.disconnect()
  }, [next, loading, error, load, actions.impressionsPaused])

  return <State loading={!page && loading} error={!page && error?.message} retry={() => load()}
    empty={page?.images.length === 0 && !next ? ['No images found', emptyMessage] : null}>
    {page && <>
      <Gallery {...actions} paged images={page.images.map(image => ({
        ...image, liked: likeChanges[image.id] ?? image.liked,
      }))} />
      <div className="gallery-next" ref={sentinel}>
        {loading ? <p role="status">Loading more artwork…</p> : error ? <>
          <p className="error" role="alert">{error.message}</p>
          <button className="subtle-button" type="button" onClick={() => load(error.status === 410 ? '' : next)}>
            {error.status === 410 ? 'Reload gallery' : 'Try again'}
          </button>
        </> : next ? <button className="subtle-button" type="button" onClick={() => load(next)}>Load more artwork</button>
          : <p className="muted" role="status">You’ve reached the end of the gallery.</p>}
      </div>
    </>}
  </State>
}
