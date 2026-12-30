import { describe, expect, it } from 'vitest'

import type { NotePlace, NoteReading } from '../../api/review.ts'
import { describeReading } from '../../lib/readingText.ts'
import { effectOfKey } from './noteEditing.ts'

const B_QUARTER: NoteReading = {
  kind: 'note',
  pitch: { step: 'B', alteration: 0, octave: 4 },
  duration: { note_value: 'quarter', dots: 0, tuplet: null },
  tied_to_next: false,
}

function placeAt(onset: number, reading: NoteReading): NotePlace {
  return {
    element_id: `P1-pg1-m1-v1-e${onset}`,
    page_number: 1,
    bar_box: { x0: 0, y0: 0, x1: 1, y1: 1 },
    note_box: { x0: 0, y0: 0, x1: 1, y1: 1 },
    reading,
    staff_bar_id: 'P1-pg1-m1-s1',
    onset,
    is_in_chord: false,
    is_tied: false,
    is_tied_over_bar_line: false,
    key_alterations: { C: 0, D: 0, E: 0, F: 1, G: 0, A: 0, B: 0 },
    next_element_ids: [],
    syllable: '',
    further_syllables: [],
    dynamic: null,
    words: '',
    repeat_marks: { starts_repeat: false, ends_repeat: false, ending_numbers: [] },
    time_signature: null,
    key_fifths: null,
    spanners: [],
    articulations: [],
  }
}

const C_SHARP: NoteReading = { ...B_QUARTER, pitch: { step: 'C', alteration: 1, octave: 5 } }
/** In a key with one sharp (F), after a C sharp earlier in the bar. */
const EARLIER = placeAt(0, C_SHARP)
const PLACE = placeAt(0.25, B_QUARTER)

function effect(reading: NoteReading, key: string, place: NotePlace = PLACE) {
  const allNotes = [{ place: EARLIER, reading: C_SHARP }]
  return effectOfKey({ note: { place, reading }, allNotes, key })
}

function after(...keys: string[]): string {
  let reading: NoteReading = B_QUARTER
  for (const key of keys) {
    const change = effect(reading, key)
    reading = change?.kind === 'changed' ? change.reading : reading
  }
  return describeReading(reading)
}

describe('effectOfKey', () => {
  it('moves one staff step, taking the accidental of the bar or the key', () => {
    expect(after('ArrowUp')).toBe('C♯5, quarter')
    expect(after('ArrowDown', 'ArrowDown', 'ArrowDown', 'ArrowDown')).toBe('E4, quarter')
    expect(after('ArrowDown', 'ArrowDown', 'ArrowDown')).toBe('F♯4, quarter')
  })

  it('sets accidental, length and dots', () => {
    expect(after('-', '6', '.')).toBe('B♭4, half, 1 dot')
    expect(after('.', '.', '.')).toBe('B4, quarter')
  })

  it.each([
    { source: 'a note tied over the bar line', place: { ...EARLIER, is_tied_over_bar_line: true } },
    { source: 'another staff', place: { ...EARLIER, staff_bar_id: 'P1-pg1-m1-s2' } },
  ])('takes no accidental from $source', ({ place }) => {
    const note = { place: PLACE, reading: B_QUARTER }
    const allNotes = [{ place, reading: C_SHARP }]

    const change = effectOfKey({ note, allNotes, key: 'ArrowUp' })

    const cNatural = { ...B_QUARTER, pitch: { step: 'C', alteration: 0, octave: 5 } }
    expect(change).toEqual({ kind: 'changed', reading: cNatural })
  })

  it('does nothing for a change that changes nothing', () => {
    expect(effect(B_QUARTER, '=')).toBeNull()
  })

  it('gives a tied note a new pitch and refuses a new length for a chord', () => {
    const tied = { ...PLACE, is_tied: true }
    const inChord = { ...PLACE, is_in_chord: true }

    expect(effect(B_QUARTER, 'ArrowUp', tied)?.kind).toBe('changed')
    expect(effect(B_QUARTER, '6', inChord)?.kind).toBe('refused')
  })

  it.each(['0', 'Delete', 'Shift+Delete'])('takes one note out of a chord with %s', (key) => {
    const inChord = { ...PLACE, is_in_chord: true }

    expect(effect(B_QUARTER, key, inChord)?.kind).toBe('removed')
  })

  it('enters a letter in the nearest octave and moves by octaves', () => {
    expect(after('c')).toBe('C♯5, quarter')
    expect(after('e')).toBe('E5, quarter')
    expect(after('Ctrl+ArrowDown')).toBe('B3, quarter')
    expect(after('+', 'Ctrl+ArrowUp')).toBe('B♯5, quarter')
  })

  it('adds the note of a letter above with Shift', () => {
    const added = effect(B_QUARTER, 'Shift+D')

    expect(added).toEqual({ kind: 'chord_note', pitch: { step: 'D', alteration: 0, octave: 5 } })
  })

  it.each(['0', 'Delete'])('turns a note into a rest with %s', (key) => {
    expect(after(key)).toBe('Rest, quarter')
  })

  it('turns a rest into the letter near the note before it', () => {
    expect(after('0', 'd')).toBe('D5, quarter')
  })

  it('ties only to a following note of the same pitch', () => {
    const next = { place: placeAt(0.5, B_QUARTER), reading: B_QUARTER }
    const place = { ...PLACE, next_element_ids: [next.place.element_id] }
    const note = { place, reading: B_QUARTER }

    const tied = effectOfKey({ note, allNotes: [note, next], key: 't' })
    const refused = effectOfKey({
      note,
      allNotes: [note, { ...next, reading: C_SHARP }],
      key: 't',
    })

    expect(tied).toEqual({ kind: 'changed', reading: { ...B_QUARTER, tied_to_next: true } })
    expect(refused?.kind).toBe('refused')
  })

  it('keeps the end of a tie that is not saved yet', () => {
    const end = { place: placeAt(0.5, B_QUARTER), reading: B_QUARTER }
    const start = {
      place: { ...PLACE, next_element_ids: [end.place.element_id] },
      reading: { ...B_QUARTER, tied_to_next: true },
    }

    const change = effectOfKey({ note: end, allNotes: [start, end], key: '0' })

    expect(change?.kind).toBe('refused')
  })

  it('removes a note that is free and copies it as a new one', () => {
    const note = { place: PLACE, reading: B_QUARTER }

    const removed = effectOfKey({ note, allNotes: [note], key: 'Shift+Delete' })
    const inserted = effectOfKey({ note, allNotes: [note], key: 'i' })

    expect(removed).toEqual({ kind: 'removed' })
    expect(inserted).toEqual({ kind: 'inserted', content: B_QUARTER })
  })
})
