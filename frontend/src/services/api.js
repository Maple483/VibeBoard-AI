async function request(path, method = 'GET', body, signal, keepalive = false) {
  let response
  try {
    const upload = body instanceof Blob
    response = await fetch('/api' + path, {
      method, signal, keepalive,
      headers: body ? { 'Content-Type': upload ? body.type : 'application/json' } : undefined,
      body: upload ? body : body ? JSON.stringify(body) : undefined,
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('The server is unavailable. Check that FastAPI is running and try again.')
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    const detail = typeof payload.detail === 'string' ? payload.detail : payload.detail?.[0]?.msg
    const error = new Error(detail || 'Something went wrong. Please try again.')
    error.status = response.status
    throw error
  }
  return response.json()
}

export const api = {
  interests: () => request('/interests'),
  updateInterests: styles => request('/style-interests', 'PUT', { styles }),
  gallery: (params, signal) => request('/gallery?' + new URLSearchParams(params), 'GET', undefined, signal),
  recommendations: signal => request('/recommendations', 'GET', undefined, signal),
  interaction: body => request('/interactions', 'POST', body, undefined, true),
  image: (id, signal) => request('/images/' + id, 'GET', undefined, signal),
  visualArtwork: (id, signal) => request('/visual-search/images/' + id, 'GET', undefined, signal),
  visualRegion: (id, region, signal) => request('/visual-search/images/' + id + '/region', 'POST', region, signal),
  visualUpload: (file, style, signal) => request('/visual-search/upload?' + new URLSearchParams({ style }), 'POST', file, signal),
  tutorials: (id, signal) => request('/images/' + id + '/tutorials', 'GET', undefined, signal),
  like: (id, liked) => request('/images/' + id + '/like', liked ? 'DELETE' : 'PUT'),
  likes: signal => request('/likes', 'GET', undefined, signal),
  boards: () => request('/moodboards'),
  create: name => request('/moodboards', 'POST', { name }),
  board: (id, signal) => request('/moodboards/' + id, 'GET', undefined, signal),
  save: (board, image) => request('/moodboards/' + board + '/images/' + image, 'PUT'),
  remove: (board, image) => request('/moodboards/' + board + '/images/' + image, 'DELETE'),
}
