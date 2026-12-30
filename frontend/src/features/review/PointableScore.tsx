import { type ReactNode, useContext, useEffect, useRef, useState } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import type { NotePlace } from '../../api/review.ts'
import { ListeningContext } from '../../lib/listeningContext.ts'
import { EditControls } from './EditControls.tsx'
import { NoteBox, type NotePlaceState } from './NoteBox.tsx'
import styles from './NoteBox.module.css'
import { NoteEditLine } from './NoteEditLine.tsx'
import { type PointedNote, pointedNoteOf, reasonsFor } from './pointedNote.ts'
import { useBoxDismissal } from './useBoxDismissal.ts'
import { useNoteCorrections } from './useNoteCorrections.ts'
import { useOpenNoteKeys } from './useOpenNoteKeys.ts'
import { useNotePlaces } from './useReviewData.ts'
import { useUndoKeys } from './useUndoKeys.ts'

export const POINTING_DELAY_MILLISECONDS = 300

type OpenBox = {
  note: PointedNote
  /** A clicked box stays until a click elsewhere or Escape. */
  isPinned: boolean
}

type PointableScoreProps = {
  jobId: string
  scoreVersion: number
  aiRevision: string
  openIssues: readonly ReviewIssueResponse[]
  /** Notes marked as wrong on the sheet itself. */
  sheetMistakeElementIds: readonly string[]
  /** How many changes were made outside the drawn score. */
  otherChangeCount: number
  /** Where in the page's header the save state, Undo and Redo go, after the legend. */
  headerSlot: HTMLElement | null
  legend: ReactNode
  /** The drawn score. */
  children: ReactNode
}

function isInNoteBox(target: EventTarget): boolean {
  return target instanceof Element && target.closest('[data-note-box]') !== null
}

/** Pointing at a note of the drawn score shows it on the scan; a click keeps it shown. */
export function PointableScore({
  jobId,
  scoreVersion,
  aiRevision,
  openIssues,
  sheetMistakeElementIds,
  otherChangeCount,
  headerSlot,
  legend,
  children,
}: PointableScoreProps) {
  const [openBox, setOpenBox] = useState<OpenBox | null>(null)
  const areaRef = useRef<HTMLDivElement>(null)
  const pointedElementId = useRef<string | null>(null)
  const pointingTimer = useRef<number | undefined>(undefined)
  const notePlacesQuery = useNotePlaces({ jobId, scoreVersion, aiRevision })
  const { chooseStartNote } = useContext(ListeningContext)
  const selectedElementId = openBox?.isPinned ? openBox.note.elementId : null
  useEffect(() => chooseStartNote(selectedElementId), [chooseStartNote, selectedElementId])

  function forgetPointing(): void {
    pointedElementId.current = null
    window.clearTimeout(pointingTimer.current)
  }

  function pointAt(target: EventTarget): void {
    const note = pointedNoteOf(target)
    if (note === null || note.elementId === pointedElementId.current) {
      return
    }
    forgetPointing()
    pointedElementId.current = note.elementId
    pointingTimer.current = window.setTimeout(() => {
      setOpenBox((current) => (current?.isPinned ? current : { note, isPinned: false }))
    }, POINTING_DELAY_MILLISECONDS)
  }

  function stopPointing(nextTarget: EventTarget | null): void {
    // Moving between head and stem leaves one shape of the note for another.
    const isStillOnTheNote = pointedNoteOf(nextTarget)?.elementId === pointedElementId.current
    if (pointedElementId.current !== null && isStillOnTheNote) {
      return
    }
    forgetPointing()
    setOpenBox((current) => (current?.isPinned ? current : null))
  }

  function pinAt(target: EventTarget): void {
    if (isInNoteBox(target)) {
      return
    }
    forgetPointing()
    const note = pointedNoteOf(target)
    setOpenBox(note === null ? null : { note, isPinned: true })
  }

  function close(): void {
    forgetPointing()
    setOpenBox(null)
  }

  const corrections = useNoteCorrections({
    jobId,
    scoreVersion,
    placesVersion: notePlacesQuery.isPlaceholderData ? 0 : scoreVersion,
    onRemoved: close,
    otherChangeCount,
  })

  function placeOf(elementId: string): NotePlace | undefined {
    return notePlacesQuery.data?.find((notePlace) => notePlace.element_id === elementId)
  }

  useOpenNoteKeys({
    pinned: openBox?.isPinned ? openBox.note : null,
    places: notePlacesQuery.data,
    openIssues,
    corrections,
    areaRef,
    onStep: (note) => setOpenBox({ note, isPinned: true }),
  })
  useUndoKeys({ undo: corrections.undo, redo: corrections.redo })
  useBoxDismissal({ areaRef, note: openBox?.note ?? null, onDismiss: close })
  useEffect(() => () => window.clearTimeout(pointingTimer.current), [])

  function placeStateOf(elementId: string): NotePlaceState {
    if (notePlacesQuery.isError) {
      return { kind: 'failed', onRetry: () => void notePlacesQuery.refetch() }
    }
    if (notePlacesQuery.data === undefined) {
      return { kind: 'loading' }
    }
    return { kind: 'loaded', place: placeOf(elementId) }
  }

  return (
    <div
      ref={areaRef}
      onMouseOver={(event) => pointAt(event.target)}
      onMouseOut={(event) => stopPointing(event.relatedTarget)}
      onClick={(event) => pinAt(event.target)}
    >
      <EditControls slot={headerSlot} legend={legend} corrections={corrections} />
      {children}
      {corrections.isStepRunning && (
        <p role="status" className={styles.alert}>
          Updating the score…
        </p>
      )}
      {corrections.errorMessage !== null && (
        <p role="alert" className={styles.alert}>
          {corrections.errorMessage}
        </p>
      )}
      {openBox !== null && (
        <NoteBox
          // Another note starts at the top of the box, with its scan in sight.
          key={openBox.note.elementId}
          jobId={jobId}
          note={openBox.note}
          isPinned={openBox.isPinned}
          placeState={placeStateOf(openBox.note.elementId)}
          reasons={reasonsFor({ note: openBox.note, openIssues })}
        >
          <NoteEditLine
            place={placeOf(openBox.note.elementId)}
            places={notePlacesQuery.data ?? []}
            isPinned={openBox.isPinned}
            corrections={corrections}
            isSheetMistake={sheetMistakeElementIds.includes(openBox.note.elementId)}
          />
        </NoteBox>
      )}
    </div>
  )
}
