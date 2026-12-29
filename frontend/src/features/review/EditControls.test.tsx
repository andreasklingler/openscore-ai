import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { EditControls } from './EditControls.tsx'
import { NOT_SAVED_NOTICE, type NoteCorrections } from './noteQueueTypes.ts'

function correctionsWith(state: Pick<NoteCorrections, 'isSaving' | 'errorMessage'>) {
  return {
    ...state,
    isStepRunning: false,
    readingOf: (place) => place.reading,
    pressKey: () => false,
    confirm: () => undefined,
    markAsSheetMistake: () => undefined,
    isBeingMarked: () => false,
    syllableOf: () => '',
    changeSyllable: () => undefined,
    undo: () => undefined,
    redo: () => undefined,
  } satisfies NoteCorrections
}

describe('EditControls', () => {
  it.each([
    { isSaving: false, errorMessage: null, shown: 'Saved' },
    { isSaving: true, errorMessage: null, shown: 'Saving…' },
    { isSaving: true, errorMessage: NOT_SAVED_NOTICE, shown: 'Not saved' },
  ])('says $shown', ({ shown, ...state }) => {
    render(<EditControls slot={document.body} legend={null} corrections={correctionsWith(state)} />)

    expect(screen.getByText(shown)).toBeInTheDocument()
  })
})
