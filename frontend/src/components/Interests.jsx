import React, { useState } from 'react'
import { Check, ArrowRight, BookOpen, Sparkles } from 'lucide-react'
import { Photo } from './Gallery'

import { ART_STYLES } from '../discovery'

export default function Interests({ profile, onSave }) {
  const [selected, setSelected] = useState(() => ART_STYLES.filter(({ name }) => profile.styles.includes(name)).map(({ name }) => name))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  async function submit(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try { await onSave(selected) }
    catch (error) { setError(error.message) }
    finally { setSaving(false) }
  }

  return <form className="interest-page" onSubmit={submit}>
    <div className="welcome-icon"><Sparkles size={23} /></div>
    <h1>{profile.onboarded ? 'Your art style interests' : 'What art styles are you interested in?'}</h1>
    <p>Choose the styles you want to see more often.</p>
    <div className="interest-grid">
      {ART_STYLES.map(({ name, cover }) => {
        const active = selected.includes(name)
        return <button type="button" key={name} className={'interest-tile ' + (active ? 'selected' : '')}
          aria-pressed={active} onClick={() => setSelected(active ? selected.filter(item => item !== name) : [...selected, name])}>
          {cover ? <Photo src={'/photos/' + cover} alt="" /> :
            <span className="interest-placeholder" aria-hidden="true"><BookOpen size={34} /></span>}
          <span className="tile-label">{name}</span>
          <span className="tile-check">{active && <Check size={16} />}</span>
        </button>
      })}
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    <button className="primary" disabled={!selected.length || saving} type="submit">
      {saving ? 'Saving…' : profile.onboarded ? 'Save interests' : 'Build my feed'} <ArrowRight size={17} />
    </button>
  </form>
}
