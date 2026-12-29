/** Undo, redo, removals and insertions, one after another and after every save. */
import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { UndoneNote } from '../../api/review.ts'
import type { RedoableNote } from './redoNote.ts'
import { NOT_SAVED_NOTICE, type QueueStep, RETRY_DELAY_MILLISECONDS } from './noteQueueTypes.ts'

const VERSION_CONFLICT_CODE = 'score_version_conflict'

export type NoteStepEvents = {
  undo: (input: { scoreVersion: number }) => Promise<UndoneNote>
  /** Make an undone change again. */
  redo: (input: { note: RedoableNote; scoreVersion: number }) => Promise<void>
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
  onRefused: () => void
}

async function failureOf(send: () => Promise<void>): Promise<unknown> {
  try {
    await send()
    return null
  } catch (error) {
    return error
  }
}

export class NoteSteps {
  private undone: RedoableNote[] = []
  /** How many new changes were made: an answer from before the latest one is out of date. */
  private changeCount = 0
  private events: NoteStepEvents
  private readonly addStep: (step: QueueStep) => void

  constructor({ events, addStep }: { events: NoteStepEvents; addStep: (step: QueueStep) => void }) {
    this.events = events
    this.addStep = addStep
  }

  /** The callbacks of the latest render. */
  listen(events: NoteStepEvents): void {
    this.events = events
  }

  undo(): void {
    const step = async ({ scoreVersion, isOutdated }: StepInput) => {
      const note = await this.events.undo({ scoreVersion })
      if (!isOutdated()) {
        this.keepForRedo(note)
        this.events.onChanged(note.element_id)
      }
    }
    this.run({ step, onRefused: () => {}, isDroppedOnRefusal: true })
  }

  /** A put back bar has no redo, and an older one must not take its place. */
  private keepForRedo(note: UndoneNote): void {
    if (note.kind === 'put_back') {
      this.undone = []
      return
    }
    this.undone.push(note)
  }

  redo(): void {
    const step = async ({ scoreVersion, isOutdated }: StepInput) => {
      const note = this.undone.at(-1)
      if (note === undefined || isOutdated()) {
        return
      }
      await this.events.redo({ note, scoreVersion })
      this.undone.pop()
      if (!isOutdated()) {
        this.events.onChanged(note.element_id)
      }
    }
    // Refused for good, it would be refused at every further try.
    const onRefused = () => {
      this.undone = []
    }
    this.run({ step, onRefused, isDroppedOnRefusal: true })
  }

  /** A removal, insertion or confirmation: not joined with other changes, sent like an undo. */
  sendInOrder(
    send: (scoreVersion: number) => Promise<void>,
    { onRefused = () => {} }: { onRefused?: () => void } = {},
  ): void {
    this.recordNewChange()
    const step = ({ scoreVersion }: StepInput) => send(scoreVersion)
    // The user's own new change: a refusal of an earlier one must not throw it away.
    this.run({ step, onRefused, isDroppedOnRefusal: false })
  }

  /** A new change leaves nothing to redo. */
  recordNewChange(): void {
    this.changeCount += 1
    this.undone = []
  }

  private run({
    step,
    onRefused,
    isDroppedOnRefusal,
  }: Pick<StepRequest, 'step' | 'onRefused'> & { isDroppedOnRefusal: boolean }): void {
    const changeCountWhenAsked = this.changeCount
    const isOutdated = () => this.changeCount !== changeCountWhenAsked
    const run = () => this.runNow({ step, isOutdated, onRefused })
    this.addStep({ run, isDroppedOnRefusal })
  }

  private async runNow({ step, isOutdated, onRefused }: StepRequest): Promise<boolean> {
    this.events.onBusyChange(true)
    let isDone = true
    try {
      await this.send({ step, isOutdated })
      // Again, to show the score the step made.
      await this.events.reload()
    } catch (error) {
      isDone = false
      const isRefusal = error instanceof ApiRequestError
      if (isRefusal) {
        onRefused()
      }
      this.events.onFailed(isRefusal ? error.message : 'That did not work. Press the keys again.')
    }
    this.events.onBusyChange(false)
    return isDone
  }

  /** A step refused because the score changed, e.g. by a check, is tried once more. */
  private async send({ step, isOutdated }: Omit<StepRequest, 'onRefused'>): Promise<void> {
    const scoreVersion = await this.events.reload()
    const conflict = await this.sendUntilReached(() => step({ scoreVersion, isOutdated }))
    if (conflict !== null) {
      const newVersion = await this.events.reload()
      const secondConflict = await this.sendUntilReached(() =>
        step({ scoreVersion: newVersion, isOutdated }),
      )
      if (secondConflict !== null) {
        throw secondConflict
      }
    }
    this.events.onSent()
  }

  /**
   * A step that did not reach the server is sent again on the same score version: had the server
   * made it and only the answer got lost, it refuses the repeat instead of undoing twice.
   *
   * Returns a version conflict that is worth one more try, and throws every other refusal.
   */
  private async sendUntilReached(send: () => Promise<void>): Promise<ApiRequestError | null> {
    let wasUnreachable = false
    for (;;) {
      const failure = await failureOf(send)
      if (failure === null) {
        return null
      }
      const isConflict =
        failure instanceof ApiRequestError && failure.code === VERSION_CONFLICT_CODE
      // After a lost answer a conflict can mean the step is made: do not make it twice.
      if (isConflict && !wasUnreachable) {
        return failure
      }
      if (failure instanceof ApiRequestError) {
        throw failure
      }
      wasUnreachable = true
      this.events.onFailed(NOT_SAVED_NOTICE)
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MILLISECONDS))
    }
  }
}
