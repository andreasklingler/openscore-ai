import { useEffect, useEffectEvent } from 'react'

/** Where Space already does something: typing, ticking a box or pressing a button. */
const ELEMENTS_THAT_USE_SPACE =
  'input, textarea, select, button, summary, a, [contenteditable], [role="button"], [role="tab"]'

/** Call `onPress` when Space is pressed on the page itself, as in MuseScore. */
export function usePlayKey(onPress: () => void): void {
  const onKeyDown = useEffectEvent((event: KeyboardEvent) => {
    const hasModifier = event.altKey || event.ctrlKey || event.metaKey || event.shiftKey
    const isPlainSpacePress = event.key === ' ' && !hasModifier && !event.repeat
    if (!isPlainSpacePress) {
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
