import { useEffect, useEffectEvent } from 'react'

/** Where Space already does something: typing, ticking a box or pressing a button. */
const ELEMENTS_THAT_USE_SPACE =
  'input, textarea, select, button, summary, a, [contenteditable], [role="button"], [role="tab"]'

/**
 * Call `onPress` when Space is pressed on the page itself, as in MuseScore. With `null`, Space
 * is left alone.
 */
export function usePlayKey(onPress: (() => void) | null): void {
  const onKeyDown = useEffectEvent((event: KeyboardEvent) => {
    const hasModifier = event.altKey || event.ctrlKey || event.metaKey || event.shiftKey
    const isPlainSpacePress = event.key === ' ' && !hasModifier && !event.repeat
    if (onPress === null || !isPlainSpacePress) {
      return
    }
    const target = event.target
    if (target instanceof Element && target.closest(ELEMENTS_THAT_USE_SPACE) !== null) {
      return
    }
    // Space would otherwise scroll the page.
    event.preventDefault()
    onPress()
  })

  useEffect(() => {
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])
}
