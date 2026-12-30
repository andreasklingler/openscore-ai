/** Send the change an undo took back once more. */
import { changeBars } from '../../api/barChanges.ts'
import {
  addChordNote,
  insertNote,
  markSheetMistake,
  removeNote,
  setArticulations,
  setSyllable,
} from '../../api/noteShapes.ts'
import {
  setDynamic,
  setKeySignature,
  setRepeatSigns,
  setSpanner,
  setTimeSignature,
  setWords,
} from '../../api/noteSigns.ts'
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
  if (note.kind === 'syllable') {
    const { verse_number: verseNumber, undone_syllable: syllable } = note
    const change = { ...target, expected: note.restored, verseNumber, syllable }
    return setSyllable({ ...change, expectedSyllable: note.restored_syllable })
  }
  if (note.kind === 'articulations') {
    const { restored_articulations: expectedArticulations, undone_articulations: articulations } =
      note
    const change = { ...target, expected: note.restored, expectedArticulations, articulations }
    return setArticulations(change)
  }
  if (note.kind === 'dynamic') {
    const { restored_dynamic: expectedDynamic, undone_dynamic: dynamic } = note
    return setDynamic({ ...target, expected: note.restored, expectedDynamic, dynamic })
  }
  if (note.kind === 'words') {
    const { restored_words: expectedWords, undone_words: words } = note
    return setWords({ ...target, expected: note.restored, expectedWords, words })
  }
  if (note.kind === 'repeat_signs') {
    const { restored_repeat_marks: expectedSigns, undone_repeat_marks: signs } = note
    return setRepeatSigns({ ...target, expected: note.restored, expectedSigns, signs })
  }
  if (note.kind === 'time_signature') {
    const { restored_time_signature: expectedTimeSignature } = note
    const change = { ...target, expected: note.restored, expectedTimeSignature }
    return setTimeSignature({ ...change, timeSignature: note.undone_time_signature })
  }
  if (note.kind === 'key_signature') {
    const { restored_key_fifths: expectedFifths, undone_key_fifths: fifths } = note
    return setKeySignature({ ...target, expected: note.restored, expectedFifths, fifths })
  }
  if (note.kind === 'bars') {
    return changeBars({ ...target, expected: note.restored, action: note.action })
  }
  if (note.kind === 'spanner') {
    const change = { ...target, expected: note.restored, spannerKind: note.spanner_kind }
    const expectedEndElementId = note.restored_end_element_id
    return setSpanner({
      ...change,
      expectedEndElementId,
      endElementId: note.undone_end_element_id,
    })
  }
  if (note.kind === 'marked') {
    return markSheetMistake({ ...target, expected: note.restored })
  }
  if (note.kind === 'chord_note') {
    return addChordNote({ ...target, expected: note.restored, pitch: note.pitch })
  }
  if (note.kind === 'removed') {
    return removeNote({ ...target, expected: note.restored })
  }
  if (note.kind === 'inserted') {
    return insertNote({ ...target, expected: note.restored, content: note.content })
  }
  return correctNote({ ...target, expected: note.restored, replacement: note.undone })
}
