import React, { useEffect, useId, useRef, useState } from 'react'
import { DEFAULT_REGION, adjustRegion, pixelBounds, regionFromDrag, regionPoint } from '../regionSelection'

const corners = { nw: 'top left', ne: 'top right', sw: 'bottom left', se: 'bottom right' }
const steps = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }
const minPixels = 16

export default function RegionPicker({ image, busy = false, onSelection, children }) {
  const helpId = useId()
  const stage = useRef(null)
  const preview = useRef(null)
  const source = useRef(null)
  const drag = useRef(null)
  const [selection, setSelection] = useState(DEFAULT_REGION)
  const [natural, setNatural] = useState(null)
  const [error, setError] = useState('')
  const minWidth = natural ? minPixels / natural.width : 1
  const minHeight = natural ? minPixels / natural.height : 1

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

  const readySelection = natural ? selection : null
  useEffect(() => { onSelection?.(readySelection) }, [onSelection, readySelection])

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

  function reset() {
    setSelection(Math.min(natural.width, natural.height) * 0.6 >= minPixels
      ? DEFAULT_REGION : { left: 0, top: 0, right: 1, bottom: 1 })
  }

  return <>
    <p className="muted" id={helpId}>Drag to select, move, or resize a detail. Use arrow keys on the selection or a corner.</p>
    <div className="region-stage" ref={stage} onPointerDown={start} onPointerMove={move}
      onPointerUp={stop} onPointerCancel={event => stop(event, true)}>
      <img ref={source} src={image.url} draggable="false" alt={image.title}
        onLoad={event => {
          const { naturalWidth: width, naturalHeight: height } = event.currentTarget
          if (Math.min(width, height) < minPixels) {
            setError('This image is too small to select a region.')
            return
          }
          setNatural({ width, height })
          if (Math.min(width, height) * 0.6 < minPixels) setSelection({ left: 0, top: 0, right: 1, bottom: 1 })
        }}
        onError={() => setError('The stored artwork image could not load.')} />
      {natural && <div tabIndex={0} role="group" aria-label="Region selection"
        aria-describedby={helpId} className="region-rect"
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
    {error && <p className="error" role="alert">{error}</p>}
    {children({ selection: readySelection, reset })}
  </>
}
