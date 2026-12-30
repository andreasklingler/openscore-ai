import { useEffect, useEffectEvent } from 'react'

import { isTypingTarget } from './reviewShortcuts.ts'

/** Ctrl+Z (or Cmd+Z) takes back the last change, Ctrl+Shift+Z or Ctrl+Y makes it again. */
export function useUndoKeys({ undo, redo }: { undo: () => void; redo: () => void }): void {
  const onKeyDown = useEffectEvent((event: KeyboardEvent) => {
    const hasCommandKey = event.ctrlKey || event.metaKey
    // A held key would take back change after change.
    const isSinglePress = !event.repeat
    const isUndoShortcut = hasCommandKey && !event.altKey && isSinglePress
    if (!isUndoShortcut || isTypingTarget(event.target)) {
      return
    }
    const key = event.key.toLowerCase()
    const isUndo = key === 'z' && !event.shiftKey
    const isRedo = (key === 'z' && event.shiftKey) || (key === 'y' && !event.shiftKey)
    if (isUndo) {
      event.preventDefault()
      undo()
    }
    if (isRedo) {
      event.preventDefault()
      redo()
    }
  })

  useEffect(() => {
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])
}
