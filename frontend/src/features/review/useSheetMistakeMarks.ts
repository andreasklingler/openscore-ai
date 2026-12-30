import { useState } from 'react'

import { markSheetMistake } from '../../api/noteShapes.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'

/** Marks of mistakes of the sheet, shown at once and saved behind. */
export function useSheetMistakeMarks({
  jobId,
  noteSteps,
}: {
  jobId: string
  noteSteps: NoteSteps
}) {
  const [markingIds, setMarkingIds] = useState<readonly string[]>([])

  function mark({ place, expected }: { place: NotePlace; expected: NoteReading }): void {
    const elementId = place.element_id
    setMarkingIds((ids) => [...ids, elementId])
    const target = { jobId, elementId, expected }
    const onRefused = () => setMarkingIds((ids) => ids.filter((id) => id !== elementId))
    noteSteps.sendInOrder((scoreVersion) => markSheetMistake({ ...target, scoreVersion }), {
      onRefused,
    })
  }

  return {
    mark,
    isBeingMarked: (elementId: string) => markingIds.includes(elementId),
    forgetAll: () => setMarkingIds([]),
  }
}
