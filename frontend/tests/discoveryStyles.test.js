import assert from 'node:assert/strict'
import test from 'node:test'
import { ART_STYLES, GALLERY_STYLES, galleryHash } from '../src/discovery.js'

test('homepage and onboarding share exactly seven art styles in order', () => {
  assert.deepEqual(ART_STYLES.map(({ name }) => name),
    ['Watercolor', 'Sketching', 'Line Art', 'Doodling', 'Manga', 'Cartoon', 'Mandala'])
})

test('gallery links preserve subject search and existing style bookmarks', () => {
  assert.equal(galleryHash('Watercolor', 'river bank'), '#gallery/watercolor?q=river+bank')
  assert.equal(galleryHash('', 'river bank'), '#gallery?q=river+bank')
  assert.equal(galleryHash('Architectural Drawing'), '#gallery/architectural-drawing')
  assert.equal(new Set(GALLERY_STYLES.map(({ slug }) => slug)).size, GALLERY_STYLES.length)
})
