/** Save changes of notes one after another, each on the score version the one before made. */
import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { NoteCorrection, NoteReading } from '../../api/review.ts'

export const RETRY_DELAY_MILLISECONDS = 2000
const VERSION_CONFLICT_CODE = 'score_version_conflict'

export type UnsavedChange = {
  expected: NoteReading
  replacement: NoteReading
}

export type NoteSaveQueueEvents = {
  send: (correction: Omit<NoteCorrection, 'jobId'>) => Promise<void>
  /** The score version of the review as last loaded. */
  loadedVersion: () => number
  /** Load the review again and return its score version. */
  reload: () => Promise<number>
  /** A change did not reach the server; it is kept and sent again. */
  onUnreachable: () => void
  onSaved: (saved: { elementId: string; replacement: NoteReading; version: number }) => void
  /** The server refused the change; it is given up. */
  onRefused: (refused: { elementId: string; message: string }) => void
  onBusyChange: (isBusy: boolean) => void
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
      void this.sendAll()
    }
  }

  private async sendAll(): Promise<void> {
    this.isSending = true
    this.events.onBusyChange(true)
    let hasReloaded = false
    while (this.waiting.size > 0) {
      const [elementId, change] = this.waiting.entries().next().value ?? []
      if (elementId === undefined || change === undefined) {
        break
      }
      // Taken out before sending, so a newer change of the same note waits for its turn.
      this.waiting.delete(elementId)
      const version = Math.max(this.savedVersion, this.events.loadedVersion())
      try {
        await this.events.send({ elementId, scoreVersion: version, ...change })
        this.savedVersion = version + 1
        this.events.onSaved({ elementId, replacement: change.replacement, version: version + 1 })
        hasReloaded = false
      } catch (error) {
        hasReloaded = await this.recover({ elementId, change, error, hasReloaded })
      }
    }
    this.isSending = false
    this.events.onBusyChange(false)
    await this.events.reload()
  }

  /**
   * A change that did not reach the server is sent again, and one on an old version once more
   * on the new one. Returns whether the review was loaded again for this change.
   */
  private async recover({
    elementId,
    change,
    error,
    hasReloaded,
  }: {
    elementId: string
    change: UnsavedChange
    error: unknown
    hasReloaded: boolean
  }): Promise<boolean> {
    if (!(error instanceof ApiRequestError)) {
      this.events.onUnreachable()
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MILLISECONDS))
      this.putBack({ elementId, change })
      return hasReloaded
    }
    if (error.code === VERSION_CONFLICT_CODE && !hasReloaded) {
      // The screen learns of the new version a moment later, so keep it here.
      this.savedVersion = await this.events.reload()
      this.putBack({ elementId, change })
      return true
    }
    this.waiting.delete(elementId)
    this.events.onRefused({ elementId, message: error.message })
    return false
  }

  /** A newer change of the same note still replaces what the server has, not the unsent one. */
  private putBack({ elementId, change }: { elementId: string; change: UnsavedChange }): void {
    const replacement = this.waiting.get(elementId)?.replacement ?? change.replacement
    this.waiting.set(elementId, { expected: change.expected, replacement })
  }
}
