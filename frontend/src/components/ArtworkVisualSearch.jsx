import React, { useCallback, useState } from 'react'
import { Crop, Images } from 'lucide-react'
import { api } from '../services/api'
import useImageResource from '../hooks/useImageResource'
import CropSelector from './CropSelector'
import State from './State'
import VisualResults from './VisualResults'

export default function ArtworkVisualSearch({ image, open, onInteraction, paused }) {
  const [cropping, setCropping] = useState(false)
  const [region, setRegion] = useState(null)
  const load = useCallback((id, signal) => region ? api.visualRegion(id, region, signal) : api.visualArtwork(id, signal), [region])
  const search = useImageResource(image.id, load)
  const loading = !search.value && !search.error

  function submit(selection) {
    search.retry()
    setRegion({ ...selection })
  }

  function entireArtwork() {
    setCropping(false)
    if (region) search.retry()
    setRegion(null)
  }

  return <section className="detail-similar" aria-labelledby="similar-heading">
    <h2 id="similar-heading">Visually similar images</h2>
    <div className="visual-actions">
      <button className="subtle-button" type="button" aria-pressed={!cropping} onClick={entireArtwork}>
        <Images size={16} /> Full artwork
      </button>
      <button className="subtle-button" type="button" aria-pressed={cropping} onClick={() => setCropping(true)}>
        <Crop size={16} /> Select a region
      </button>
    </div>
    {cropping && <CropSelector image={image} busy={Boolean(region && loading)} submit={submit} />}
    <State loading={loading} error={search.error} retry={search.retry}>
      {search.value && <VisualResults result={search.value} open={open} onInteraction={onInteraction} paused={paused} />}
    </State>
  </section>
}
