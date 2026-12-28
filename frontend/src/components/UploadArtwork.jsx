import React, { useEffect, useRef, useState } from 'react'
import { Sparkles } from 'lucide-react'
import { GALLERY_STYLES } from '../discovery'
import { api } from '../services/api'

const EMPTY = { title: '', style: '', subject: '', medium: '', description: '', tags: '', artist: '', license: '' }
const FILE_TYPES = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp' }
const LICENSES = ['All rights reserved (display permission)', 'CC BY 4.0', 'CC BY-SA 4.0', 'CC0 1.0']

export function ArtworkFields({ fields, update, disabled }) {
  return <fieldset className="artwork-fields" disabled={disabled}>
    <label>Title<input required maxLength={120} value={fields.title} onChange={e => update('title', e.target.value)} /></label>
    <label>Art style<select required value={fields.style} onChange={e => update('style', e.target.value)}>
      <option value="">Choose an art style</option>
      {GALLERY_STYLES.map(({ name }) => <option key={name}>{name}</option>)}
    </select></label>
    <label>Subject<input required maxLength={100} value={fields.subject} onChange={e => update('subject', e.target.value)} /></label>
    <label>Medium<input maxLength={100} value={fields.medium} onChange={e => update('medium', e.target.value)} /></label>
    <label className="artwork-field-wide">Description<textarea rows={4} maxLength={1200}
      value={fields.description} onChange={e => update('description', e.target.value)} /></label>
    <label className="artwork-field-wide">Tags<input maxLength={360} placeholder="Separate tags with commas"
      value={fields.tags} onChange={e => update('tags', e.target.value)} /></label>
    <label>Artist display name<input required maxLength={80} value={fields.artist} onChange={e => update('artist', e.target.value)} /></label>
    <label>License / sharing permission<select required value={fields.license} onChange={e => update('license', e.target.value)}>
      <option value="">Choose a license</option>
      {LICENSES.map(license => <option key={license}>{license}</option>)}
    </select></label>
  </fieldset>
}

export default function UploadArtwork() {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [fields, setFields] = useState(EMPTY)
  const [suggestions, setSuggestions] = useState(null)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const input = useRef(null)
  const pending = useRef(null)

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  useEffect(() => () => pending.current?.abort(), [])

  function update(name, value) {
    setFields(previous => ({ ...previous, [name]: value }))
  }

  function select(file) {
    pending.current?.abort()
    setWorking(false)
    setSuggestions(null)
    setFields(EMPTY)
    setPreview('')
    setFile(null)
    setError('')
    if (!file) return
    const type = Object.values(FILE_TYPES).includes(file.type) ? file.type : FILE_TYPES[file.name.split('.').at(-1).toLowerCase()]
    if (!type) return setError('Choose a JPG, PNG or WebP image.')
    if (!file.size || file.size > 8 * 1024 * 1024) return setError('Choose an image up to 8 MiB.')
    setFile(file.type === type ? file : file.slice(0, file.size, type))
  }

  async function suggest() {
    if (!file || working) return
    const request = new AbortController()
    pending.current = request
    setWorking(true)
    setError('')
    try {
      const result = await api.artworkSuggestions(file, request.signal)
      if (request.signal.aborted) return
      setSuggestions(result)
      setFields(previous => {
        const entries = Object.entries({ ...result, tags: result.tags.join(', ') })
        return { ...previous, ...Object.fromEntries(entries.filter(([name]) => !previous[name])) }
      })
    } catch (failure) {
      if (!request.signal.aborted) setError(failure.message)
    } finally {
      if (!request.signal.aborted) setWorking(false)
    }
  }

  return <section className="content artwork-editor">
    <div className="section-heading browse-heading"><h1>Upload Artwork</h1></div>
    <div className="artwork-upload">
      <label htmlFor="artwork-file">Choose artwork</label>
      <input id="artwork-file" ref={input} type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
        onChange={event => select(event.target.files[0])} aria-describedby="artwork-file-help" />
      <p className="muted" id="artwork-file-help">JPG, PNG or WebP, up to 8 MiB and 4096 pixels per side.</p>
      {preview && <img className="artwork-upload-preview" src={preview} alt="Artwork preview" />}
      {file && <div className="artwork-actions">
        <button type="button" className="subtle-button" onClick={() => input.current.click()}>Replace image</button>
        <button type="button" className="subtle-button" onClick={() => { input.current.value = ''; select() }}>Remove image</button>
        <button type="button" className="subtle-button" disabled={working} onClick={suggest}>
          <Sparkles size={16} /> {working ? 'Analyzing artwork…' : 'Generate AI suggestions'}
        </button>
      </div>}
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {suggestions && <p className="artwork-suggestions" role="status">AI-generated suggestions filled any matching empty fields. Review and edit them. Uncertain fields were left blank.</p>}
    <ArtworkFields fields={fields} update={update} disabled={working} />
  </section>
}
