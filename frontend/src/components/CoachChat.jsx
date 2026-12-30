import React, { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Send, Sparkles } from 'lucide-react'
import RelatedTutorials from './RelatedTutorials'
import { api } from '../services/api'
import { coachRequest } from '../coachRequest'

export const COACH_STYLES = ['Sketching', 'Line Art', 'Architectural Drawing']

const examples = {
  Sketching: 'Which pencil grades could I use to shade this region?',
  'Line Art': 'How can I use hatching to shade this region?',
  'Architectural Drawing': 'How do I draw this perspective?',
}

const statusText = {
  disabled: 'Local technique guidance',
  quota: 'The vision provider reached its quota. Showing local technique guidance.',
  unavailable: 'Vision generation is temporarily unavailable. Showing local technique guidance.',
  insufficient: 'Local technique guidance',
}

function Sources({ citations, references }) {
  const cited = new Set(citations.map(item => item.id))
  if (!references.length) return null
  return <div className="coach-sources">
    <h3>Technique sources</h3>
    {references.map(source => <div className="coach-source" key={source.id}>
      <a href={source.source_url} target="_blank" rel="noreferrer">
        {source.title} <ArrowUpRight size={13} aria-hidden="true" />
      </a>
      <small>{source.attribution} · <a href={source.license_url} target="_blank" rel="noreferrer">{source.license}</a></small>
      <small>{source.technique}{cited.has(source.id) ? ' · Cited above' : ''}</small>
    </div>)}
  </div>
}

function Answer({ result }) {
  const status = statusText[result.generation_status]
  return <div className="coach-answer">
    <p className="coach-message-label"><Sparkles size={14} aria-hidden="true" /> Art Coach</p>
    {status && (result.references.length > 0 || result.generation_status === 'quota') &&
      <p className="muted">{status}</p>}
    <p>{result.explanation}</p>
    {result.generation_status === 'measured' && <ul className="coach-palette" aria-label="Sampled colours">
      {result.analysis.palette.map(item => <li key={item.hex}>
        <span style={{ backgroundColor: item.hex }} aria-hidden="true" /> {item.hex} · {item.percentage}%
      </li>)}
    </ul>}
    {result.materials.length > 0 && <div><h3>Suggested materials</h3><ul className="coach-materials">
      {result.materials.map((item, index) => <li key={index}>{item}</li>)}
    </ul></div>}
    {result.steps.length > 0 && <div><h3>Technique</h3><ol className="coach-steps">
      {result.steps.map((step, index) => <li key={index}>{step}</li>)}
    </ol></div>}
    <p className="muted">{result.material_note}</p>
    <Sources citations={result.citations} references={result.references} />
  </div>
}

export default function CoachChat({ image, region, close, onVideoClick }) {
  const style = image.styles.find(value => COACH_STYLES.includes(value))
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState([])
  const [pending, setPending] = useState('')
  const [error, setError] = useState('')
  const request = useRef(null)
  const transcript = useRef(null)
  const heading = useRef(null)
  const input = useRef(null)
  const lastTurn = turns.at(-1)
  const findTutorials = useCallback((id, signal) => api.coachTutorials(image.id, lastTurn.body, signal),
    [image.id, lastTurn])

  useEffect(() => {
    heading.current.focus({ preventScroll: true })
    return () => request.current?.abort()
  }, [])

  useEffect(() => {
    if (transcript.current && pending) transcript.current.scrollTop = transcript.current.scrollHeight
  }, [pending])

  function clear() {
    request.current?.abort()
    request.current = null
    setPending('')
    setTurns([])
    setQuestion('')
    setError('')
    input.current.focus()
  }

  async function ask(event) {
    event.preventDefault()
    const text = question.trim()
    if (!text || !region || request.current) return
    const controller = new AbortController()
    const body = coachRequest(text, region, turns)
    request.current = controller
    setPending(text)
    setError('')
    try {
      const result = await api.askCoach(image.id, body, controller.signal)
      if (!controller.signal.aborted) {
        setTurns(previous => [...previous, { body, result }])
        setQuestion('')
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message)
    } finally {
      if (request.current === controller) {
        request.current = null
        setPending('')
      }
    }
  }

  return <section className="coach-panel" aria-labelledby="coach-heading">
    <div className="coach-header">
      <h2 id="coach-heading" tabIndex={-1} ref={heading}><Sparkles size={18} aria-hidden="true" /> AI Coach</h2>
      <button type="button" className="subtle-button" onClick={close}>Close coach</button>
    </div>
    <div ref={transcript} className="coach-transcript" role="log" aria-label="Coach conversation">
      {!turns.length && !pending && <div className="coach-start">
        <p>Adjust the box on the artwork, then ask about the selected region.</p>
        <button type="button" className="subtle-button" onClick={() => {
          setQuestion(examples[style])
          input.current.focus()
        }}>{examples[style]}</button>
      </div>}
      {turns.map((turn, index) => <div className="coach-turn" key={index}>
        <p className="coach-question">{turn.body.question}</p>
        <Answer result={turn.result} />
      </div>)}
      {pending && <div className="coach-turn">
        <p className="coach-question">{pending}</p>
        <p className="muted" role="status">Reviewing the selected region…</p>
      </div>}
    </div>
    <form className="coach-compose" onSubmit={ask}>
      <label htmlFor="coach-question">Ask about this region</label>
      <textarea id="coach-question" ref={input} value={question} maxLength={450} rows={2}
        onChange={event => setQuestion(event.target.value)} required disabled={Boolean(pending)} />
      <p className="muted">If a vision provider is configured, the selected crop and question may be sent to it.</p>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="coach-actions">
        <button type="submit" className="primary" disabled={!region || !question.trim() || Boolean(pending)}>
          <Send size={15} aria-hidden="true" /> Send question
        </button>
        {(turns.length > 0 || pending) && <button type="button" className="subtle-button" onClick={clear}>
          Clear conversation
        </button>}
      </div>
    </form>
    {lastTurn?.result.references.length > 0 &&
      <RelatedTutorials imageId={lastTurn} lookup={findTutorials} onVideoClick={onVideoClick}
        heading="Related tutorials for this question" />}
  </section>
}
