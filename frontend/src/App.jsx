import React, { useCallback, useEffect, useRef, useState } from 'react'
import {
  ArrowDownRight, ArrowLeft, Bookmark, ChevronRight, Images,
  Grid2X2, Heart, House, Plus, Search, SlidersHorizontal, Upload, X,
} from 'lucide-react'
import { Gallery, Photo } from './components/Gallery'
import Interests from './components/Interests'
import BoardDialog from './components/BoardDialog'
import ImageDetail from './components/ImageDetail'
import State from './components/State'
import StyleTabs, { styleTabId } from './components/StyleTabs'
import GalleryFeed from './components/GalleryFeed'
import MyArtwork from './components/MyArtwork'
import UploadArtwork from './components/UploadArtwork'
import StyleDiscovery from './components/StyleDiscovery'
import { GALLERY_STYLES, galleryHash } from './discovery'
import { api } from './services/api'

const navigation = [
  { id: 'home', text: 'Home', Icon: House },
  { id: 'likes', text: 'Liked images', Icon: Heart },
  { id: 'moodboards', text: 'Moodboards', Icon: Bookmark },
  { id: 'my-artwork', text: 'My Artwork', Icon: Images },
  { id: 'interests', text: 'Interests', Icon: SlidersHorizontal },
]

function readPage() {
  const [path, search] = window.location.hash.slice(1).split('?', 2)
  const [section, boardId] = path.split('/')
  if (section === 'gallery' || path === 'explore') {
    const params = new URLSearchParams(search)
    const style = GALLERY_STYLES.find(item => item.slug === (section === 'gallery' ? boardId : params.get('style')))?.name ?? ''
    return { section: 'gallery', style, query: (params.get('q') ?? '').trim().slice(0, 120) }
  }
  if (/^moodboards\/\d+$/.test(path)) return { section, boardId }
  if (path === 'upload-artwork' || path === 'recommendations' || navigation.some(item => item.id === path)) return { section }
  return { section: 'home' }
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
  const [searchInput, setSearchInput] = useState(page.query ?? '')
  const [dialog, setDialog] = useState(null)
  const [imageId, setImageId] = useState(null)
  const [revision, setRevision] = useState(0)
  const [recommendationRevision, setRecommendationRevision] = useState(0)
  const openDetail = useRef(null)
  const refreshOnClose = useRef(false)
  const [notice, setNotice] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(null)
  const [likeChanges, setLikeChanges] = useState({})
  const [resource, setResource] = useState({ key: '', value: null, error: '' })
  const { section, boardId, query = '', style = '' } = page
  const isHome = section === 'home'
  const browsing = section === 'gallery'
  const recommending = section === 'recommendations'
  const isGallery = browsing || recommending
  const isLikes = section === 'likes'
  const isImageList = isGallery || isLikes
  const listingRevision = recommending ? revision + recommendationRevision : revision
  const resourceKey = JSON.stringify([section, boardId, query, style, profile?.styles])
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
      const next = readPage()
      if (/^#explore(?:\?|$)/.test(window.location.hash)) {
        window.history.replaceState(null, "", galleryHash(next.style, next.query))
      }
      setPage(next)
      setLikeChanges({})
      setSearchInput(next.query ?? '')
      openDetail.current = null
      refreshOnClose.current = false
      setImageId(null)
      setActionError('')
      window.scrollTo(0, 0)
    }
    if (/^#explore(?:\?|$)/.test(window.location.hash)) sync()
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])

  useEffect(() => {
    if (!profile?.onboarded || isHome || browsing || section === 'interests' || section === 'upload-artwork' || section === 'my-artwork') return
    const controller = new AbortController()
    const load = async () => {
      try {
        let value
        if (recommending) value = await api.recommendations(controller.signal)
        else if (isLikes) value = await api.likes(controller.signal)
        else value = boardId ? await api.board(boardId, controller.signal) : await api.boards()
        if (!controller.signal.aborted) setResource({ key: resourceKey, value, error: '' })
      } catch (error) {
        if (!controller.signal.aborted) setResource({ key: resourceKey, value: null, error: error.message })
      }
    }
    load()
    return () => controller.abort()
  }, [resourceKey, listingRevision, recommending, browsing, isLikes, isHome, profile, section, query, style, boardId])

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 3500)
    return () => clearTimeout(timer)
  }, [notice])

  function changePage(id) {
    const hash = '#' + id
    if (window.location.hash === hash) window.scrollTo(0, 0)
    else window.location.hash = hash
  }

  function search(event) {
    event.preventDefault()
    if (searchInput.trim() || browsing) window.location.hash = galleryHash(style, searchInput)
  }

  function clearSearch() {
    setSearchInput('')
    if (browsing && query) window.location.hash = galleryHash(style)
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
    window.location.hash = galleryHash()
  }

  async function updateImage(image, remove = false) {
    if (busy !== null) return
    setBusy(image.id)
    setActionError('')
    let like
    try {
      if (remove) {
        await api.remove(boardId, image.id)
        setNotice('Removed from moodboard')
      } else {
        like = await api.like(image.id, image.liked)
        setLikeChanges(previous => ({ ...previous, [image.id]: like }))
      }
      setResource(previous => {
        if (previous.key !== resourceKey || !previous.value) return previous
        const images = isImageList ? previous.value : previous.value.images
        const updated = remove || (isLikes && !like?.liked) ? images.filter(item => item.id !== image.id)
          : images.map(item => item.id === image.id ? { ...item, ...like } : item)
        return { ...previous, value: isImageList ? updated : { ...previous.value, images: updated } }
      })
      setRevision(value => value + 1)
      if (!remove) refreshRecommendations()
      return like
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

  const emptyMessage = style ? 'Try another subject or choose All to search every style.'
    : query ? 'Try a different subject, title, or tag.' : 'Try another art style.'
  const pageLabel = section === 'upload-artwork' ? 'Upload' : browsing ? 'Gallery' : recommending ? 'Recommended' : navigation.find(item => item.id === section)?.text
  const searchForm = <form className="search" role="search" onSubmit={search}>
          <input type="search" value={searchInput} maxLength={120} aria-label="Search subjects"
            placeholder={style ? 'Search in ' + style + '…' : 'Search by subject…'}
            onChange={event => setSearchInput(event.target.value)} />
          {searchInput && <button type="button" className="icon-button" aria-label="Clear search" onClick={clearSearch}><X size={16} /></button>}
          <button type="submit" className="icon-button search-submit" aria-label="Search"><Search size={18} /></button>
        </form>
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
        <div className="profile"><span className="avatar">{profile.profile_name?.[0] || "D"}</span><span><strong>{profile.profile_name || "Demo"}</strong><small>Personal workspace</small></span></div>
      </div>
    </aside>
    <main className="workspace">
      <header className="topbar">
        <div className="breadcrumb"><span>Workspace</span><ChevronRight size={14} />
          <strong>{pageLabel}</strong></div>
        {(isHome || recommending) && searchForm}
        <a className="subtle-button upload-nav" href="#upload-artwork"><Upload size={16} /> Upload Artwork</a>
        <button type="button" className="top-create" onClick={() => setDialog({})}><Plus size={18} /><span>New board</span></button>
      </header>

      {isHome && <StyleDiscovery />}
      {section === "upload-artwork" && <UploadArtwork open={openImage} />}
      {section === "my-artwork" && <MyArtwork open={openImage} />}

      {isGallery && <div className="content">
        <div className="section-heading browse-heading">
          <div>
            <h1>{recommending ? 'Recommended for you' : style || (query ? 'Search results' : 'All artwork')}</h1>
            {query && <p>Results for “{query}”{style && ' in ' + style}</p>}
            {recommending && current.value?.length > 0 && <span className="feed-mode" role="status">
              {learned ? 'Learned recommendations' : 'Adaptive baseline'}
              {learned?.recommendation_training_source === 'simulated' && ' · Demo model'}
            </span>}
          </div>
          {recommending && <a className="subtle-button" href="#interests">
            <SlidersHorizontal size={16} /> Edit interests
          </a>}
        </div>
        {browsing && <div className="gallery-search">{searchForm}</div>}
        {browsing && <StyleTabs style={style} select={selected => { window.location.hash = galleryHash(selected, query) }} />}
        {actionError && <p role="alert" className="error">{actionError}</p>}
        <div id={browsing ? 'gallery-style-results' : undefined}
          role={browsing ? 'tabpanel' : undefined} aria-labelledby={browsing ? styleTabId(style) : undefined}>
          {browsing ? <GalleryFeed key={JSON.stringify([style, query, profile.styles])} style={style} query={query}
            emptyMessage={emptyMessage} likeChanges={likeChanges} onLike={updateImage}
            onSave={image => setDialog({ image })} onOpen={openImage} busy={busy}
            onImpression={trackInteraction} impressionsPaused={imageId !== null || dialog !== null} /> :
          <State error={current.error} loading={!current.value} retry={reload}
            empty={current.value?.length === 0 ? ['No images found', emptyMessage] : null}>
            {current.value && <Gallery images={current.value} onLike={updateImage}
              onSave={image => setDialog({ image })} onOpen={openImage} busy={busy}
              onImpression={trackInteraction} impressionsPaused={imageId !== null || dialog !== null} />}
          </State>}
        </div>
      </div>}

      {isLikes && <div className="content board-content">
        <div className="section-heading"><h1>Liked images</h1></div>
        {actionError && <p role="alert" className="error">{actionError}</p>}
        <State error={current.error} loading={!current.value} retry={reload}
          empty={current.value?.length === 0 ? ['No liked images yet', 'Tap the heart on an artwork to find it here.'] : null}
          action={() => changePage('gallery')} actionLabel="Browse artwork">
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
            ? boardId ? ['This moodboard is empty', 'Browse artwork and save an image to get started.']
              : ['No moodboards yet', 'Create a moodboard to start collecting images.'] : null}
          action={boardId ? () => changePage('gallery') : () => setDialog({})}
          actionLabel={boardId ? 'Browse artwork' : 'New moodboard'}>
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
