import { describe, expect, it } from 'vitest'

import type { NotePlace, NoteReading } from '../../api/review.ts'
import { describeReading, editedReading } from './noteEditing.ts'

const B_QUARTER: NoteReading = {
  kind: 'note',
  pitch: { step: 'B', alteration: 0, octave: 4 },
  duration: { note_value: 'quarter', dots: 0, tuplet: null },
  tied_to_next: false,
}

/** In a key with one sharp (F), after a C sharp earlier in the bar. */
const PLACE: NotePlace = {
  element_id: 'P1-pg1-m1-v1-e2',
  page_number: 1,
  bar_box: { x0: 0, y0: 0, x1: 1, y1: 1 },
  note_box: { x0: 0, y0: 0, x1: 1, y1: 1 },
  reading: B_QUARTER,
  key_alterations: { C: 0, D: 0, E: 0, F: 1, G: 0, A: 0, B: 0 },
  accidentals_before: [{ step: 'C', octave: 5, alteration: 1 }],
}

function after(...keys: string[]): string {
  let reading = B_QUARTER
  for (const key of keys) {
    reading = editedReading({ place: PLACE, reading, key }) ?? reading
  }
  return describeReading(reading)
}

describe('editedReading', () => {
  it('moves one staff step, taking the accidental of the bar or the key', () => {
    expect(after('ArrowUp')).toBe('C♯5, quarter')
    expect(after('ArrowDown', 'ArrowDown', 'ArrowDown', 'ArrowDown')).toBe('E4, quarter')
    expect(after('ArrowDown', 'ArrowDown', 'ArrowDown')).toBe('F♯4, quarter')
  })

  it('sets accidental, length and dots', () => {
    expect(after('b', '2', '.')).toBe('B♭4, half, 1 dot')
    expect(after('.', '.', '.')).toBe('B4, quarter')
  })

  it('leaves other keys alone', () => {
    expect(editedReading({ place: PLACE, reading: B_QUARTER, key: 'k' })).toBeNull()
  })
})
