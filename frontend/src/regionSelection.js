export const DEFAULT_REGION = { left: 0.2, top: 0.2, right: 0.8, bottom: 0.8 }
const clamp = (value, low, high) => Math.max(low, Math.min(value, high))

export function regionPoint(clientX, clientY, bounds) {
  return {
    x: clamp((clientX - bounds.left) / bounds.width, 0, 1),
    y: clamp((clientY - bounds.top) / bounds.height, 0, 1),
  }
}

export function adjustRegion(rect, mode, dx, dy, minWidth, minHeight) {
  if (mode === 'move') {
    const x = clamp(dx, -rect.left, 1 - rect.right)
    const y = clamp(dy, -rect.top, 1 - rect.bottom)
    return { left: rect.left + x, right: rect.right + x, top: rect.top + y, bottom: rect.bottom + y }
  }
  return {
    left: mode.includes('w') ? clamp(rect.left + dx, 0, rect.right - minWidth) : rect.left,
    right: mode.includes('e') ? clamp(rect.right + dx, rect.left + minWidth, 1) : rect.right,
    top: mode.includes('n') ? clamp(rect.top + dy, 0, rect.bottom - minHeight) : rect.top,
    bottom: mode.includes('s') ? clamp(rect.bottom + dy, rect.top + minHeight, 1) : rect.bottom,
  }
}

export function regionFromDrag(start, end, minWidth, minHeight) {
  const width = Math.max(minWidth, Math.abs(start.x - end.x))
  const height = Math.max(minHeight, Math.abs(start.y - end.y))
  const left = Math.min(start.x, end.x, 1 - width)
  const top = Math.min(start.y, end.y, 1 - height)
  return { left, top, right: left + width, bottom: top + height }
}

export function pixelBounds(rect, width, height) {
  return {
    x: Math.floor(rect.left * width), y: Math.floor(rect.top * height),
    width: Math.ceil(rect.right * width) - Math.floor(rect.left * width),
    height: Math.ceil(rect.bottom * height) - Math.floor(rect.top * height),
  }
}
