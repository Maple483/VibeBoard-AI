import React from 'react'
import { ArrowUpRight } from 'lucide-react'
import { ALL_STYLES, ART_STYLES, galleryHash } from '../discovery'
import { Photo } from './Gallery'

export default function StyleDiscovery() {
  return <section className="discovery content" aria-labelledby="discovery-heading">
    <div className="section-heading discovery-heading">
      <div>
        <h1 id="discovery-heading">Browse by art style</h1>
        <p>Pick a style or search for a subject across the gallery.</p>
      </div>
      <a className="subtle-button" href="#recommendations">Recommended for you <ArrowUpRight size={15} /></a>
    </div>
    <ul className="style-card-grid">
      {[ALL_STYLES, ...ART_STYLES].map(({ name, slug, cover }) => <li key={slug}>
        <a className="style-card" href={galleryHash(name)} data-style={slug}>
          <div className="style-card-media"><Photo src={'/photos/' + cover} alt="" /></div>
          <div className="style-card-caption"><span>{name || 'All'}</span><ArrowUpRight aria-hidden="true" size={18} /></div>
        </a>
      </li>)}
    </ul>
  </section>
}
