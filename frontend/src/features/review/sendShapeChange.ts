import { addChordNote, insertNote, removeNote } from '../../api/noteShapes.ts'
import type { NoteReading } from '../../api/review.ts'
import type { KeyEffect } from './currentNote.ts'
import type { NoteSteps } from './noteSteps.ts'

/** Send a key's change of which notes there are; other effects send nothing here. */
export function sendShapeChange({
  effect,
  target,
  noteSteps,
}: {
  effect: KeyEffect
  target: { jobId: string; elementId: string; expected: NoteReading }
  noteSteps: NoteSteps
}): void {
  if (effect.kind === 'removed') {
    noteSteps.sendInOrder((scoreVersion) => removeNote({ ...target, scoreVersion }))
  }
  if (effect.kind === 'chord_note') {
    const { pitch } = effect
    noteSteps.sendInOrder((scoreVersion) => addChordNote({ ...target, scoreVersion, pitch }))
  }
  if (effect.kind === 'inserted') {
    const { content } = effect
    noteSteps.sendInOrder((scoreVersion) => insertNote({ ...target, scoreVersion, content }))
  }
}
