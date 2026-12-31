import { type RefObject, useEffect, useEffectEvent } from 'react'

import { hasMoved, type PointedNote } from './pointedNote.ts'
import { isTypingTarget } from './reviewShortcuts.ts'

type BoxDismissal = {
  /** A click inside this area is left to the area itself. */
  areaRef: RefObject<HTMLElement | null>
  /** The note of the open box. */
  note: PointedNote | null
  onDismiss: () => void
}

/** Close the box on a click elsewhere, on Escape, which drops what is typed, and on a scroll that would leave it behind. */
export function useBoxDismissal({ areaRef, note, onDismiss }: BoxDismissal): void {
  const dismissOnClickElsewhere = useEffectEvent((event: MouseEvent) => {
    const isInArea = event.target instanceof Node && areaRef.current?.contains(event.target)
    // The player bar plays from the note of the box, which therefore stays.
    const isOnPlayerBar =
      event.target instanceof Element && event.target.closest('[data-keeps-note-box]') !== null
    const isKeepingClick = isInArea || isOnPlayerBar
    if (!isKeepingClick) {
      onDismiss()
    }
  })
  const dismissOnEscape = useEffectEvent((event: KeyboardEvent) => {
    if (event.key === 'Escape') {
      onDismiss()
    }
  })
  // Closing would throw away what is being typed in the box.
  const dismissOnScroll = useEffectEvent(() => {
    const focused = document.activeElement
    const isTypingInArea = isTypingTarget(focused) && areaRef.current?.contains(focused)
    // Stepping to a note out of view scrolls to it before its box is placed.
    const area = areaRef.current
    const isLeftBehind = area !== null && note !== null && hasMoved({ area, note })
    if (!isTypingInArea && isLeftBehind) {
      onDismiss()
    }
  })

  useEffect(() => {
    window.addEventListener('click', dismissOnClickElsewhere, true)
    window.addEventListener('keydown', dismissOnEscape)
    window.addEventListener('scroll', dismissOnScroll, true)
    return () => {
      window.removeEventListener('click', dismissOnClickElsewhere, true)
      window.removeEventListener('keydown', dismissOnEscape)
      window.removeEventListener('scroll', dismissOnScroll, true)
    }
  }, [])
}
