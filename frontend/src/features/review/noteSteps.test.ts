import { describe, expect, it, vi } from 'vitest'

import type { NoteReading, UndoneNote } from '../../api/review.ts'
import { NoteSteps, type NoteStepEvents } from './noteSteps.ts'
import { RETRY_DELAY_MILLISECONDS } from './noteQueueTypes.ts'
import { NoteSaveQueue, whenNotesAreSaved } from './noteSaveQueue.ts'

function restOfDots(dots: number): NoteReading {
  return {
    kind: 'rest',
    duration: { note_value: 'quarter', dots, tuplet: null },
    is_full_measure: false,
  }
}

const C = restOfDots(0)
const D = restOfDots(1)
const UNDONE: UndoneNote = {
  kind: 'replaced',
  element_id: 'P1-pg1-m1-v1-e1',
  undone: D,
  restored: C,
}

function events(): NoteStepEvents {
  return {
    undo: vi.fn().mockResolvedValue(UNDONE),
    redo: vi.fn().mockResolvedValue(undefined),
    reload: vi.fn().mockResolvedValue(3),
    onChanged: vi.fn(),
    onFailed: vi.fn(),
    onSent: vi.fn(),
    onBusyChange: vi.fn(),
  }
}

function undoBehindAQueue(callbacks: NoteStepEvents) {
  const send = vi.fn(async () => {})
  const queue = new NoteSaveQueue({
    send,
    loadedVersion: () => 3,
    currentReading: async () => undefined,
    reload: async () => 3,
    onUnreachable: vi.fn(),
    onSaved: vi.fn(),
    onRefused: vi.fn(),
    onBusyChange: vi.fn(),
  })
  const noteUndo = new NoteSteps({ events: callbacks, addStep: (step) => queue.addStep(step) })
  return { noteUndo, queue, send }
}

describe('NoteSteps', () => {
  it('makes an undone change again, once', async () => {
    const callbacks = events()
    const { noteUndo } = undoBehindAQueue(callbacks)

    noteUndo.undo()
    noteUndo.redo()
    noteUndo.redo()
    await whenNotesAreSaved()

    expect(callbacks.redo).toHaveBeenCalledExactlyOnceWith({ note: UNDONE, scoreVersion: 3 })
  })

  it('redoes nothing older after undoing a put back', async () => {
    const callbacks = events()
    const putBack = { kind: 'put_back', element_id: 'P1-pg1-m1' } as const
    vi.mocked(callbacks.undo).mockResolvedValueOnce(UNDONE).mockResolvedValueOnce(putBack)
    const { noteUndo } = undoBehindAQueue(callbacks)

    noteUndo.undo()
    noteUndo.undo()
    noteUndo.redo()
    await whenNotesAreSaved()

    expect(callbacks.redo).not.toHaveBeenCalled()
  })

  it('has nothing to redo after a new change', async () => {
    const callbacks = events()
    const { noteUndo } = undoBehindAQueue(callbacks)
    noteUndo.undo()
    await whenNotesAreSaved()

    noteUndo.recordNewChange()
    noteUndo.redo()
    await whenNotesAreSaved()

    expect(callbacks.redo).not.toHaveBeenCalled()
  })

  it('saves a change made during an undo after it, with nothing to redo', async () => {
    const callbacks = events()
    const { noteUndo, queue, send } = undoBehindAQueue(callbacks)

    noteUndo.undo()
    noteUndo.recordNewChange()
    queue.add({ elementId: UNDONE.element_id, change: { expected: C, replacement: D } })
    noteUndo.redo()
    await whenNotesAreSaved()

    expect(callbacks.undo).toHaveBeenCalledBefore(send)
    expect(callbacks.onChanged).not.toHaveBeenCalled()
    expect(callbacks.redo).not.toHaveBeenCalled()
  })

  it('sends an undo that did not reach the server again, on the same version', async () => {
    vi.useFakeTimers()
    const callbacks = events()
    vi.mocked(callbacks.undo).mockRejectedValueOnce(new TypeError('offline'))
    const { noteUndo } = undoBehindAQueue(callbacks)

    noteUndo.undo()
    await vi.advanceTimersByTimeAsync(RETRY_DELAY_MILLISECONDS)

    expect(callbacks.undo).toHaveBeenCalledTimes(2)
    expect(callbacks.undo).toHaveBeenLastCalledWith({ scoreVersion: 3 })
    vi.useRealTimers()
  })
})
