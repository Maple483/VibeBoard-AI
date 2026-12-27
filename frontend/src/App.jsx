import React, { useCallback, useEffect, useRef, useState } from 'react'
import {
  ArrowDownRight, ArrowLeft, ArrowUpRight, Bookmark, ChevronRight, Compass,
  Grid2X2, Heart, House, Plus, Search, SlidersHorizontal, Sparkles, X,
} from 'lucide-react'
import { Gallery, Photo } from './components/Gallery'
import Interests from './components/Interests'
import BoardDialog from './components/BoardDialog'
import ImageDetail from './components/ImageDetail'
import State from './components/State'
import StyleTabs, { styleTabId } from './components/StyleTabs'
import { api } from './services/api'

const navigation = [
  { id: 'home', text: 'Home', Icon: House },
  { id: 'explore', text: 'Explore', Icon: Compass },
  { id: 'likes', text: 'Liked images', Icon: Heart },
  { id: 'moodboards', text: 'Moodboards', Icon: Bookmark },
  { id: 'interests', text: 'Interests', Icon: SlidersHorizontal },
]

function readPage() {
  const hash = window.location.hash.slice(1)
  return /^moodboards\/\d+$/.test(hash) || navigation.some(item => item.id === hash) ? hash : 'home'
}

function Brand() {
  return <div className="brand">
    <span className="brand-icon"><Grid2X2 size={20} strokeWidth={2.5} /></span>
    <span>VibeBoard<span className="brand-ai">AI</span></span>
  </div>
}

function App() {
  const [page, setPage] = useState(readPage)
  const [profile, setProfile] = useState(null)
  const [startupError, setStartupError] = useState('')
  const [startupAttempt, setStartupAttempt] = useState(0)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [style, setStyle] = useState('')
  const [dialog, setDialog] = useState(null)
  const [imageId, setImageId] = useState(null)
  const [revision, setRevision] = useState(0)
  const [recommendationRevision, setRecommendationRevision] = useState(0)
  const openDetail = useRef(null)
  const refreshOnClose = useRef(false)
  const [notice, setNotice] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(null)
  const [resource, setResource] = useState({ key: '', value: null, error: '' })
  const section = page.split('/')[0]
  const boardId = page.split('/')[1]
  const isGallery = section === 'home' || section === 'explore'
  const isLikes = section === 'likes'
  const isImageList = isGallery || isLikes
  const searching = Boolean(query.trim())
  const recommending = section === 'home' && !searching
  const listingRevision = recommending ? recommendationRevision : revision
  const categoryList = profile?.available
  const activeStyle = section === 'explore' ? style : ''
  const resourceKey = JSON.stringify([page, query, category, activeStyle, profile?.selected])
  const current = resource.key === resourceKey ? resource : { value: null, error: '' }
  const learned = recommending && current.value?.find(image => image.recommendation_mode === 'learned')

  useEffect(() => {
    let active = true
    api.interests().then(result => { if (active) setProfile(result) })
      .catch(error => { if (active) setStartupError(error.message) })
    return () => { active = false }
  }, [startupAttempt])

  useEffect(() => {
    const sync = () => {
      setPage(readPage())
      openDetail.current = null
      refreshOnClose.current = false
      setImageId(null)
      setCategory('')
      setQuery('')
      setActionError('')
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])

  useEffect(() => {
    if (!profile?.onboarded || section === 'interests') return
    const controller = new AbortController()
    const load = async () => {
      try {
        let value
        if (recommending) value = await api.recommendations(category, controller.signal)
        else if (isGallery) value = await api.images({ q: query, category, style: activeStyle }, controller.signal)
        else if (isLikes) value = await api.likes(controller.signal)
        else value = boardId ? await api.board(boardId, controller.signal) : await api.boards()
        if (!controller.signal.aborted) setResource({ key: resourceKey, value, error: '' })
      } catch (error) {
        if (!controller.signal.aborted) setResource({ key: resourceKey, value: null, error: error.message })
      }
    }
    const timeout = setTimeout(load, searching ? 180 : 0)
    return () => { clearTimeout(timeout); controller.abort() }
  }, [resourceKey, listingRevision, recommending, isGallery, isLikes, profile, section, query, category, activeStyle, searching, boardId])

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 3500)
    return () => clearTimeout(timer)
  }, [notice])

  function changePage(id) {
    if (page === id) {
      setCategory('')
      setQuery('')
      window.scrollTo(0, 0)
    } else window.location.hash = id
  }

  const refreshRecommendations = useCallback(() => {
    if (openDetail.current !== null) refreshOnClose.current = true
    else setRecommendationRevision(value => value + 1)
  }, [])

  const trackInteraction = useCallback(async (id, kind) => {
    try {
      await api.interaction({ image_id: id, kind, event_id: window.crypto.randomUUID() })
    } catch {
      return false
    }
    if (kind !== 'impression') refreshRecommendations()
    return true
  }, [refreshRecommendations])

  function reload() {
    setResource({ key: '', value: null, error: '' })
    if (recommending) setRecommendationRevision(value => value + 1)
    else setRevision(value => value + 1)
  }

  async function saveInterests(selected) {
    const updated = await api.updateInterests(selected)
    setProfile(updated)
    changePage('home')
  }

  async function updateImage(image, remove = false) {
    if (busy !== null) return
    setBusy(image.id)
    setActionError('')
    try {
      if (remove) {
        await api.remove(boardId, image.id)
        setNotice('Removed from moodboard')
      } else await api.like(image.id, image.liked)
      setResource(previous => {
        if (previous.key !== resourceKey || !previous.value) return previous
        const images = isImageList ? previous.value : previous.value.images
        const updated = remove || (isLikes && image.liked) ? images.filter(item => item.id !== image.id)
          : images.map(item => item.id === image.id ? { ...item, liked: !image.liked } : item)
        return { ...previous, value: isImageList ? updated : { ...previous.value, images: updated } }
      })
      setRevision(value => value + 1)
      if (!remove) refreshRecommendations()
      return remove ? undefined : !image.liked
    } catch (error) { setActionError(error.message) }
    finally { setBusy(null) }
  }

  function openImage(id, fromSimilar = false) {
    if (openDetail.current === id) return
    openDetail.current = id
    setActionError('')
    setImageId(id)
    if (id === null) {
      if (refreshOnClose.current) refreshRecommendations()
      refreshOnClose.current = false
      return
    }
    if (fromSimilar) trackInteraction(id, 'similar_click')
  }

  function completed(board, saved) {
    setDialog(null)
    setNotice(saved ? 'Saved to ' + board.name : 'Moodboard created')
    if (saved) refreshRecommendations()
    else changePage('moodboards/' + board.id)
  }

  if (!profile || !profile.onboarded) return <div className="welcome">
    <Brand />
    {profile ? <Interests profile={profile} onSave={saveInterests} /> :
      <div className="welcome-status">{startupError ? <State error={startupError} retry={() => {
        setStartupError(''); setStartupAttempt(attempt => attempt + 1)
      }} /> : <p role="status">Loading VibeBoard…</p>}</div>}
  </div>

  const emptyMessage = activeStyle ? 'Try another subject or choose All to search every style.'
    : searching ? 'Try a different subject, title, or tag.' : 'Try another category.'
  return <div className="app-shell">
    <aside className="sidebar">
      <a href="#home" className="brand-link" aria-label="VibeBoard AI home"><Brand /></a>
      <nav aria-label="Main navigation">
        {navigation.map(({ id, text, Icon }) => <a key={id} href={'#' + id}
          aria-current={section === id ? 'page' : undefined} onClick={event => { event.preventDefault(); changePage(id) }}>
          <Icon size={19} strokeWidth={1.8} /><span>{text}</span>
        </a>)}
      </nav>
      <div className="sidebar-bottom">
        <div className="profile"><span className="avatar">D</span><span><strong>Demo user</strong><small>Personal workspace</small></span></div>
      </div>
    </aside>
    <main className="workspace">
      <header className="topbar">
        <div className="breadcrumb"><span>Workspace</span><ChevronRight size={14} />
          <strong>{navigation.find(item => item.id === section)?.text}</strong></div>
        {isGallery && <div className="search">
          <Search size={18} />
          <input type="search" value={query} maxLength={120} aria-label="Search images"
            placeholder="Search by subject, title, or tag…" onChange={event => { setQuery(event.target.value); setCategory('') }} />
          {query && <button type="button" className="icon-button" aria-label="Clear search" onClick={() => setQuery('')}><X size={16} /></button>}
        </div>}
        <button type="button" className="top-create" onClick={() => setDialog({})}><Plus size={18} /><span>New board</span></button>
      </header>

      {isGallery && <div className="content">
        {!searching && <section className="hero">
          <Photo src="/photos/167698.jpg" alt="" eager />
          <div className="hero-copy">
            <span className="hero-kicker"><Sparkles size={14} /> {section === 'home' ? 'YOUR DAILY DISCOVERY' : 'THE FULL GALLERY'}</span>
            <h1>{section === 'home' ? <>Find your<br />next vibe.</> : <>Follow your<br />curiosity.</>}</h1>
            <p>{section === 'home' ? 'A visual feed shaped by what you love.' : 'Explore every category in the collection.'}</p>
          </div>
          <button type="button" className="hero-action" onClick={() => changePage(section === 'home' ? 'explore' : 'home')}>
            {section === 'home' ? 'Explore all' : 'Back to home'} <ArrowUpRight size={17} />
          </button>
        </section>}
        <div className="section-heading">
          <div><h2>{searching ? 'Search results' : section === 'home' ? 'Recommended for you' : 'Explore the gallery'}</h2>
            <p>{searching ? 'Results for “' + query.trim() + '”' : section === 'home' ? 'Shaped by your interests and what you explore.' : 'Find something worth saving.'}</p>
            {recommending && current.value?.length > 0 && <span className="feed-mode" role="status">
              {learned ? 'Learned recommendations' : 'Adaptive baseline'}
              {learned?.recommendation_training_source === 'simulated' && ' · Demo model'}
            </span>}
          </div>
          {!searching && section === 'home' && <button className="subtle-button" type="button" onClick={() => changePage('interests')}>
            <SlidersHorizontal size={16} /> Edit interests
          </button>}
        </div>
        {section === 'explore' && <StyleTabs style={activeStyle} select={setStyle} />}
        <div className="filters" aria-label="Filter by category">
          {['', ...categoryList].map(item => <button key={item} className={category === item ? 'active' : ''} aria-pressed={category === item}
            type="button" onClick={() => setCategory(item)}>{item || 'All categories'}</button>)}
        </div>
        {actionError && <p role="alert" className="error">{actionError}</p>}
        <div id={section === 'explore' ? 'explore-style-results' : undefined}
          role={section === 'explore' ? 'tabpanel' : undefined}
          aria-labelledby={section === 'explore' ? styleTabId(activeStyle) : undefined}>
          <State error={current.error} loading={!current.value} retry={reload}
            empty={current.value?.length === 0 ? ['No images found', emptyMessage] : null}>
            {current.value && <Gallery images={current.value} onLike={updateImage}
              onSave={image => setDialog({ image })} onOpen={openImage} busy={busy}
              onImpression={trackInteraction} impressionsPaused={imageId !== null || dialog !== null} />}
          </State>
        </div>
      </div>}

      {isLikes && <div className="content board-content">
        <div className="section-heading"><h1>Liked images</h1></div>
        {actionError && <p role="alert" className="error">{actionError}</p>}
        <State error={current.error} loading={!current.value} retry={reload}
          empty={current.value?.length === 0 ? ['No liked images yet', 'Tap the heart on an artwork to find it here.'] : null}
          action={() => changePage('explore')} actionLabel="Explore images">
          {current.value && <Gallery images={current.value} onLike={updateImage}
            onSave={image => setDialog({ image })} onOpen={openImage} busy={busy}
            onImpression={trackInteraction} impressionsPaused={imageId !== null || dialog !== null} />}
        </State>
      </div>}

      {section === 'moodboards' && <div className="content board-content">
        {boardId && <button type="button" className="subtle-button back" onClick={() => changePage('moodboards')}>
          <ArrowLeft size={17} /> All moodboards
        </button>}
        <div className="section-heading">
          <div><h1>{boardId ? current.value?.name || 'Moodboard' : 'Your moodboards'}</h1>
            <p>{boardId ? 'Gather ideas you want to come back to.' : 'Keep your favorite finds together.'}</p></div>
        </div>
        {actionError && <p role="alert" className="error">{actionError}</p>}
        <State error={current.error} loading={!current.value} retry={reload}
          empty={(boardId ? current.value?.images.length === 0 : current.value?.length === 0)
            ? boardId ? ['This moodboard is empty', 'Explore the feed and save an image to get started.']
              : ['No moodboards yet', 'Create a moodboard to start collecting images.'] : null}
          action={boardId ? () => changePage('explore') : () => setDialog({})}
          actionLabel={boardId ? 'Explore images' : 'New moodboard'}>
          {boardId && current.value && <Gallery images={current.value.images} onLike={updateImage}
            onRemove={image => updateImage(image, true)} onOpen={openImage} busy={busy}
            onImpression={trackInteraction} impressionsPaused={imageId !== null || dialog !== null} />}
          {!boardId && current.value && <div className="boards-grid">{current.value.map(board =>
            <a className="board-card" href={'#moodboards/' + board.id} key={board.id}>
              <Photo src={board.cover_url} alt="" />
              <div><h2>{board.name}</h2><p>{board.image_count} {board.image_count === 1 ? 'image' : 'images'}</p></div>
              <ArrowDownRight size={20} />
            </a>)}</div>}
        </State>
      </div>}

      {section === 'interests' && <Interests profile={profile} onSave={saveInterests} />}
    </main>
    {imageId !== null && <ImageDetail imageId={imageId} open={id => openImage(id, true)} close={() => openImage(null)}
      onInteraction={trackInteraction} impressionsPaused={dialog !== null}
      onLike={updateImage} onSave={image => setDialog({ image })} busy={busy} actionError={actionError}
      revision={revision} notice={notice} />}
    {dialog && <BoardDialog dialog={dialog} close={() => setDialog(null)} completed={completed} />}
    {notice && imageId === null && <div className="toast" role="status"><Heart size={17} />{notice}</div>}
  </div>
}

export default App
