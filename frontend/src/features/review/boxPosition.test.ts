import { expect, test } from 'vitest'

import { boxPosition } from './boxPosition.ts'
import type { PointedNote } from './pointedNote.ts'

const NOTE_IN_THE_MIDDLE: PointedNote = {
  elementId: 'P1-pg1-m1-v1-e1',
  measureId: 'P1-pg1-m1',
  noteRect: new DOMRect(100, 400, 10, 10),
  barRect: new DOMRect(80, 390, 100, 60),
}

test('a pinned box takes the whole height of the window, so every control can be reached', () => {
  const position = boxPosition({ note: NOTE_IN_THE_MIDDLE, isPinned: true })

  expect(position).toMatchObject({ top: 12, maxHeight: window.innerHeight - 24 })
})

test('a box shown on pointing starts level with the note', () => {
  const position = boxPosition({ note: NOTE_IN_THE_MIDDLE, isPinned: false })

  expect(position).toMatchObject({ top: 352 })
})
