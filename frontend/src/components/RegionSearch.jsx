import React, { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { api } from '../services/api'
import { artworkStyle } from '../discovery'
import { Photo } from './Gallery'
import RegionPicker from './RegionPicker'

export default function RegionSearch({ image, close, open }) {
  const dialog = useRef(null)
  const request = useRef(null)
  const [results, setResults] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const current = dialog.current
    current.showModal()
    return () => {
      request.current?.abort()
      current.close()
    }
  }, [])

  async function search(selection) {
    if (request.current || !selection) return
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setError('')
    setResults(null)
    try {
      const result = await api.similarRegion(image.id, selection, controller.signal)
      if (!controller.signal.aborted) setResults(result)
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message)
    } finally {
      request.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  const groups = results ? [
    ['Similar in this style', results.same_style],
    ['Similar across other styles', results.other_styles],
  ] : []

  return <dialog className="board-dialog region-dialog" ref={dialog} aria-labelledby="region-heading"
    onCancel={event => { event.preventDefault(); event.stopPropagation(); close() }}>
    <div className="region-heading">
      <h2 id="region-heading">Find similar details</h2>
      <button className="icon-button" type="button" onClick={close} aria-label="Close region search"><X size={20} /></button>
    </div>
    <RegionPicker image={image} busy={busy}>{({ selection, reset }) =>
      <div className="region-actions">
        <button className="subtle-button" type="button" disabled={!selection || busy} onClick={() => {
          reset()
          setResults(null)
          setError('')
        }}>Reset selection</button>
        <button className="subtle-button" type="button" onClick={close}>Cancel</button>
        <button className="primary" type="button" disabled={!selection || busy} onClick={() => search(selection)}>
          {busy ? 'Searching…' : 'Search selected region'}
        </button>
      </div>
    }</RegionPicker>
    {error && <p className="error" role="alert">{error}</p>}
    {results && groups.every(([, items]) => !items.length) &&
      <p className="muted" role="status">No matches found. Try a different region or generate more gallery embeddings.</p>}
    {groups.map(([heading, items]) => <section key={heading} className="region-results" aria-label={heading}>
      <h3>{heading}</h3>
      {items.length ? <div className="similar-grid">{items.map(item =>
        <button type="button" key={item.id} className="similar-card" aria-label={'Open ' + item.title}
          onClick={() => { close(); open(item.id) }}>
          <Photo src={item.url} alt="" />
          <span>{item.title}<small className="similar-style">{artworkStyle(item)}</small></span>
        </button>)}</div> : <p className="muted">No matches in this group.</p>}
    </section>)}
  </dialog>
}
