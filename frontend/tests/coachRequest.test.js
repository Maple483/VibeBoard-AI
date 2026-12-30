import assert from 'node:assert/strict'
import test from 'node:test'
import { coachRequest } from '../src/coachRequest.js'
import { adjustRegion, DEFAULT_REGION } from '../src/regionSelection.js'

test('a coach turn sends the currently selected region and up to four preceding questions', () => {
  const turns = ['first', 'second', 'third', 'fourth', 'fifth'].map(question => ({
    body: { question, region: DEFAULT_REGION },
    result: { explanation: 'Previously generated output' },
  }))
  const moved = adjustRegion(DEFAULT_REGION, 'move', .1, .1, .02, .02)
  const body = coachRequest('  What about materials?  ', moved, turns)
  assert.equal(body.question, 'What about materials?')
  assert.deepEqual(body.region, moved)
  assert.notEqual(body.region, DEFAULT_REGION)
  assert.deepEqual(body.history, ['second', 'third', 'fourth', 'fifth'])
  assert.equal(JSON.stringify(body).includes('Previously generated output'), false)
  moved.top = 0
  assert(body.region.top > 0)
})

test('starting or clearing a conversation leaves the next question without backstory', () => {
  const body = coachRequest('How do I draw this perspective?', DEFAULT_REGION, [])
  assert.deepEqual(body.history, [])
  assert.deepEqual(body.region, DEFAULT_REGION)
})
