import { describe, expect, it, vi } from 'vitest'

import { markSheetMistake, setSyllable } from '../../api/noteShapes.ts'
import { redoNote } from './redoNote.ts'

vi.mock('../../api/noteShapes.ts')

const REST = {
  kind: 'rest',
  duration: { note_value: 'quarter', dots: 0, tuplet: null },
  is_full_measure: false,
} as const

describe('redoNote', () => {
  it('marks a mistake of the sheet again', async () => {
    const note = { kind: 'marked', element_id: 'P1-pg1-m1-v1-e1', restored: REST } as const

    await redoNote({ jobId: 'job', note, scoreVersion: 3 })

    expect(markSheetMistake).toHaveBeenCalledWith({
      jobId: 'job',
      elementId: note.element_id,
      scoreVersion: 3,
      expected: REST,
    })
  })

  it('sets an undone syllable again', async () => {
    const note = {
      kind: 'syllable',
      element_id: 'P1-pg1-m1-v1-e1',
      restored: REST,
      restored_syllable: '',
      verse_number: 1,
      undone_syllable: 'Ky-',
    } as const

    await redoNote({ jobId: 'job', note, scoreVersion: 3 })

    expect(setSyllable).toHaveBeenCalledWith({
      jobId: 'job',
      elementId: note.element_id,
      scoreVersion: 3,
      expected: REST,
      expectedSyllable: '',
      verseNumber: 1,
      syllable: 'Ky-',
    })
  })
})
