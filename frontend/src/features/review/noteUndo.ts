/** Undo and redo of the user's corrections, one after another and after every save. */
import { ApiRequestError } from '../../api/apiRequestError.ts'
import type { NoteCorrection, UndoneNote } from '../../api/review.ts'
import { trackSave, whenNotesAreSaved } from './noteSaveQueue.ts'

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

export class NoteUndo {
  private undone: UndoneNote[] = []
  private runningCount = 0
  private events: NoteUndoEvents

  constructor(events: NoteUndoEvents) {
    this.events = events
  }

  /** The callbacks of the latest render. */
  listen(events: NoteUndoEvents): void {
    this.events = events
  }

  undo(): void {
    this.run(async (scoreVersion) => {
      const note = await this.events.undo({ scoreVersion })
      this.undone.push(note)
      this.events.onChanged(note.element_id)
    })
  }

  redo(): void {
    this.run(async (scoreVersion) => {
      const note = this.undone.at(-1)
      if (note === undefined) {
        return
      }
      const { element_id: elementId, restored: expected, undone: replacement } = note
      await this.events.redo({ elementId, scoreVersion, expected, replacement })
      this.undone.pop()
      this.events.onChanged(elementId)
    })
  }

  /** A new change leaves nothing to redo. */
  forgetUndone(): void {
    this.undone = []
  }

  private run(step: (scoreVersion: number) => Promise<void>): void {
    const earlierSaves = whenNotesAreSaved()
    trackSave(earlierSaves.then(() => this.runNow(step)))
  }

  private async runNow(step: (scoreVersion: number) => Promise<void>): Promise<void> {
    this.runningCount += 1
    this.events.onBusyChange(true)
    try {
      await step(await this.events.reload())
      await this.events.reload()
    } catch (error) {
      const isRefusal = error instanceof ApiRequestError
      this.events.onFailed(isRefusal ? error.message : NOT_REACHED_MESSAGE)
    }
    this.runningCount -= 1
    this.events.onBusyChange(this.runningCount > 0)
  }
}
