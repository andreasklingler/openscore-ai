import { useEffect, useEffectEvent } from 'react'

import { type ReviewShortcut, reviewShortcutOfKeyPress } from './reviewShortcuts.ts'

/** Call `onShortcut` for each review shortcut the user presses anywhere on the page. */
export function useReviewShortcuts(onShortcut: (shortcut: ReviewShortcut) => void): void {
  const handleShortcut = useEffectEvent(onShortcut)
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent): void {
      const shortcut = reviewShortcutOfKeyPress(event)
      if (shortcut === null) {
        return
      }
      event.preventDefault()
      handleShortcut(shortcut)
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])
}
