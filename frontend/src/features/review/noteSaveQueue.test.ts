import { describe, expect, it, vi } from 'vitest'

import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { NoteReading } from '../../api/review.ts'
import { NoteSaveQueue, type NoteSaveQueueEvents } from './noteSaveQueue.ts'

function restOfDots(dots: number): NoteReading {
  return {
    kind: 'rest',
    duration: { note_value: 'quarter', dots, tuplet: null },
    is_full_measure: false,
  }
}

function events(send: NoteSaveQueueEvents['send']) {
  return {
    send: vi.fn(send),
    loadedVersion: () => 1,
    reload: vi.fn(async () => {}),
    onSaved: vi.fn(),
    onRefused: vi.fn(),
    onBusyChange: vi.fn(),
  }
}

const FIRST_CHANGE = { expected: restOfDots(0), replacement: restOfDots(1) }
const SECOND_CHANGE = { expected: restOfDots(1), replacement: restOfDots(2) }

describe('NoteSaveQueue', () => {
  it('saves a second change on the version and reading the first one made', async () => {
    const fakes = events(async () => {})
    const queue = new NoteSaveQueue(fakes)

    queue.add({ elementId: 'a', change: FIRST_CHANGE })
    queue.add({ elementId: 'a', change: SECOND_CHANGE })

    await vi.waitFor(() => expect(fakes.send).toHaveBeenCalledTimes(2))
    expect(fakes.send).toHaveBeenLastCalledWith({
      elementId: 'a',
      scoreVersion: 2,
      ...SECOND_CHANGE,
    })
  })

  it('gives up only the refused change and saves the others', async () => {
    const fakes = events(async ({ elementId }) => {
      if (elementId === 'a') {
        throw new ApiRequestError({ code: 'invalid_request', message: 'No.' })
      }
    })
    const queue = new NoteSaveQueue(fakes)

    queue.add({ elementId: 'a', change: FIRST_CHANGE })
    queue.add({ elementId: 'b', change: FIRST_CHANGE })

    await vi.waitFor(() => expect(fakes.onSaved).toHaveBeenCalledTimes(1))
    expect(fakes.onRefused).toHaveBeenCalledWith({ elementId: 'a', message: 'No.' })
  })
})
