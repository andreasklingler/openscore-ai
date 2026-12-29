import { describe, expect, it } from 'vitest'

import { selectionAfterClick } from './barSelection.ts'

describe('selectionAfterClick', () => {
  it('selects the clicked bar alone', () => {
    const selection = selectionAfterClick({ selection: null, barIndex: 3, isRange: false })

    expect(selection).toEqual({ anchorBar: 3, firstBar: 3, lastBar: 3 })
  })

  it('stretches from the first clicked bar to a shift-clicked one, in both directions', () => {
    const first = selectionAfterClick({ selection: null, barIndex: 3, isRange: false })

    const earlier = selectionAfterClick({ selection: first, barIndex: 1, isRange: true })
    const later = selectionAfterClick({ selection: earlier, barIndex: 5, isRange: true })

    expect(earlier).toEqual({ anchorBar: 3, firstBar: 1, lastBar: 3 })
    expect(later).toEqual({ anchorBar: 3, firstBar: 3, lastBar: 5 })
  })
})
