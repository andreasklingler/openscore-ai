/** Save changes of notes one after another, each on the score version the one before made. */
import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { NoteCorrection, NoteReading } from '../../api/review.ts'

export const RETRY_DELAY_MILLISECONDS = 2000
const VERSION_CONFLICT_CODE = 'score_version_conflict'

export type UnsavedChange = {
  expected: NoteReading
  replacement: NoteReading
  /** How often the server refused it as out of date. */
  conflictCount?: number
}

export type NoteSaveQueueEvents = {
  send: (correction: Omit<NoteCorrection, 'jobId'>) => Promise<void>
  /** The score version of the review as last loaded. */
  loadedVersion: () => number
  /** Load the review again and return its score version. */
  reload: () => Promise<number>
  /** What the note says on that score version; undefined if it is gone. */
  currentReading: (note: { elementId: string; version: number }) => Promise<NoteReading | undefined>
  /** A change did not reach the server; it is kept and sent again. */
  onUnreachable: () => void
  onSaved: (saved: { elementId: string; replacement: NoteReading; version: number }) => void
  /** The server refused the change; it is given up. */
  onRefused: (refused: { elementId: string; message: string }) => void
  onBusyChange: (isBusy: boolean) => void
}

const runningSaves = new Set<Promise<void>>()

/** Settles once every change made so far is saved or refused: Finish waits for it. */
export async function whenNotesAreSaved(): Promise<void> {
  await Promise.all(runningSaves)
}

/** Make Finish and later undos wait for this save too. */
export function trackSave(save: Promise<void>): void {
  const tracked = save.finally(() => runningSaves.delete(tracked))
  runningSaves.add(tracked)
}

export class NoteSaveQueue {
  private readonly waiting = new Map<string, UnsavedChange>()
  private savedVersion = 0
  private isSending = false
  private events: NoteSaveQueueEvents

  constructor(events: NoteSaveQueueEvents) {
    this.events = events
  }

  /** The callbacks of the latest render. */
  listen(events: NoteSaveQueueEvents): void {
    this.events = events
  }

  add({ elementId, change }: { elementId: string; change: UnsavedChange }): void {
    const expected = this.waiting.get(elementId)?.expected ?? change.expected
    this.waiting.set(elementId, { expected, replacement: change.replacement })
    if (!this.isSending) {
      trackSave(this.sendAll())
    }
  }

  private async sendAll(): Promise<void> {
    this.isSending = true
    this.events.onBusyChange(true)
    while (this.waiting.size > 0) {
      const [elementId, change] = this.waiting.entries().next().value ?? []
      if (elementId === undefined || change === undefined) {
        break
      }
      // Taken out before sending, so a newer change of the same note waits for its turn.
      this.waiting.delete(elementId)
      const version = Math.max(this.savedVersion, this.events.loadedVersion())
      try {
        const { expected, replacement } = change
        await this.events.send({ elementId, scoreVersion: version, expected, replacement })
        this.savedVersion = version + 1
        this.events.onSaved({ elementId, replacement: change.replacement, version: version + 1 })
      } catch (error) {
        await this.recover({ elementId, change, error })
      }
    }
    this.isSending = false
    this.events.onBusyChange(false)
    await this.events.reload()
  }

  /**
   * A change that did not reach the server is sent again. On a conflict it is sent once on the
   * new version, and once more over what the note says by now, because the user's change wins.
   */
  private async recover({
    elementId,
    change,
    error,
  }: {
    elementId: string
    change: UnsavedChange
    error: unknown
  }): Promise<void> {
    if (!(error instanceof ApiRequestError)) {
      this.events.onUnreachable()
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MILLISECONDS))
      this.putBack({ elementId, change })
      return
    }
    const conflictCount = change.conflictCount ?? 0
    const isConflict = error.code === VERSION_CONFLICT_CODE
    const isFirstConflict = isConflict && conflictCount === 0
    const isSecondConflict = isConflict && conflictCount === 1
    if (isFirstConflict) {
      // The screen learns of the new version a moment later, so keep it here.
      this.savedVersion = await this.events.reload()
      this.putBack({ elementId, change: { ...change, conflictCount: 1 } })
      return
    }
    const reading = isSecondConflict ? await this.readingNow(elementId) : undefined
    if (reading !== undefined) {
      this.putBack({ elementId, change: { ...change, expected: reading, conflictCount: 2 } })
      return
    }
    this.waiting.delete(elementId)
    this.events.onRefused({ elementId, message: error.message })
  }

  private async readingNow(elementId: string): Promise<NoteReading | undefined> {
    const version = Math.max(this.savedVersion, this.events.loadedVersion())
    // If it cannot be asked, the change is refused with the server's reason.
    return this.events.currentReading({ elementId, version }).catch(() => undefined)
  }

  /** A newer change of the same note still replaces what the server has, not the unsent one. */
  private putBack({ elementId, change }: { elementId: string; change: UnsavedChange }): void {
    const replacement = this.waiting.get(elementId)?.replacement ?? change.replacement
    this.waiting.set(elementId, { ...change, replacement })
  }
}
