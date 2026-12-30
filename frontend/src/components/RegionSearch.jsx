import React, { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { api } from '../services/api'
import { artworkStyle } from '../discovery'
import { DEFAULT_REGION, adjustRegion, pixelBounds, regionFromDrag, regionPoint } from '../regionSelection'
import { Photo } from './Gallery'

const corners = { nw: 'top left', ne: 'top right', sw: 'bottom left', se: 'bottom right' }
const steps = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }
const minPixels = 16

export default function RegionSearch({ image, close, open }) {
  const dialog = useRef(null)
  const stage = useRef(null)
  const preview = useRef(null)
  const source = useRef(null)
  const drag = useRef(null)
  const request = useRef(null)
  const [selection, setSelection] = useState(DEFAULT_REGION)
  const [natural, setNatural] = useState(null)
  const [results, setResults] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const minWidth = natural ? minPixels / natural.width : 1
  const minHeight = natural ? minPixels / natural.height : 1

  useEffect(() => {
    const current = dialog.current
    current.showModal()
    return () => {
      request.current?.abort()
      current.close()
    }
  }, [])

  useEffect(() => {
    if (!natural) return
    const crop = pixelBounds(selection, natural.width, natural.height)
    const canvas = preview.current
    const scale = Math.min(1, 240 / crop.width, 140 / crop.height)
    canvas.width = Math.max(1, Math.round(crop.width * scale))
    canvas.height = Math.max(1, Math.round(crop.height * scale))
    canvas.getContext('2d').drawImage(source.current, crop.x, crop.y, crop.width, crop.height,
      0, 0, canvas.width, canvas.height)
  }, [natural, selection])

  function point(event) {
    return regionPoint(event.clientX, event.clientY, stage.current.getBoundingClientRect())
  }

  function start(event) {
    if (!natural || busy || !event.isPrimary || event.button !== 0) return
    const handle = event.target.closest('[data-region-handle]')?.dataset.regionHandle
    const mode = handle || (event.target.closest('.region-rect') ? 'move' : 'draw')
    drag.current = { id: event.pointerId, start: point(event), original: selection, mode }
    stage.current.setPointerCapture(event.pointerId)
  }

  function move(event) {
    const current = drag.current
    if (!current || current.id !== event.pointerId) return
    const end = point(event)
    const dx = end.x - current.start.x
    const dy = end.y - current.start.y
    if (current.mode === 'draw') {
      if (dx || dy) setSelection(regionFromDrag(current.start, end, minWidth, minHeight))
    } else setSelection(adjustRegion(current.original, current.mode, dx, dy, minWidth, minHeight))
  }

  function stop(event, cancel = false) {
    if (drag.current?.id !== event.pointerId) return
    if (cancel) setSelection(drag.current.original)
    else move(event)
    drag.current = null
  }

  function keyboard(event, mode) {
    if (!steps[event.key] || busy) return
    event.preventDefault()
    event.stopPropagation()
    const [x, y] = steps[event.key]
    const delta = event.shiftKey ? 0.05 : 0.01
    setSelection(previous => adjustRegion(previous, mode, x * delta, y * delta, minWidth, minHeight))
  }

  async function search() {
    if (request.current || !natural) return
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
    <p className="muted" id="region-help">Drag to select, move, or resize a detail. Use arrow keys on the selection or a corner.</p>
    <div className="region-stage" ref={stage} onPointerDown={start} onPointerMove={move}
      onPointerUp={stop} onPointerCancel={event => stop(event, true)}>
      <img ref={source} src={image.url} draggable="false" alt={image.title}
        onLoad={event => {
          const { naturalWidth: width, naturalHeight: height } = event.currentTarget
          if (Math.min(width, height) < minPixels) {
            setError('This image is too small for region search.')
            return
          }
          setNatural({ width, height })
          if (Math.min(width, height) * 0.6 < minPixels) setSelection({ left: 0, top: 0, right: 1, bottom: 1 })
        }}
        onError={() => setError('The stored artwork image could not load.')} />
      {natural && <div tabIndex={0} role="group" aria-label="Region selection"
        aria-describedby="region-help" className="region-rect"
        onKeyDown={event => keyboard(event, 'move')} style={{
          left: selection.left * 100 + '%', top: selection.top * 100 + '%',
          width: (selection.right - selection.left) * 100 + '%',
          height: (selection.bottom - selection.top) * 100 + '%',
        }}>
        {Object.entries(corners).map(([key, name]) =>
          <button key={key} type="button" data-region-handle={key} aria-label={'Resize ' + name + ' corner'}
            onKeyDown={event => keyboard(event, key)} />)}
      </div>}
    </div>
    {natural && <div className="region-preview">
      <span className="muted">Selected region preview</span><canvas ref={preview} role="img" aria-label="Selected region preview" />
    </div>}
    <div className="region-actions">
      <button className="subtle-button" type="button" disabled={!natural || busy} onClick={() => {
        setSelection(Math.min(natural.width, natural.height) * 0.6 >= minPixels
          ? DEFAULT_REGION : { left: 0, top: 0, right: 1, bottom: 1 })
        setResults(null)
        setError('')
      }}>Reset selection</button>
      <button className="subtle-button" type="button" onClick={close}>Cancel</button>
      <button className="primary" type="button" disabled={!natural || busy} onClick={search}>
        {busy ? 'Searching…' : 'Search selected region'}
      </button>
    </div>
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
