/** Save changes of notes one after another, each on the score version the one before made. */
import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { NoteCorrection, NoteReading } from '../../api/review.ts'

export const RETRY_DELAY_MILLISECONDS = 2000
export const NOT_SAVED_NOTICE = 'Not saved yet. It is sent again.'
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

type QueuedChange = { kind: 'change'; elementId: string; change: UnsavedChange }
/** Something else that must happen between two changes: an undo or a redo. */
type QueuedStep = { kind: 'step'; run: () => Promise<void> }
type QueuedItem = QueuedChange | QueuedStep

export class NoteSaveQueue {
  private waiting: QueuedItem[] = []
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
    // Only a change with no step behind it may be joined: a step must not overtake it.
    const lastStepAt = this.waiting.findLastIndex((item) => item.kind === 'step')
    const earlier = this.takeChange({ elementId, from: lastStepAt + 1 })
    const expected = earlier?.expected ?? change.expected
    const joined = { expected, replacement: change.replacement }
    this.waiting.push({ kind: 'change', elementId, change: joined })
    this.start()
  }

  /** Run `run` after the changes made so far and before those made later. */
  addStep(run: () => Promise<void>): void {
    this.waiting.push({ kind: 'step', run })
    this.start()
  }

  private start(): void {
    if (this.isSending) {
      return
    }
    const save = this.sendAll().finally(() => runningSaves.delete(save))
    runningSaves.add(save)
  }

  private async sendAll(): Promise<void> {
    this.isSending = true
    this.events.onBusyChange(true)
    // Taken out before sending, so a newer change of the same note waits for its turn.
    while (this.waiting.length > 0) {
      const item = this.waiting.shift()
      if (item === undefined) {
        break
      }
      if (item.kind === 'step') {
        await item.run()
      } else {
        await this.send(item)
      }
    }
    this.isSending = false
    this.events.onBusyChange(false)
    await this.events.reload()
  }

  private async send({ elementId, change }: QueuedChange): Promise<void> {
    const version = Math.max(this.savedVersion, this.events.loadedVersion())
    try {
      const { expected, replacement } = change
      await this.events.send({ elementId, scoreVersion: version, expected, replacement })
      this.savedVersion = version + 1
      this.events.onSaved({ elementId, replacement, version: version + 1 })
    } catch (error) {
      await this.recover({ elementId, change, error })
    }
  }

  private takeChange({
    elementId,
    from,
  }: {
    elementId: string
    from: number
  }): UnsavedChange | undefined {
    const index = this.waiting.findIndex((item, position) => {
      const isUnsentChangeOfNote = item.kind === 'change' && item.elementId === elementId
      return position >= from && isUnsentChangeOfNote
    })
    const [taken] = index === -1 ? [] : this.waiting.splice(index, 1)
    return taken?.kind === 'change' ? taken.change : undefined
  }

  /** The newer unsent change of a note, unless an undo or redo was asked for in between. */
  private takeChangeBeforeSteps(elementId: string): UnsavedChange | undefined {
    const stepAt = this.waiting.findIndex((item) => item.kind === 'step')
    const changeAt = this.waiting.findIndex(
      (item) => item.kind === 'change' && item.elementId === elementId,
    )
    const isBehindAStep = stepAt !== -1 && changeAt > stepAt
    return isBehindAStep ? undefined : this.takeChange({ elementId, from: 0 })
  }

  /** An undo asked for right after a refused change would take back an older one instead. */
  private dropStepsInFront(): void {
    while (this.waiting[0]?.kind === 'step') {
      this.waiting.shift()
    }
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
    this.takeChangeBeforeSteps(elementId)
    this.dropStepsInFront()
    this.events.onRefused({ elementId, message: error.message })
  }

  private async readingNow(elementId: string): Promise<NoteReading | undefined> {
    const version = Math.max(this.savedVersion, this.events.loadedVersion())
    // If it cannot be asked, the change is refused with the server's reason.
    return this.events.currentReading({ elementId, version }).catch(() => undefined)
  }

  /** A newer change of the same note still replaces what the server has, not the unsent one. */
  private putBack({ elementId, change }: { elementId: string; change: UnsavedChange }): void {
    const newer = this.takeChangeBeforeSteps(elementId)
    const replacement = newer?.replacement ?? change.replacement
    // In front, so that it is still saved before an undo asked for after it.
    this.waiting.unshift({ kind: 'change', elementId, change: { ...change, replacement } })
  }
}
