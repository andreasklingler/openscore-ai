import { useEffect, useEffectEvent } from 'react'

import { isTypingTarget } from './reviewShortcuts.ts'

/** Ctrl+Z (or Cmd+Z) takes back the last change, Ctrl+Y makes it again. */
export function useUndoKeys({ undo, redo }: { undo: () => void; redo: () => void }): void {
  const onKeyDown = useEffectEvent((event: KeyboardEvent) => {
    const hasCommandKey = event.ctrlKey || event.metaKey
    const hasOtherKey = event.altKey || event.shiftKey
    // A held key would take back change after change.
    const isSinglePress = !event.repeat
    const isUndoShortcut = hasCommandKey && !hasOtherKey && isSinglePress
    if (!isUndoShortcut || isTypingTarget(event.target)) {
      return
    }
    const key = event.key.toLowerCase()
    if (key === 'z') {
      event.preventDefault()
      undo()
    }
    if (key === 'y') {
      event.preventDefault()
      redo()
    }
  })

  useEffect(() => {
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])
}
