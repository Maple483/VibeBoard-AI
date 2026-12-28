import React, { useEffect, useRef, useState } from 'react'

const FULL = { x: 0, y: 0, width: 1, height: 1 }
const clamp = (v, min, max) => Math.min(max, Math.max(min, v))

export default function CropSelector({ image, submit, busy }) {
  const stage = useRef(null)
  const photo = useRef(null)
  const preview = useRef(null)
  const drag = useRef(null)
  const [selection, setSelection] = useState(FULL)
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  const minWidth = ready ? Math.min(1, 16 / photo.current.naturalWidth) : 0.01
  const minHeight = ready ? Math.min(1, 16 / photo.current.naturalHeight) : 0.01

  useEffect(() => {
    if (!ready || !preview.current) return
    const { naturalWidth, naturalHeight } = photo.current
    const width = naturalWidth * selection.width
    const height = naturalHeight * selection.height
    const scale = Math.min(1, 280 / width, 160 / height)
    const canvas = preview.current
    canvas.width = Math.max(1, Math.round(width * scale))
    canvas.height = Math.max(1, Math.round(height * scale))
    canvas.getContext('2d').drawImage(photo.current, selection.x * naturalWidth, selection.y * naturalHeight,
      width, height, 0, 0, canvas.width, canvas.height)
  }, [ready, selection])

  function position(event) {
    const bounds = stage.current.getBoundingClientRect()
    return {
      x: clamp((event.clientX - bounds.left) / bounds.width, 0, 1),
      y: clamp((event.clientY - bounds.top) / bounds.height, 0, 1),
    }
  }

  function start(event, resizing = false) {
    if (!ready || busy || !event.isPrimary || event.button !== 0) return
    event.stopPropagation()
    drag.current = {
      pointer: event.pointerId, resizing, start: position(event), previous: selection,
    }
    stage.current.setPointerCapture(event.pointerId)
  }

  function move(event) {
    const active = drag.current
    if (active?.pointer !== event.pointerId) return
    const { x, y } = position(event)
    const previous = active.previous
    if (active.resizing) {
      setSelection({ ...previous,
        width: clamp(x - previous.x, minWidth, 1 - previous.x),
        height: clamp(y - previous.y, minHeight, 1 - previous.y),
      })
    } else {
      const left = Math.min(x, active.start.x)
      const top = Math.min(y, active.start.y)
      const width = Math.max(minWidth, Math.abs(x - active.start.x))
      const height = Math.max(minHeight, Math.abs(y - active.start.y))
      setSelection({ x: Math.min(left, 1 - width), y: Math.min(top, 1 - height), width, height })
    }
  }

  function stop(event, cancelled = false) {
    if (drag.current?.pointer !== event.pointerId) return
    if (cancelled) setSelection(drag.current.previous)
    else if (position(event).x !== drag.current.start.x || position(event).y !== drag.current.start.y) move(event)
    drag.current = null
  }

  return <div className="crop-tool">
    <p className="muted">Drag over the artwork to select a region. Use the bottom-right handle or the sliders to resize it.</p>
    {failed ? <p role="alert">The artwork preview could not load.</p> :
      <div className="crop-stage" ref={stage} onPointerDown={start} onPointerMove={move}
        onPointerUp={stop} onPointerCancel={event => stop(event, true)}>
        <img ref={photo} src={image.url} alt={'Select a region of ' + image.title} draggable="false"
          onLoad={() => setReady(true)} onError={() => { setReady(false); setFailed(true) }} />
        {ready && <div className="crop-box" style={{
          left: (100 * selection.x) + '%', top: (100 * selection.y) + '%',
          width: (100 * selection.width) + '%', height: (100 * selection.height) + '%',
        }}><span className="crop-handle" aria-hidden="true" onPointerDown={event => start(event, true)} /></div>}
      </div>}
    {ready && <>
      <div className="crop-fields">
        {[
          ['x', 'Region left', 0, 1 - selection.width],
          ['y', 'Region top', 0, 1 - selection.height],
          ['width', 'Region width', minWidth, 1 - selection.x],
          ['height', 'Region height', minHeight, 1 - selection.y],
        ].map(([field, label, min, max]) => <label key={field}>{label}
          <input type="range" min={min} max={max} step="any" value={selection[field]} disabled={busy}
            onChange={event => setSelection({ ...selection, [field]: Number(event.target.value) })} />
        </label>)}
      </div>
      <div className="crop-thumbnail">
        <p className="muted">Selected region preview</p>
        <canvas ref={preview} role="img" aria-label="Selected region preview" />
      </div>
      <div className="visual-actions">
        <button type="button" className="subtle-button" disabled={busy} onClick={() => setSelection(FULL)}>Reset region</button>
        <button type="button" className="primary" disabled={busy} onClick={() => submit(selection)}>Search selected region</button>
      </div>
    </>}
  </div>
}
