/** The letters that name a step: A to G. */
const STEP_LETTER = /^[a-g]$/i

/**
 * How the note keys are named: the key itself, `Ctrl+ArrowUp`, `Shift+Delete` or `Shift+A`.
 * A step letter is small without Shift, so Caps Lock enters notes too.
 */
export function keyNameOf(event: KeyboardEvent): string {
  // AltGr, which some keyboards need for some signs, counts as Ctrl and Alt.
  const isAltGraph = event.getModifierState('AltGraph')
  const hasCommandKey = !isAltGraph && (event.ctrlKey || event.metaKey)
  if (hasCommandKey) {
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key
    return `Ctrl+${key}`
  }
  if (STEP_LETTER.test(event.key)) {
    return event.shiftKey ? `Shift+${event.key.toUpperCase()}` : event.key.toLowerCase()
  }
  const isShiftDelete = event.shiftKey && event.key === 'Delete'
  return isShiftDelete ? 'Shift+Delete' : event.key
}
