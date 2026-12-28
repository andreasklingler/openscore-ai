/** Send the change an undo took back once more. */
import { insertNote, markSheetMistake, removeNote } from '../../api/noteShapes.ts'
import { correctNote, type UndoneNote } from '../../api/review.ts'

export async function redoNote({
  jobId,
  note,
  scoreVersion,
}: {
  jobId: string
  note: UndoneNote
  scoreVersion: number
}): Promise<void> {
  const target = { jobId, elementId: note.element_id, scoreVersion }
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
