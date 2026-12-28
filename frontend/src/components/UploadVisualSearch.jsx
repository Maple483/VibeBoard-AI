import React, { useEffect, useRef, useState } from 'react'
import { GALLERY_STYLES } from '../discovery'
import { api } from '../services/api'
import State from './State'
import VisualResults from './VisualResults'

const FILE_TYPES = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp' }
const MAX_BYTES = 8 * 1024 * 1024

export default function UploadVisualSearch({ open, onInteraction, paused }) {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [style, setStyle] = useState('auto')
  const [suggestion, setSuggestion] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const request = useRef(null)

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  useEffect(() => () => request.current?.abort(), [])

  function choose(event) {
    request.current?.abort()
    setLoading(false)
    setResult(null)
    setSuggestion(null)
    setStyle('auto')
    setError('')
    setPreview('')
    setFile(null)
    const selected = event.target.files?.[0]
    if (!selected) return
    const extension = selected.name.split('.').at(-1).toLowerCase()
    const type = selected.type || FILE_TYPES[extension]
    if (!Object.values(FILE_TYPES).includes(type)) return setError('Choose a JPG, PNG, or WebP image.')
    if (!selected.size || selected.size > MAX_BYTES) return setError('Choose an image no larger than 8 MiB.')
    setFile(selected.type ? selected : selected.slice(0, selected.size, type))
  }

  async function search(event) {
    event?.preventDefault()
    if (!file || loading) return
    const controller = new AbortController()
    request.current = controller
    setError('')
    setLoading(true)
    try {
      const response = await api.visualUpload(file, style, controller.signal)
      if (controller.signal.aborted) return
      if (style === 'auto') {
        setSuggestion(response.suggested_style)
        setStyle(response.suggested_style || '')
      }
      setResult(response)
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message)
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  return <section className="content visual-upload">
    <div className="section-heading browse-heading"><h1>Visual search</h1></div>
    <form className="visual-upload-form" onSubmit={search}>
      <label htmlFor="visual-file">Upload a reference image</label>
      <p id="visual-file-help" className="muted">JPG, PNG, or WebP. Up to 8 MiB. Your upload is used for this search and is never saved.</p>
      <input id="visual-file" type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
        aria-describedby="visual-file-help" onChange={choose} />
      {preview && <img className="upload-preview" src={preview} alt="Uploaded reference preview" />}
      <label htmlFor="visual-style">Compare by art style</label>
      <select id="visual-style" value={style} onChange={event => setStyle(event.target.value)} disabled={loading}>
        <option value="auto">Suggest a style</option>
        <option value="">Any art style</option>
        {GALLERY_STYLES.map(({ name }) => <option key={name}>{name}</option>)}
      </select>
      {suggestion && <p className="muted">Suggested style: {suggestion}. Use it or choose another style.</p>}
      {result && !suggestion && !result.reference_styles.length && <p className="muted">Showing visual matches across all styles.</p>}
      <button type="submit" className="primary" disabled={!file || loading}>{loading ? 'Searching…' : 'Find visually similar artwork'}</button>
    </form>
    <State loading={loading} error={error} retry={search}>
      {result && <VisualResults result={result} open={open} onInteraction={onInteraction} paused={paused} />}
    </State>
  </section>
}
