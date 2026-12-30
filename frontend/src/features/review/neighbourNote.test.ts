import { describe, expect, it } from 'vitest'

import type { NotePlace } from '../../api/review.ts'
import { neighbourNoteOf } from './neighbourNote.ts'
import { hasMoved, pointedNoteOf } from './pointedNote.ts'

function placeOf(elementId: string): NotePlace {
  return {
    element_id: elementId,
    staff_bar_id: 'P1-pg1-m1-s1',
    next_element_ids: [],
    onset: 0,
    key_alterations: {},
    reading: {
      kind: 'rest',
      duration: { note_value: 'quarter', dots: 0, tuplet: null },
      is_full_measure: false,
    },
    is_in_chord: false,
    is_tied: false,
    is_tied_over_bar_line: false,
    articulations: [],
    bar_box: { x0: 0, x1: 1, y0: 0, y1: 1 },
    note_box: { x0: 0, x1: 1, y0: 0, y1: 1 },
    page_number: 1,
    syllable: '',
    further_syllables: [],
    dynamic: null,
    words: '',
    repeat_marks: { starts_repeat: false, ends_repeat: false, ending_numbers: [] },
    time_signature: null,
    key_fifths: null,
    spanners: [],
  }
}

const FIRST = 'P1-pg1-m1-v1-e1'
const OTHER_VOICE = 'P1-pg1-m1-v2-e1'
const SECOND = 'P1-pg1-m1-v1-e2'
const IDS = [FIRST, OTHER_VOICE, SECOND]

function drawnScore(): HTMLElement {
  const area = document.createElement('div')
  const notes = IDS.map((id) => `<g class="note" data-id="${id}"></g>`).join('')
  area.innerHTML = `<svg><g class="measure" data-id="P1-pg1-m1">${notes}</g></svg>`
  return area
}

function neighbour({ elementId, key }: { elementId: string; key: string }): string | undefined {
  const places = IDS.map(placeOf)
  return neighbourNoteOf({ area: drawnScore(), places, elementId, key })?.elementId
}

describe('neighbourNoteOf', () => {
  it('goes to the note before or after in the same voice', () => {
    expect(neighbour({ elementId: FIRST, key: 'ArrowRight' })).toBe(SECOND)
    expect(neighbour({ elementId: SECOND, key: 'ArrowLeft' })).toBe(FIRST)
  })

  it('stays at the ends of a voice', () => {
    expect(neighbour({ elementId: FIRST, key: 'ArrowLeft' })).toBeUndefined()
    expect(neighbour({ elementId: SECOND, key: 'ArrowRight' })).toBeUndefined()
  })
})

describe('hasMoved', () => {
  it('tells a scroll that left the note behind from one that did not', () => {
    const area = drawnScore()
    const drawn = area.querySelector(`[data-id="${FIRST}"]`) as Element
    const note = pointedNoteOf(drawn)

    const unmoved = note && hasMoved({ area, note })
    drawn.getBoundingClientRect = () => new DOMRect(0, 40, 1, 1)
    const moved = note && hasMoved({ area, note })

    expect([unmoved, moved]).toEqual([false, true])
  })
})
