import { useEffect, useState } from 'react'

export default function useImageResource(imageId, load, revision = 0) {
  const [response, setResponse] = useState(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    load(imageId, controller.signal).then(value => {
      if (!controller.signal.aborted) setResponse({ imageId, value, error: '' })
    }).catch(error => {
      if (!controller.signal.aborted) setResponse({ imageId, value: null, error: error.message })
    })
    return () => controller.abort()
  }, [imageId, load, attempt, revision])

  function retry() {
    setResponse(null)
    setAttempt(value => value + 1)
  }

  function update(changes) {
    setResponse(previous => previous?.imageId === imageId && previous.value
      ? { ...previous, value: { ...previous.value, ...changes } }
      : previous)
  }

  const current = response?.imageId === imageId ? response : null
  return { value: current?.value, error: current?.error, retry, update }
}
