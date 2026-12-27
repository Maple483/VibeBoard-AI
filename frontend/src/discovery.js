export const ART_STYLES = [
  { name: 'Mandala', slug: 'mandala', cover: 'mandala.jpg' },
  { name: 'Pencil Sketch', slug: 'pencil-sketch', cover: 'pencil.jpg' },
  { name: 'Oil Pastel', slug: 'oil-pastel', cover: 'oil-pastel.jpg' },
  { name: 'Watercolor', slug: 'watercolor', cover: 'watercolor.jpg' },
  { name: 'Acrylic', slug: 'acrylic', cover: 'acrylic.jpg' },
  { name: 'Digital Art', slug: 'digital-art', cover: 'digital.webp' },
]

export function exploreHash(style = '', query = '') {
  const params = new URLSearchParams()
  const selected = ART_STYLES.find(item => item.name === style)
  if (selected) params.set('style', selected.slug)
  if (query.trim()) params.set('q', query.trim())
  return params.size ? '#explore?' + params.toString() : '#explore'
}

export function artworkStyle(image) {
  return image.styles?.length ? image.styles.join(' · ') : image.medium
}
