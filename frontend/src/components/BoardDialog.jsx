import React, { useEffect, useRef, useState } from 'react'
import { ArrowRight, Folder, Plus, X } from 'lucide-react'
import { api } from '../services/api'

export default function BoardDialog({ dialog, close, completed }) {
  const modal = useRef(null)
  const [boards, setBoards] = useState(null)
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState(null)

  useEffect(() => { modal.current.showModal() }, [])
  useEffect(() => {
    if (!dialog.image) return
    let active = true
    api.boards().then(items => { if (active) setBoards(items) })
      .catch(error => { if (active) setLoadError(error.message) })
    return () => { active = false }
  }, [dialog.image])

  async function run(board) {
    setBusy(true)
    setError('')
    try {
      const target = board || await api.create(name.trim())
      if (dialog.image) {
        setCreated(target)
        await api.save(target.id, dialog.image.id)
      }
      completed(target, Boolean(dialog.image))
    } catch (error) {
      setError(error.message)
    } finally {
      setBusy(false)
    }
  }

  return <dialog ref={modal} aria-labelledby="board-dialog-title" onCancel={event => { event.preventDefault(); if (!busy) close() }} className="board-dialog">
    <div className="flex items-center justify-between gap-4">
      <h2 id="board-dialog-title">{dialog.image ? 'Save to moodboard' : 'New moodboard'}</h2>
      <button type="button" aria-label="Close dialog" className="icon-button" disabled={busy} onClick={close}><X size={20} /></button>
    </div>
    {dialog.image && <>
      <p className="muted">{dialog.image.title}</p>
      {loadError ? <p role="alert" className="error">{loadError}</p> : !boards ? <p role="status">Loading moodboards…</p> :
        <div className="board-picker">{boards.map(board => <button type="button" disabled={busy} key={board.id} onClick={() => run(board)}>
          <Folder size={18} /> <span>{board.name}</span> <ArrowRight size={16} />
        </button>)}</div>}
    </>}
    <form onSubmit={event => { event.preventDefault(); run(created) }}>
      <label htmlFor="board-name">{dialog.image ? 'Or create a new moodboard' : 'Moodboard name'}</label>
      <input id="board-name" value={name} onChange={event => { setName(event.target.value); setCreated(null) }}
        maxLength={80} placeholder="e.g. Weekend inspiration" required />
      {error && <p role="alert" className="error">{error}</p>}
      <button className="primary" disabled={!name.trim() || busy} type="submit"><Plus size={17} />
        {busy ? 'Working…' : created ? 'Retry save' : dialog.image ? 'Create and save' : 'Create moodboard'}
      </button>
    </form>
  </dialog>
}
