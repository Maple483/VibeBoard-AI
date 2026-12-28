import assert from 'node:assert/strict'
import test from 'node:test'
import { masonryColumns, masonryPositions } from '../src/masonry.js'

test('stack each card above the shortest available column with a consistent gap', () => {
  const heights = [225, 110, 150, 90, 320, 120, 70, 145, 200, 250]
  const gap = 12
  for (const columns of [4, 3, 2, 1]) {
    const { positions, height } = masonryPositions(heights, columns, gap)
    const expectedTops = Array(columns).fill(0)
    let previousTop = 0
    positions.forEach(({ column, top }, index) => {
      assert.equal(top, expectedTops[column])
      assert.equal(top, Math.min(...expectedTops))
      assert(top >= previousTop, 'the DOM reading order moves down the gallery')
      expectedTops[column] = top + heights[index] + gap
      previousTop = top
    })
    assert.equal(height, Math.max(...expectedTops) - gap)
  }
})

test('appending a page preserves the positions of already measured cards', () => {
  const first = [158, 213, 90, 207, 170]
  for (const columns of [4, 3, 2]) {
    const { positions } = masonryPositions(first, columns, 10)
    assert.deepEqual(masonryPositions([...first, 120, 170], columns, 10).positions.slice(0, first.length), positions)
  }
  assert.equal(masonryPositions([], 3, 10).height, 0)
})

test('choose columns from the gallery space after sidebars and padding', () => {
  assert.deepEqual([1200, 780, 620, 350, 250].map(masonryColumns), [4, 3, 2, 2, 1])
  assert.deepEqual([1040, 1039, 650, 649, 280, 279].map(masonryColumns), [4, 3, 3, 2, 2, 1])
})

test('reflow a card whose title wraps or whose preview has a taller aspect ratio', () => {
  const measured = masonryPositions([250, 102, 168, 130, 130, 82], 2, 8)
  const expanded = masonryPositions([250, 102, 250, 130, 130, 82], 2, 8)
  assert.notDeepEqual(expanded.positions, measured.positions)
  assert.equal(expanded.positions[4].top, 368)
})
