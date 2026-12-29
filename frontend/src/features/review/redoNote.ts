/** Send the change an undo took back once more. */
import { insertNote, markSheetMistake, removeNote, setSyllable } from '../../api/noteShapes.ts'
import { correctNote, type UndoneNote } from '../../api/review.ts'

/** The undone changes that can be made again. */
export type RedoableNote = Exclude<UndoneNote, { kind: 'put_back' }>

export async function redoNote({
  jobId,
  note,
  scoreVersion,
}: {
  jobId: string
  note: RedoableNote
  scoreVersion: number
}): Promise<void> {
  const target = { jobId, elementId: note.element_id, scoreVersion }
  if (note.kind === 'syllable') {
    const { restored_syllable: expectedSyllable, undone_syllable: syllable } = note
    return setSyllable({ ...target, expected: note.restored, expectedSyllable, syllable })
  }
  if (note.kind === 'marked') {
    return markSheetMistake({ ...target, expected: note.restored })
  }
  if (note.kind === 'removed') {
    return removeNote({ ...target, expected: note.restored })
  }
  if (note.kind === 'inserted') {
    return insertNote({ ...target, expected: note.restored, content: note.content })
  }
  return correctNote({ ...target, expected: note.restored, replacement: note.undone })
}
