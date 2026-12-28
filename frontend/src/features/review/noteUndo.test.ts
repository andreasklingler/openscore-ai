import { describe, expect, it, vi } from 'vitest'

import type { UndoneNote } from '../../api/review.ts'
import { NoteUndo, type NoteUndoEvents } from './noteUndo.ts'
import { whenNotesAreSaved } from './noteSaveQueue.ts'

const C = {
  kind: 'rest',
  is_full_measure: false,
  duration: { value: 'quarter', dots: 0, tuplet: null },
} as const
const D = {
  kind: 'rest',
  is_full_measure: false,
  duration: { value: 'half', dots: 0, tuplet: null },
} as const
const UNDONE: UndoneNote = { element_id: 'P1-pg1-m1-v1-e1', undone: D, restored: C }

function events(): NoteUndoEvents {
  return {
    undo: vi.fn().mockResolvedValue(UNDONE),
    redo: vi.fn().mockResolvedValue(undefined),
    reload: vi.fn().mockResolvedValue(3),
    onChanged: vi.fn(),
    onFailed: vi.fn(),
    onBusyChange: vi.fn(),
  }
}

describe('NoteUndo', () => {
  it('makes an undone change again, once', async () => {
    const callbacks = events()
    const noteUndo = new NoteUndo(callbacks)

    noteUndo.undo()
    noteUndo.redo()
    noteUndo.redo()
    await whenNotesAreSaved()

    expect(callbacks.redo).toHaveBeenCalledExactlyOnceWith({
      elementId: UNDONE.element_id,
      scoreVersion: 3,
      expected: C,
      replacement: D,
    })
  })

  it('has nothing to redo after a new change', async () => {
    const callbacks = events()
    const noteUndo = new NoteUndo(callbacks)
    noteUndo.undo()
    await whenNotesAreSaved()

    noteUndo.forgetUndone()
    noteUndo.redo()
    await whenNotesAreSaved()

    expect(callbacks.redo).not.toHaveBeenCalled()
  })
})
