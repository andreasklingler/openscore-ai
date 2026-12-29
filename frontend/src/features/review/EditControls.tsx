import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

import { Button } from '../../components/Button.tsx'
import { NOT_SAVED_NOTICE, type NoteCorrections } from './noteQueueTypes.ts'

function describeSaveState({ isSaving, errorMessage }: NoteCorrections): string {
  // Set for every change the server could not be reached with.
  if (errorMessage === NOT_SAVED_NOTICE) {
    return 'Not saved'
  }
  return isSaving ? 'Saving…' : 'Saved'
}

type EditControlsProps = {
  /** The place in the page's header; null until the header is there. */
  slot: HTMLElement | null
  legend: ReactNode
  corrections: NoteCorrections
}

/**
 * Puts into the header: the legend of the colours, whether the changes of the score are saved,
 * and the buttons to take one back or make it again.
 */
export function EditControls({ slot, legend, corrections }: EditControlsProps) {
  if (slot === null) {
    return null
  }
  return createPortal(
    <>
      {legend}
      <span>{describeSaveState(corrections)}</span>
      <Button variant="secondary" aria-keyshortcuts="Control+Z" onClick={corrections.undo}>
        Undo
      </Button>
      <Button variant="secondary" aria-keyshortcuts="Control+Y" onClick={corrections.redo}>
        Redo
      </Button>
    </>,
    slot,
  )
}
