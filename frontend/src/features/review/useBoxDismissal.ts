import { type RefObject, useEffect, useEffectEvent } from 'react'

import { isTypingTarget } from './reviewShortcuts.ts'

type BoxDismissal = {
  /** A click inside this area is left to the area itself. */
  areaRef: RefObject<HTMLElement | null>
  onDismiss: () => void
}

/** Close the box on a click elsewhere, on Escape, which drops what is typed, and on a scroll that would leave it behind. */
export function useBoxDismissal({ areaRef, onDismiss }: BoxDismissal): void {
  const dismissOnClickElsewhere = useEffectEvent((event: MouseEvent) => {
    const isInArea = event.target instanceof Node && areaRef.current?.contains(event.target)
    if (!isInArea) {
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
    if (!isTypingInArea) {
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
