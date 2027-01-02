import React from 'react'
import { ART_STYLES, galleryHash } from '../discovery'

export default function StyleDiscovery({ children }) {
  return <section className="discovery content" aria-labelledby="discovery-heading">
    <div className="section-heading discovery-heading">
      <h1 id="discovery-heading">Browse by art style</h1>
      <a className="style-all" href={galleryHash()}>All artwork</a>
    </div>
    <nav className="style-tabs" aria-label="Art styles">
      {ART_STYLES.map(({ name }) => <a href={galleryHash(name)} key={name}>{name}</a>)}
    </nav>
    {children}
  </section>
}
