import assert from 'node:assert/strict'
import test from 'node:test'
import { adjustRegion, pixelBounds, regionFromDrag, regionPoint } from '../src/regionSelection.js'

test('the same portion of a small or large preview maps to the same stored pixels', () => {
  for (const width of [160, 640]) {
    const bounds = { left: 10, top: 20, width, height: width / 2 }
    const from = regionPoint(10 + width / 4, 20 + bounds.height / 4, bounds)
    const to = regionPoint(10 + width * 3 / 4, 20 + bounds.height * 3 / 4, bounds)
    assert.deepEqual(pixelBounds(regionFromDrag(from, to, .02, .02), 1200, 600),
      { x: 300, y: 150, width: 600, height: 300 })
  }
})

test('movement keeps the width and height, and clamps at the image edges', () => {
  const initial = { left: .25, top: .25, right: .75, bottom: .75 }
  assert.deepEqual(adjustRegion(initial, 'move', .8, -.8, .1, .1),
    { left: .5, top: 0, right: 1, bottom: .5 })
})

test('dragging any corner keeps the opposite corner and minimum size', () => {
  const initial = { left: .25, top: .25, right: .75, bottom: .75 }
  const bounds = { nw: [.5, .5, .75, .75], ne: [.25, .5, .5, .75],
    sw: [.5, .25, .75, .5], se: [.25, .25, .5, .5] }
  for (const [corner, expected] of Object.entries(bounds)) {
    const dx = corner.includes('w') ? 1 : -1
    const dy = corner.includes('n') ? 1 : -1
    const { left, top, right, bottom } = adjustRegion(initial, corner, dx, dy, .25, .25)
    assert.deepEqual([left, top, right, bottom], expected)
  }
})
