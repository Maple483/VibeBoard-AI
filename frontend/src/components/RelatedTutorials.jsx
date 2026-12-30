import React, { useId, useState } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { api } from '../services/api'
import useImageResource from '../hooks/useImageResource'
import { Photo } from './Gallery'
import State from './State'

const CONSENT = 'vibeboard-youtube-tutorials-v1'

function TutorialMatches({ imageId, onVideoClick, lookup }) {
  const { value, error, retry } = useImageResource(imageId, lookup)
  const tutorials = value?.tutorials
  const unavailable = value?.youtube_status === 'unavailable'

  return <>
    {tutorials?.length > 0 && <p className="tutorial-source">
      {unavailable ? 'Live search is unavailable. Showing curated videos.'
        : value.source === 'curated' ? 'Curated by VibeBoard' : 'YouTube search results'}
    </p>}
    <State loading={!value} retry={retry}
      error={error || (unavailable && !tutorials?.length ? 'YouTube search is temporarily unavailable.' : '')}
      empty={tutorials?.length === 0 ? ['No tutorials found', 'Try another artwork for more tutorials.'] : null}>
      {tutorials?.length > 0 && <ul className="tutorial-list">{tutorials.map(video =>
        <li key={video.id} className="tutorial-card">
          <div className="tutorial-thumbnail">
            <Photo src={video.thumbnail_url} alt="" eager referrerPolicy="no-referrer" />
          </div>
          <div className="tutorial-copy">
            <h3>{video.title}</h3>
            <p className="tutorial-channel">{video.channel}</p>
            <p className="tutorial-match"><strong>{video.match_type === 'related_technique' ? 'Related technique' : 'VibeBoard match'}</strong> {video.match_explanation}</p>
            <a className="tutorial-link" href={video.url} target="_blank" rel="noreferrer"
              onClick={onVideoClick} onAuxClick={event => { if (event.button === 1) onVideoClick?.() }}>
              <img src="/youtube-icon-red-20.png" width="29" height="21" alt="" />
              Open on YouTube <ArrowUpRight size={13} />
            </a>
          </div>
        </li>)}</ul>}
    </State>
  </>
}

export default function RelatedTutorials({ imageId, onVideoClick, lookup = api.tutorials, heading = 'Related tutorials' }) {
  const headingId = useId()
  const [visible, setVisible] = useState(() => {
    try { return window.localStorage.getItem(CONSENT) === 'yes' }
    catch { return false }
  })

  function changeVisibility(show) {
    try {
      if (show) window.localStorage.setItem(CONSENT, 'yes')
      else window.localStorage.removeItem(CONSENT)
    } catch {
      // The current view still works when storage is unavailable.
    }
    setVisible(show)
  }

  return <section className="related-tutorials" aria-labelledby={headingId}>
    <h2 id={headingId}>{heading}</h2>
    {visible ? <TutorialMatches imageId={imageId} onVideoClick={onVideoClick} lookup={lookup} /> :
      <div className="tutorial-consent">
        <p>By showing tutorials, you agree to the <a href="https://www.youtube.com/t/terms" target="_blank" rel="noreferrer">YouTube Terms of Service</a> and the <a href="/tutorial-privacy.html" target="_blank" rel="noreferrer">tutorial privacy notice</a>.</p>
        <button className="subtle-button" type="button" onClick={() => changeVisibility(true)}>Show tutorials</button>
      </div>}
    {visible && <div className="tutorial-privacy">
      <a href="/tutorial-privacy.html" target="_blank" rel="noreferrer">Tutorial privacy notice</a>
      <button type="button" onClick={() => changeVisibility(false)}>Hide tutorials</button>
    </div>}
  </section>
}
