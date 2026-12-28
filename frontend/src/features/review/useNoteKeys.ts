import { useEffect, useEffectEvent } from 'react'

import { isTypingTarget } from './reviewShortcuts.ts'

/**
 * Offer key presses to the pinned note first: a key it uses does not scroll the page or act as a
 * review shortcut, so `n` means natural while a note is open.
 */
export function useNoteKeys(pressKey: (key: string) => boolean): void {
  const offerKey = useEffectEvent((event: KeyboardEvent) => {
    // AltGr, which some keyboards need for `#`, counts as Ctrl and Alt.
    const isAltGraph = event.getModifierState('AltGraph')
    const hasModifier = !isAltGraph && (event.altKey || event.ctrlKey || event.metaKey)
    if (hasModifier || isTypingTarget(event.target)) {
      return
    }
    if (pressKey(event.key)) {
      event.preventDefault()
      event.stopPropagation()
    }
  })

  useEffect(() => {
    window.addEventListener('keydown', offerKey, true)
    return () => window.removeEventListener('keydown', offerKey, true)
  }, [])
}
