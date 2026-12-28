export const ALL_STYLES = { name: '', slug: 'all', cover: 'styles/oil-pastel.jpg' }
export const ART_STYLES = [
  { name: 'Cartoon', slug: 'cartoon', cover: 'discovery/cartoon.jpg' },
  { name: 'Sketching', slug: 'sketching', cover: 'discovery/sketch.jpg' },
  { name: 'Doodling', slug: 'doodling', cover: 'discovery/doodle.jpg' },
  { name: 'Line Art', slug: 'line-art', cover: 'discovery/line.jpg' },
  { name: 'Pop Art', slug: 'pop-art', cover: 'discovery/pop.jpg' },
  { name: 'Architectural Drawing', slug: 'architectural-drawing', cover: 'discovery/architecture.jpg' },
  { name: 'Fashion', slug: 'fashion', cover: 'discovery/fashion.jpg' },
]

const legacyStyles = ['Mandala', 'Pencil Sketch', 'Oil Pastel', 'Watercolor', 'Acrylic', 'Digital Art']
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
