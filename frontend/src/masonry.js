export function masonryPositions(heights, columns, gap) {
  const bottoms = Array(columns).fill(0)
  const positions = heights.map(height => {
    let column = 0
    for (let index = 1; index < columns; index++) {
      if (bottoms[index] < bottoms[column]) column = index
    }
    const top = bottoms[column]
    bottoms[column] += height + gap
    return { column, top }
  })
  return { positions, height: positions.length ? Math.max(...bottoms) - gap : 0 }
}
