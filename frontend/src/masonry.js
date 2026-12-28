export function masonryColumns(width) {
  if (width >= 1040) return 4
  if (width >= 650) return 3
  if (width >= 280) return 2
  return 1
}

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
