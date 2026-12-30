import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { NotePlace } from '../../api/review.ts'
import { NoteEditLine } from './NoteEditLine.tsx'
import type { NoteCorrections } from './noteQueueTypes.ts'

function note(elementId: string): NotePlace {
  return {
    element_id: elementId,
    key_alterations: {},
    staff_bar_id: 'P1-pg1-m1-s1',
    next_element_ids: [],
    onset: 0,
    reading: {
      kind: 'note',
      pitch: { step: 'C', alteration: 0, octave: 4 },
      duration: { note_value: 'quarter', dots: 0, tuplet: null },
      tied_to_next: false,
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

const CORRECTIONS = {
  isSaving: false,
  isNotSaved: false,
  errorMessage: null,
  isStepRunning: false,
  readingOf: (place) => place.reading,
  pressKey: () => false,
  confirm: () => undefined,
  markAsSheetMistake: () => undefined,
  isBeingMarked: () => false,
  syllableOf: () => '',
  changeSyllable: () => undefined,
  articulationsOf: () => [],
  toggleArticulation: () => undefined,
  dynamicOf: () => null,
  changeDynamic: () => undefined,
  wordsOf: () => '',
  changeWords: () => undefined,
  repeatSignsOf: () => ({ starts_repeat: false, ends_repeat: false, ending_numbers: [] }),
  changeRepeatSigns: () => undefined,
  timeSignatureOf: () => null,
  changeTimeSignature: () => undefined,
  keyFifthsOf: () => null,
  changeKeySignature: () => undefined,
  changeBar: () => undefined,
  spannerEndOf: () => null,
  changeSpanner: () => undefined,
  undo: () => undefined,
  redo: () => undefined,
} satisfies NoteCorrections

function editLine(place: NotePlace) {
  return (
    <NoteEditLine
      place={place}
      places={[place]}
      isPinned
      corrections={CORRECTIONS}
      isSheetMistake={false}
    />
  )
}

describe('NoteEditLine', () => {
  it('shows each field once when it moves to another note', () => {
    const consoleError = vi.spyOn(console, 'error')
    const { rerender } = render(editLine(note('P1-pg1-m1-v1-e1')))

    rerender(editLine(note('P1-pg1-m1-v1-e2')))

    expect(screen.getAllByLabelText('Words (Alt+Shift+T)')).toHaveLength(1)
    expect(consoleError).not.toHaveBeenCalled()
  })
})
