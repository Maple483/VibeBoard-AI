import React, { useRef } from 'react'
import { ART_STYLES } from '../discovery'

const styles = ['', ...ART_STYLES.map(item => item.name)]

function visibleStyles(style) {
  return styles.includes(style) ? styles : [...styles, style]
}

export function styleTabId(style) {
  return 'explore-style-tab-' + visibleStyles(style).indexOf(style)
}

export default function StyleTabs({ style, select }) {
  const tabs = useRef(null)
  const options = visibleStyles(style)

  function handleKey(event, index) {
    const last = options.length - 1
    const destinations = { ArrowLeft: index ? index - 1 : last, ArrowRight: index === last ? 0 : index + 1,
      Home: 0, End: last }
    const next = destinations[event.key]
    if (next === undefined) return
    event.preventDefault()
    select(options[next])
    tabs.current.children[next].focus()
  }

  return <div className="style-tabs" role="tablist" aria-label="Art styles" ref={tabs}>
    {options.map((name, index) => <button type="button" role="tab" key={name}
      id={styleTabId(name)} aria-controls="explore-style-results"
      aria-selected={name === style} tabIndex={name === style ? 0 : -1}
      onKeyDown={event => handleKey(event, index)} onClick={() => select(name)}>
      {name || 'All'}
    </button>)}
  </div>
}
