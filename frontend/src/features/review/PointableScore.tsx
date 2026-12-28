import { type ReactNode, useEffect, useRef, useState } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { NoteBox } from './NoteBox.tsx'
import { type PointedNote, pointedNoteOf, reasonsFor } from './pointedNote.ts'
import { useNotePlaces } from './useReviewData.ts'

export const POINTING_DELAY_MILLISECONDS = 300

type OpenBox = {
  note: PointedNote
  /** A clicked box stays until a click elsewhere or Escape. */
  isPinned: boolean
}

type PointableScoreProps = {
  jobId: string
  scoreVersion: number
  openIssues: readonly ReviewIssueResponse[]
  /** The drawn score. */
  children: ReactNode
}

/** Pointing at a note of the drawn score shows it on the scan; a click keeps it shown. */
export function PointableScore({ jobId, scoreVersion, openIssues, children }: PointableScoreProps) {
  const [openBox, setOpenBox] = useState<OpenBox | null>(null)
  const pointingTimer = useRef<number | undefined>(undefined)
  const notePlacesQuery = useNotePlaces({ jobId, scoreVersion })

  function stopPointing(): void {
    window.clearTimeout(pointingTimer.current)
    setOpenBox((current) => (current?.isPinned ? current : null))
  }

  function pointAt(target: EventTarget): void {
    const note = pointedNoteOf(target)
    if (note === null) {
      return
    }
    window.clearTimeout(pointingTimer.current)
    pointingTimer.current = window.setTimeout(() => {
      setOpenBox((current) => (current?.isPinned ? current : { note, isPinned: false }))
    }, POINTING_DELAY_MILLISECONDS)
  }

  function pinAt(target: EventTarget): void {
    window.clearTimeout(pointingTimer.current)
    const note = pointedNoteOf(target)
    setOpenBox(note === null ? null : { note, isPinned: true })
  }

  useEffect(() => {
    // The box is placed in the window, so it would be left behind when something scrolls.
    function close(): void {
      window.clearTimeout(pointingTimer.current)
      setOpenBox(null)
    }
    function closeOnEscape(event: KeyboardEvent): void {
      if (event.key === 'Escape') {
        close()
      }
    }
    window.addEventListener('scroll', close, true)
    window.addEventListener('keydown', closeOnEscape)
    return () => {
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('keydown', closeOnEscape)
      window.clearTimeout(pointingTimer.current)
    }
  }, [])

  const place =
    notePlacesQuery.data?.find((notePlace) => notePlace.element_id === openBox?.note.elementId) ??
    null
  return (
    <div
      onMouseOver={(event) => pointAt(event.target)}
      onMouseOut={stopPointing}
      onClick={(event) => pinAt(event.target)}
    >
      {children}
      {openBox !== null && notePlacesQuery.data !== undefined && (
        <NoteBox
          jobId={jobId}
          note={openBox.note}
          place={place}
          reasons={reasonsFor({ note: openBox.note, openIssues })}
        />
      )}
    </div>
  )
}
