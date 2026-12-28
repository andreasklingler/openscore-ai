import { type RefObject, useEffect, useEffectEvent } from 'react'

type BoxDismissal = {
  /** A click inside this area is left to the area itself. */
  areaRef: RefObject<HTMLElement | null>
  onDismiss: () => void
}

/** Close the box on a click elsewhere, on Escape, and on a scroll that would leave it behind. */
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
  const dismissOnScroll = useEffectEvent(() => onDismiss())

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
