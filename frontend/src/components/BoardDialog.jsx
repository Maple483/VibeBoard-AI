import React, { useEffect, useRef, useState } from 'react'
import { Check, Plus, X } from 'lucide-react'
import { api } from '../services/api'
import { Photo } from './Gallery'

function BoardChoice({ board, active, busy, onSelect, explanation }) {
  return <button type="button" className="board-choice" aria-pressed={active}
    disabled={busy || board.already_saved} onClick={() => onSelect(board)}>
    <Photo src={board.cover_url} alt="" />
    <span>
      <strong>{board.name}</strong>
      {board.already_saved ? <small>Already saved</small> : explanation && <small>{explanation}</small>}
    </span>
    {active && <Check size={18} aria-hidden="true" />}
  </button>
}

export default function BoardDialog({ dialog, close, completed }) {
  const modal = useRef(null)
  const submission = useRef(false)
  const [picker, setPicker] = useState(null)
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(null)
  const [creating, setCreating] = useState(!dialog.image)
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState(null)
  const imageId = dialog.image?.id

  useEffect(() => { modal.current.showModal() }, [])
  useEffect(() => {
    if (!imageId) return
    const controller = new AbortController()
    async function load() {
      try {
        const result = await api.boardSuggestions(imageId, controller.signal)
        if (!controller.signal.aborted) setPicker(result)
      } catch {
        if (controller.signal.aborted) return
        try {
          const boards = await api.boards(controller.signal)
          if (!controller.signal.aborted) {
            setPicker({ boards, suggested: [] })
            setLoadError('Suggestions are unavailable. You can still choose a moodboard.')
          }
        } catch (failure) {
          if (!controller.signal.aborted) setLoadError(failure.message)
        }
      }
    }
    load()
    return () => controller.abort()
  }, [imageId])

  async function confirm(board) {
    if (submission.current) return
    submission.current = true
    setBusy(true)
    setError('')
    try {
      const target = board || await api.create(name.trim())
      if (imageId) {
        if (creating) setCreated(target)
        await api.save(target.id, imageId)
      }
      completed(target, Boolean(imageId))
    } catch (failure) {
      setError(failure.message)
    } finally {
      submission.current = false
      setBusy(false)
    }
  }

  const filtered = picker?.boards.filter(board => board.name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()))

  return <dialog ref={modal} aria-labelledby="board-dialog-title"
    onCancel={event => { event.preventDefault(); if (!busy) close() }} className="board-dialog">
    <div className="flex items-center justify-between gap-4">
      <h2 id="board-dialog-title">{imageId ? 'Save to moodboard' : 'New moodboard'}</h2>
      <button type="button" aria-label="Close dialog" className="icon-button" disabled={busy} onClick={close}><X size={20} /></button>
    </div>
    {imageId && <p className="muted">{dialog.image.title}</p>}
    {imageId && !creating && <>
      {loadError && <p role="alert" className="error">{loadError}</p>}
      {!picker && !loadError && <p role="status">Loading moodboards…</p>}
      {picker && <>
        <section className="board-section" aria-labelledby="suggested-boards">
          <h3 id="suggested-boards">Suggested moodboards</h3>
          {picker.suggested.length ? <div className="board-choices">{picker.suggested.map(board =>
            <BoardChoice key={board.id} board={board} active={selected?.id === board.id} busy={busy}
              onSelect={setSelected} explanation={board.explanation} />)}</div> :
            <p className="muted">{picker.boards.length ? 'No relevant suggestions for this artwork yet.' : 'Create your first moodboard to start collecting artwork.'}</p>}
        </section>
        <section className="board-section" aria-labelledby="all-boards">
          <h3 id="all-boards">All moodboards</h3>
          <input type="search" aria-label="Search moodboards" placeholder="Search moodboards"
            value={query} onChange={event => setQuery(event.target.value)} />
          {filtered.length ? <div className="board-picker board-choices">{filtered.map(board =>
            <BoardChoice key={board.id} board={board} active={selected?.id === board.id} busy={busy}
              onSelect={setSelected} />)}</div> :
            <p className="muted">{picker.boards.length ? 'No moodboards match your search.' : 'No existing moodboards.'}</p>}
        </section>
      </>}
      <div className="board-dialog-actions">
        <button type="button" className="subtle-button" disabled={busy} onClick={() => { setError(''); setCreating(true) }}>
          <Plus size={16} /> Create new moodboard
        </button>
        <button type="button" className="primary" disabled={!selected || busy} onClick={() => confirm(selected)}>
          {busy ? 'Saving…' : 'Save to selected moodboard'}
        </button>
      </div>
      {selected && <p className="muted" role="status">Selected board: {selected.name}</p>}
    </>}
    {creating && <form onSubmit={event => { event.preventDefault(); confirm(created) }}>
      <label htmlFor="board-name">Moodboard name</label>
      <input id="board-name" value={name} onChange={event => { setName(event.target.value); setCreated(null) }}
        maxLength={80} placeholder="e.g. Weekend inspiration" required />
      <div className="board-dialog-actions">
        {imageId && <button type="button" className="subtle-button" disabled={busy}
          onClick={() => { setCreating(false); setError('') }}>Back to moodboards</button>}
        <button className="primary" disabled={!name.trim() || busy} type="submit"><Plus size={16} />
          {busy ? 'Working…' : created ? 'Retry save' : imageId ? 'Create and save' : 'Create moodboard'}
        </button>
      </div>
    </form>}
    {error && <p role="alert" className="error">{error}</p>}
  </dialog>
}
