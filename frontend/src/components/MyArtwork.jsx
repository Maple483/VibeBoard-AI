import React, { useEffect, useState } from 'react'
import { ImagePlus } from 'lucide-react'
import { api } from '../services/api'
import { ArtworkFields, TrainingCheckbox, artworkPayload } from './UploadArtwork'
import { Photo } from './Gallery'
import State from './State'

export default function MyArtwork({ open }) {
  const [collection, setCollection] = useState(null)
  const [editing, setEditing] = useState(null)
  const [confirmDelete, setConfirmDelete] = useState(null)
  const [sharing, setSharing] = useState(false)
  const [training, setTraining] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const request = new AbortController()
    api.myArtwork(request.signal).then(result => {
      if (!request.signal.aborted) setCollection(result)
    }).catch(failure => {
      if (!request.signal.aborted) setError(failure.message)
    })
    return () => request.abort()
  }, [revision])

  function edit(artwork) {
    const { id, title, style, subject, medium, description, artist, license, tags, sharing_confirmed, allow_training } = artwork
    setError('')
    setNotice('')
    setConfirmDelete(null)
    setSharing(sharing_confirmed)
    setTraining(allow_training)
    setEditing({ id, fields: { title, style, subject, medium, description, artist, license, tags: tags.join(', ') } })
  }

  async function run(action, message) {
    if (busy) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await action()
      setEditing(null)
      setConfirmDelete(null)
      setNotice(message)
      setRevision(previous => previous + 1)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  function update(name, value) {
    setEditing(previous => ({ ...previous, fields: { ...previous.fields, [name]: value } }))
  }

  return <section className="content artwork-editor">
    <div className="section-heading browse-heading">
      <h1>My Artwork</h1>
      <a className="subtle-button" href="#upload-artwork"><ImagePlus size={16} /> Upload Artwork</a>
    </div>
    <State loading={!collection && !error} error={!collection && error}
      retry={() => { setError(''); setRevision(previous => previous + 1) }}>
      {collection && <>
        <div className="artwork-training">
          <label className="sharing-permission">
            <input type="checkbox" checked={collection.interaction_training} disabled={busy || Boolean(editing)}
              onChange={event => {
                const allowed = event.target.checked
                run(async () => {
                  setCollection(previous => ({ ...previous, interaction_training: allowed }))
                  try {
                    await api.setInteractionTraining(allowed)
                  } catch (failure) {
                    setCollection(previous => ({ ...previous, interaction_training: !allowed }))
                    throw failure
                  }
                }, allowed ? 'Interaction training enabled.' : 'Interaction training disabled.')
              }} />
            Allow my recorded interactions with eligible artwork to be used in model training and evaluation.
          </label>
        </div>
        {notice && <p role="status" className="artwork-suggestions">{notice}</p>}
        {error && <p role="alert" className="error">{error}</p>}
        {editing ? <form onSubmit={event => {
          event.preventDefault()
          run(() => api.editArtwork(editing.id, artworkPayload(editing.fields, sharing, training)), 'Artwork updated.')
        }}>
          <h2 className="artwork-manage-heading">Edit artwork</h2>
          <ArtworkFields fields={editing.fields} update={update} disabled={busy} />
          <label className="sharing-permission"><input type="checkbox" required checked={sharing} disabled={busy}
            onChange={event => setSharing(event.target.checked)} />
            I own this artwork or have permission to publish it under the selected license.
          </label>
          <TrainingCheckbox allowed={training} change={setTraining} disabled={busy} />
          <div className="artwork-actions artwork-publish">
            <button type="submit" className="primary" disabled={busy || !sharing}>Save changes</button>
            <button type="button" className="subtle-button" disabled={busy} onClick={() => { setError(''); setEditing(null) }}>Cancel edit</button>
          </div>
        </form> : <>
          {!collection.artworks.length && <p className="muted">Your published artwork will appear here.</p>}
          <ul className="my-artworks">{collection.artworks.map(artwork => <li key={artwork.id}>
            <Photo src={artwork.url} alt="" />
            <div>
              <h2>{artwork.title}</h2>
              <p className="muted">{artwork.style} · {artwork.embedding_status === 'ready' ? 'CLIP embedding ready' : 'CLIP embedding pending'}</p>
              {confirmDelete === artwork.id ? <div className="artwork-delete">
                <p>Delete this artwork from the gallery and any moodboards that contain it?</p>
                <div className="artwork-actions">
                  <button type="button" className="subtle-button" disabled={busy} onClick={() => run(() => api.deleteArtwork(artwork.id), 'Artwork deleted.')}>Confirm deletion</button>
                  <button type="button" className="subtle-button" disabled={busy} onClick={() => setConfirmDelete(null)}>Cancel</button>
                </div>
              </div> : <div className="artwork-actions">
                <button type="button" className="subtle-button" disabled={busy} onClick={() => open(artwork.id)}>View</button>
                <button type="button" className="subtle-button" disabled={busy} onClick={() => edit(artwork)}>Edit</button>
                <button type="button" className="subtle-button" disabled={busy} onClick={() => setConfirmDelete(artwork.id)}>Delete artwork</button>
              </div>}
            </div>
          </li>)}</ul>
        </>}
      </>}
    </State>
  </section>
}
