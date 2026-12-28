async function request(path, method = 'GET', body, signal, keepalive = false) {
  let response
  try {
    const file = body instanceof Blob
    response = await fetch('/api' + path, {
      method, signal, keepalive,
      headers: body ? { 'Content-Type': file ? body.type : 'application/json' } : undefined,
      body: file ? body : body ? JSON.stringify(body) : undefined,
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
  artworkSuggestions: (file, signal) => request('/community/suggestions', 'POST', file, signal),
  interests: () => request('/interests'),
  updateInterests: styles => request('/style-interests', 'PUT', { styles }),
  gallery: (params, signal) => request('/gallery?' + new URLSearchParams(params), 'GET', undefined, signal),
  recommendations: signal => request('/recommendations', 'GET', undefined, signal),
  interaction: body => request('/interactions', 'POST', body, undefined, true),
  image: (id, signal) => request('/images/' + id, 'GET', undefined, signal),
  similar: (id, signal) => request('/images/' + id + '/similar?limit=6', 'GET', undefined, signal),
  tutorials: (id, signal) => request('/images/' + id + '/tutorials', 'GET', undefined, signal),
  like: (id, liked) => request('/images/' + id + '/like', liked ? 'DELETE' : 'PUT'),
  likes: signal => request('/likes', 'GET', undefined, signal),
  boards: signal => request('/moodboards', 'GET', undefined, signal),
  boardSuggestions: (id, signal) => request('/moodboards/suggestions/' + id, 'GET', undefined, signal),
  create: name => request('/moodboards', 'POST', { name }),
  board: (id, signal) => request('/moodboards/' + id, 'GET', undefined, signal),
  save: (board, image) => request('/moodboards/' + board + '/images/' + image, 'PUT'),
  remove: (board, image) => request('/moodboards/' + board + '/images/' + image, 'DELETE'),
}
