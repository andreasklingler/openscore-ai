/** Undo and redo of the user's corrections, one after another and after every save. */
import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { NoteCorrection, UndoneNote } from '../../api/review.ts'

const NOT_REACHED_MESSAGE = 'The server was not reached. Press the keys again.'

export type NoteUndoEvents = {
  undo: (input: { scoreVersion: number }) => Promise<UndoneNote>
  redo: (correction: Omit<NoteCorrection, 'jobId'>) => Promise<void>
  /** Load the review again and return its score version. */
  reload: () => Promise<number>
  /** The note says something else now; forget what was shown for it. */
  onChanged: (elementId: string) => void
  onFailed: (message: string) => void
  onBusyChange: (isBusy: boolean) => void
}

type StepInput = {
  scoreVersion: number
  /** Whether a new change was made since the undo or redo was asked for. */
  isOutdated: () => boolean
}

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
      await this.events.redo({ elementId, scoreVersion, expected, replacement })
      this.undone.pop()
      this.events.onChanged(elementId)
    })
  }

  /** A new change leaves nothing to redo. */
  noteNewChange(): void {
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
      const scoreVersion = await this.events.reload()
      await step({ scoreVersion, isOutdated })
      // Again, to show the score the step made.
      await this.events.reload()
    } catch (error) {
      const isRefusal = error instanceof ApiRequestError
      this.events.onFailed(isRefusal ? error.message : NOT_REACHED_MESSAGE)
    }
    this.events.onBusyChange(false)
  }
}
