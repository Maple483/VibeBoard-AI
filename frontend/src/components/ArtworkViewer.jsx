import React, { useEffect, useRef, useState } from 'react'
import { X, ZoomIn, ZoomOut } from 'lucide-react'
import { Photo } from './Gallery'

export default function ArtworkViewer({ image, close }) {
  const dialog = useRef(null)
  const stage = useRef(null)
  const [size, setSize] = useState({ width: 0, height: 0 })
  const [natural, setNatural] = useState(null)
  const [zoom, setZoom] = useState(1)

  useEffect(() => {
    dialog.current.showModal()
    const observer = new ResizeObserver(([entry]) => setSize({
      width: entry.contentRect.width, height: entry.contentRect.height,
    }))
    observer.observe(stage.current)
    return () => observer.disconnect()
  }, [])

  const fit = natural && size.width && size.height
    ? Math.min(1, size.width / natural.width, size.height / natural.height) : 0
  const maxZoom = fit ? Math.min(4, 1.25 / fit) : 1
  const scale = Math.min(maxZoom, zoom) * fit
  const dimensions = scale ? { width: natural.width * scale, height: natural.height * scale } : undefined

  function changeZoom(value) {
    setZoom(Math.max(1, Math.min(maxZoom, value)))
  }

  function closeViewer() {
    dialog.current.close()
    close()
  }

  return <dialog ref={dialog} className="artwork-viewer" aria-label={'Enlarged artwork: ' + image.title}
    onCancel={event => { event.preventDefault(); event.stopPropagation(); closeViewer() }}>
    <div className="viewer-toolbar">
      <span className="viewer-title">{image.title}</span>
      <div className="viewer-controls">
        <button type="button" className="icon-button" aria-label="Zoom out" disabled={zoom <= 1}
          onClick={() => changeZoom(zoom / 1.35)}><ZoomOut size={20} /></button>
        <span className="viewer-scale" aria-live="polite">{Math.round(Math.min(maxZoom, zoom) * 100)}%</span>
        <button type="button" className="icon-button" aria-label="Zoom in" disabled={zoom >= maxZoom}
          onClick={() => changeZoom(zoom * 1.35)}><ZoomIn size={20} /></button>
        <button type="button" className="icon-button" aria-label="Close enlarged artwork" autoFocus
          onClick={closeViewer}><X size={22} /></button>
      </div>
    </div>
    <div ref={stage} className="viewer-stage">
      <div className="viewer-canvas" style={dimensions}>
        <Photo src={image.original_url || image.url} fallbackSrc={image.url} alt={image.title}
          referrerPolicy="no-referrer" eager style={dimensions} onLoad={event => {
            const original = event.currentTarget
            setNatural({ width: original.naturalWidth, height: original.naturalHeight })
          }} />
      </div>
    </div>
  </dialog>
}
