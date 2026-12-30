import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { EditControls } from './EditControls.tsx'
import type { NoteCorrections } from './noteQueueTypes.ts'

function correctionsWith(state: Pick<NoteCorrections, 'isSaving' | 'isNotSaved'>) {
  return {
    ...state,
    errorMessage: null,
    isStepRunning: false,
    readingOf: (place) => place.reading,
    pressKey: () => false,
    confirm: () => undefined,
    markAsSheetMistake: () => undefined,
    isBeingMarked: () => false,
    syllableOf: () => '',
    changeSyllable: () => undefined,
    articulationsOf: () => [],
    toggleArticulation: () => undefined,
    dynamicOf: () => null,
    changeDynamic: () => undefined,
    wordsOf: () => '',
    changeWords: () => undefined,
    repeatSignsOf: () => ({ starts_repeat: false, ends_repeat: false, ending_numbers: [] }),
    changeRepeatSigns: () => undefined,
    timeSignatureOf: () => null,
    changeTimeSignature: () => undefined,
    keyFifthsOf: () => null,
    changeKeySignature: () => undefined,
    changeBar: () => undefined,
    spannerEndOf: () => null,
    changeSpanner: () => undefined,
    undo: () => undefined,
    redo: () => undefined,
  } satisfies NoteCorrections
}

describe('EditControls', () => {
  it.each([
    { isSaving: false, isNotSaved: false, shown: 'Saved' },
    { isSaving: true, isNotSaved: false, shown: 'Saving…' },
    { isSaving: true, isNotSaved: true, shown: 'Not saved' },
  ])('says $shown', ({ shown, ...state }) => {
    render(<EditControls slot={document.body} legend={null} corrections={correctionsWith(state)} />)

    expect(screen.getByText(shown)).toBeInTheDocument()
  })
})
