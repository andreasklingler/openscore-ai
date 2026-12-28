import { describe, expect, it, vi } from 'vitest'

import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { NoteReading } from '../../api/review.ts'
import { type NoteSaveQueueEvents, RETRY_DELAY_MILLISECONDS } from './noteQueueTypes.ts'
import { NoteSaveQueue, whenNotesAreSaved } from './noteSaveQueue.ts'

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
    currentReading: vi.fn(async (): Promise<NoteReading | undefined> => undefined),
    reload: vi.fn(async () => 1),
    onUnreachable: vi.fn(),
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

  it('sends a change on an old version again on the new one', async () => {
    const fakes = events(async ({ scoreVersion }) => {
      if (scoreVersion === 1) {
        throw new ApiRequestError({ code: 'score_version_conflict', message: 'Old.' })
      }
    })
    fakes.reload.mockResolvedValue(2)
    const queue = new NoteSaveQueue(fakes)

    queue.add({ elementId: 'a', change: FIRST_CHANGE })

    await vi.waitFor(() => expect(fakes.onSaved).toHaveBeenCalledTimes(1))
    expect(fakes.onRefused).not.toHaveBeenCalled()
  })

  it('keeps a change that did not reach the server and sends it again', async () => {
    vi.useFakeTimers()
    const fakes = events(async () => {})
    fakes.send.mockRejectedValueOnce(new TypeError('offline'))
    const queue = new NoteSaveQueue(fakes)

    queue.add({ elementId: 'a', change: FIRST_CHANGE })
    await vi.advanceTimersByTimeAsync(RETRY_DELAY_MILLISECONDS)

    expect(fakes.onUnreachable).toHaveBeenCalledTimes(1)
    expect(fakes.onSaved).toHaveBeenCalledTimes(1)
    vi.useRealTimers()
  })

  it('sends the change over a note that was changed in the meantime', async () => {
    const fakes = events(async ({ expected }) => {
      if (expected.duration.dots === 0) {
        throw new ApiRequestError({ code: 'score_version_conflict', message: 'Changed.' })
      }
    })
    fakes.currentReading.mockResolvedValue(restOfDots(2))
    const queue = new NoteSaveQueue(fakes)

    queue.add({ elementId: 'a', change: FIRST_CHANGE })
    await whenNotesAreSaved()

    expect(fakes.send).toHaveBeenLastCalledWith({
      elementId: 'a',
      scoreVersion: 1,
      expected: restOfDots(2),
      replacement: FIRST_CHANGE.replacement,
    })
    expect(fakes.onRefused).not.toHaveBeenCalled()
  })

  it('saves two queued notes that were both changed in the meantime', async () => {
    const fakes = events(async ({ expected }) => {
      if (expected.duration.dots === 0) {
        throw new ApiRequestError({ code: 'score_version_conflict', message: 'Changed.' })
      }
    })
    fakes.currentReading.mockResolvedValue(restOfDots(2))
    const queue = new NoteSaveQueue(fakes)

    queue.add({ elementId: 'a', change: FIRST_CHANGE })
    queue.add({ elementId: 'b', change: FIRST_CHANGE })
    await whenNotesAreSaved()

    expect(fakes.onSaved).toHaveBeenCalledTimes(2)
    expect(fakes.onRefused).not.toHaveBeenCalled()
  })

  it('keeps a change made after an undo behind it, while the one before is sent again', async () => {
    vi.useFakeTimers()
    const order: string[] = []
    const fakes = events(async ({ replacement }) => {
      order.push(`change to ${replacement.duration.dots}`)
    })
    fakes.send.mockRejectedValueOnce(new TypeError('offline'))
    const queue = new NoteSaveQueue(fakes)

    queue.add({ elementId: 'a', change: FIRST_CHANGE })
    const run = async () => order.push('undo') > 0
    queue.addStep({ run, isDroppedOnRefusal: true })
    queue.add({ elementId: 'a', change: SECOND_CHANGE })
    await vi.advanceTimersByTimeAsync(RETRY_DELAY_MILLISECONDS)

    expect(order).toEqual(['change to 1', 'undo', 'change to 2'])
    vi.useRealTimers()
  })

  it('drops an undo that was meant for a refused change', async () => {
    const fakes = events(async () => {
      throw new ApiRequestError({ code: 'invalid_request', message: 'No.' })
    })
    const queue = new NoteSaveQueue(fakes)
    const undo = vi.fn(async () => true)
    const removal = vi.fn(async () => true)

    queue.add({ elementId: 'a', change: FIRST_CHANGE })
    queue.addStep({ run: undo, isDroppedOnRefusal: true })
    queue.addStep({ run: removal, isDroppedOnRefusal: false })
    await whenNotesAreSaved()

    expect(undo).not.toHaveBeenCalled()
    expect(removal).toHaveBeenCalled()
  })
})
