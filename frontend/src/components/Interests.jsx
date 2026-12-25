import React, { useState } from 'react'
import { Check, ArrowRight, Sparkles } from 'lucide-react'
import { Photo } from './Gallery'

const covers = {
  Fashion: 2466756, Space: 1252890, Nature: 775201, Cyberpunk: 315191,
  'Luxury Interiors': 1571460, 'Cozy Cafés': 302899,
}

export default function Interests({ profile, onSave }) {
  const [selected, setSelected] = useState(profile.selected)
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
    <h1>{profile.onboarded ? 'Your interests' : 'What inspires you?'}</h1>
    <p>Pick the subjects you want to see in your home feed.</p>
    <div className="interest-grid">
      {profile.available.map(category => {
        const active = selected.includes(category)
        return <button type="button" key={category} className={'interest-tile ' + (active ? 'selected' : '')}
          aria-pressed={active} onClick={() => setSelected(active ? selected.filter(item => item !== category) : [...selected, category])}>
          <Photo src={covers[category] ? '/photos/' + covers[category] + '.jpg' : profile.covers?.[category]} alt="" />
          <span className="tile-label">{category}</span>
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
