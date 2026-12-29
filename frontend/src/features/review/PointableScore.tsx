import { type ReactNode, useEffect, useRef, useState } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import type { NotePlace } from '../../api/review.ts'
import { EditControls } from './EditControls.tsx'
import { NoteBox, type NotePlaceState } from './NoteBox.tsx'
import styles from './NoteBox.module.css'
import { NoteEditLine } from './NoteEditLine.tsx'
import { issuesOf, type PointedNote, pointedNoteOf, reasonsFor } from './pointedNote.ts'
import { SYLLABLE_FIELD_ATTRIBUTE } from './SyllableField.tsx'
import { useBoxDismissal } from './useBoxDismissal.ts'
import { useNoteCorrections } from './useNoteCorrections.ts'
import { useNoteKeys } from './useNoteKeys.ts'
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

/** Whether there is a field: a rest has none. */
function focusSyllableField(area: HTMLElement | null): boolean {
  const field = area?.querySelector<HTMLInputElement>(`input[${SYLLABLE_FIELD_ATTRIBUTE}]`)
  field?.focus({ preventScroll: true })
  field?.select()
  return Boolean(field)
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

  function confirmNote({ note, place }: { note: PointedNote; place: NotePlace }): void {
    const issueIds = issuesOf({ note, openIssues }).map((issue) => issue.issue_id)
    corrections.confirm({ place, issueIds })
  }

  useNoteKeys((key) => {
    if (!openBox?.isPinned) {
      return false
    }
    const place = placeOf(openBox.note.elementId)
    const places = notePlacesQuery.data ?? []
    if (key === 'l') {
      return focusSyllableField(areaRef.current)
    }
    if (key === 'Enter' && place !== undefined) {
      confirmNote({ note: openBox.note, place })
      return true
    }
    return place !== undefined && corrections.pressKey({ place, places, key })
  })
  useUndoKeys({ undo: corrections.undo, redo: corrections.redo })
  useBoxDismissal({ areaRef, onDismiss: close })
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
          jobId={jobId}
          note={openBox.note}
          placeState={placeStateOf(openBox.note.elementId)}
          reasons={reasonsFor({ note: openBox.note, openIssues })}
        >
          <NoteEditLine
            place={placeOf(openBox.note.elementId)}
            isPinned={openBox.isPinned}
            corrections={corrections}
            isSheetMistake={sheetMistakeElementIds.includes(openBox.note.elementId)}
          />
        </NoteBox>
      )}
    </div>
  )
}
