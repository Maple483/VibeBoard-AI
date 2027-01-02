export const ART_STYLES = [
  { name: 'Watercolor', slug: 'watercolor', cover: 'styles/watercolor.jpg' },
  { name: 'Sketching', slug: 'sketching', cover: 'discovery/sketch.jpg' },
  { name: 'Line Art', slug: 'line-art', cover: 'discovery/line.jpg' },
  { name: 'Doodling', slug: 'doodling', cover: 'discovery/doodle.jpg' },
  { name: 'Manga', slug: 'manga' },
  { name: 'Cartoon', slug: 'cartoon', cover: 'discovery/cartoon.jpg' },
  { name: 'Mandala', slug: 'mandala', cover: 'styles/mandala.jpg' },
]

const legacyStyles = ['Pop Art', 'Architectural Drawing', 'Fashion', 'Pencil Sketch', 'Oil Pastel', 'Acrylic', 'Digital Art']
  .map(name => ({ name, slug: name.toLowerCase().replaceAll(' ', '-') }))
export const GALLERY_STYLES = [...ART_STYLES, ...legacyStyles]

export function galleryHash(style = '', query = '') {
  const params = new URLSearchParams()
  const selected = GALLERY_STYLES.find(item => item.name === style)
  if (query.trim()) params.set('q', query.trim())
  const path = selected ? '#gallery/' + selected.slug : '#gallery'
  return params.size ? path + '?' + params.toString() : path
}

export function artworkStyle(image) {
  return image.styles?.length ? image.styles.join(' · ') : image.medium
}
