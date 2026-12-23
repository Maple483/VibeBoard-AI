import React from 'react'
import { Image } from 'lucide-react'

export default function State({ error, loading, retry, empty, action, actionLabel, children }) {
  if (error) return <div className="state"><p className="error" role="alert">{error}</p>
    <button type="button" className="subtle-button" onClick={retry}>Try again</button></div>
  if (loading) return <div className="state" role="status">Loading…</div>
  if (empty) return <div className="state"><Image size={25} /><h3>{empty[0]}</h3><p>{empty[1]}</p>
    {action && <button type="button" className="primary" onClick={action}>{actionLabel}</button>}</div>
  return children
}
