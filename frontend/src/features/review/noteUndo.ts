/** Undo and redo of the user's corrections, one after another and after every save. */
import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { NoteCorrection, UndoneNote } from '../../api/review.ts'
import { NOT_SAVED_NOTICE, RETRY_DELAY_MILLISECONDS } from './noteSaveQueue.ts'

const VERSION_CONFLICT_CODE = 'score_version_conflict'

export type NoteUndoEvents = {
  undo: (input: { scoreVersion: number }) => Promise<UndoneNote>
  redo: (correction: Omit<NoteCorrection, 'jobId'>) => Promise<void>
  /** Load the review again and return its score version. */
  reload: () => Promise<number>
  /** The note says something else now; forget what was shown for it. */
  onChanged: (elementId: string) => void
  onFailed: (message: string) => void
  /** The server answered; a notice that it is sent again is out of date. */
  onSent: () => void
  onBusyChange: (isBusy: boolean) => void
}

type StepInput = {
  scoreVersion: number
  /** Whether a new change was made since the undo or redo was asked for. */
  isOutdated: () => boolean
}

type StepRequest = {
  step: (input: StepInput) => Promise<void>
  isOutdated: () => boolean
  /** Whether an answer may have got lost. */
  wasUnreachable: boolean
}

type Attempt = StepRequest & { scoreVersion: number }

export class NoteUndo {
  private undone: UndoneNote[] = []
  /** How many new changes were made: an answer from before the latest one is out of date. */
  private changeCount = 0
  private events: NoteUndoEvents
  private readonly addStep: (run: () => Promise<void>) => void

  constructor({
    events,
    addStep,
  }: {
    events: NoteUndoEvents
    addStep: (run: () => Promise<void>) => void
  }) {
    this.events = events
    this.addStep = addStep
  }

  /** The callbacks of the latest render. */
  listen(events: NoteUndoEvents): void {
    this.events = events
  }

  undo(): void {
    this.run(async ({ scoreVersion, isOutdated }) => {
      const note = await this.events.undo({ scoreVersion })
      if (!isOutdated()) {
        this.undone.push(note)
        this.events.onChanged(note.element_id)
      }
    })
  }

  redo(): void {
    this.run(async ({ scoreVersion, isOutdated }) => {
      const note = this.undone.at(-1)
      if (note === undefined || isOutdated()) {
        return
      }
      const { element_id: elementId, restored: expected, undone: replacement } = note
      try {
        await this.events.redo({ elementId, scoreVersion, expected, replacement })
      } catch (error) {
        // Refused for good, it would be refused at every further try.
        const isRefusedForGood =
          error instanceof ApiRequestError && error.code !== VERSION_CONFLICT_CODE
        if (isRefusedForGood) {
          this.undone = []
        }
        throw error
      }
      this.undone.pop()
      if (!isOutdated()) {
        this.events.onChanged(elementId)
      }
    })
  }

  /** A new change leaves nothing to redo. */
  recordNewChange(): void {
    this.changeCount += 1
    this.undone = []
  }

  private run(step: (input: StepInput) => Promise<void>): void {
    const changeCountWhenAsked = this.changeCount
    const isOutdated = () => this.changeCount !== changeCountWhenAsked
    this.addStep(() => this.runNow({ step, isOutdated }))
  }

  private async runNow({
    step,
    isOutdated,
  }: {
    step: (input: StepInput) => Promise<void>
    isOutdated: () => boolean
  }): Promise<void> {
    this.events.onBusyChange(true)
    try {
      await this.send({ step, isOutdated, wasUnreachable: false })
      // Again, to show the score the step made.
      await this.events.reload()
    } catch (error) {
      const isRefusal = error instanceof ApiRequestError
      this.events.onFailed(isRefusal ? error.message : 'That did not work. Press the keys again.')
    }
    this.events.onBusyChange(false)
  }

  /** A step refused because the score changed, e.g. by a check, is tried once more. */
  private async send(request: StepRequest): Promise<void> {
    const scoreVersion = await this.events.reload()
    const attempt = { ...request, scoreVersion }
    try {
      await this.sendUntilReached(attempt)
    } catch (error) {
      const isConflict = error instanceof ApiRequestError && error.code === VERSION_CONFLICT_CODE
      // After a lost answer a conflict can mean the step is made: do not make it twice.
      if (!isConflict || attempt.wasUnreachable) {
        throw error
      }
      await this.sendUntilReached({ ...attempt, scoreVersion: await this.events.reload() })
    }
    this.events.onSent()
  }

  /**
   * A step that did not reach the server is sent again on the same score version: had the server
   * made it and only the answer got lost, it refuses the repeat instead of undoing twice.
   */
  private async sendUntilReached(attempt: Attempt): Promise<void> {
    const { step, isOutdated, scoreVersion } = attempt
    for (;;) {
      try {
        await step({ scoreVersion, isOutdated })
        return
      } catch (error) {
        if (error instanceof ApiRequestError) {
          throw error
        }
        attempt.wasUnreachable = true
        this.events.onFailed(NOT_SAVED_NOTICE)
        await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MILLISECONDS))
      }
    }
  }
}
