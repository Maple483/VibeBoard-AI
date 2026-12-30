export function coachRequest(question, region, turns) {
  return {
    question: question.trim(),
    region: { left: region.left, top: region.top, right: region.right, bottom: region.bottom },
    history: turns.slice(-4).map(turn => turn.body.question),
  }
}
