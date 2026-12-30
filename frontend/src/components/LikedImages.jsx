import React from 'react'
import { Gallery } from './Gallery'
import State from './State'

export default function LikedImages({ collection, error, actionError, retry, browse, ...actions }) {
  return <div className="content board-content">
    <div className="section-heading"><h1>Liked Images</h1></div>
    {actionError && <p role="alert" className="error">{actionError}</p>}
    <State error={error} loading={!collection} retry={retry}
      empty={collection?.length === 0 ? ['No liked images yet', 'Tap the heart on artwork you want to find here again.'] : null}
      action={browse} actionLabel="Browse artwork">
      {collection && <Gallery images={collection} {...actions} />}
    </State>
  </div>
}
