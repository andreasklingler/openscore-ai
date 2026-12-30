/** MuseScore's key for tempo words; its Ctrl+T for staff text opens a browser tab. */
export const WORDS_KEY = 'Alt+Shift+T'

/** Keys that mean something else with Shift held. */
const SHIFTED_KEYS: ReadonlySet<string> = new Set(['Delete', 'ArrowLeft', 'ArrowRight'])
/** The letters that name a step: A to G. */
const STEP_LETTER = /^[a-g]$/i

/**
 * How the note keys are named: the key itself, `Ctrl+ArrowUp`, `Shift+Delete`, `Shift+A` or
 * `Alt+Shift+T`.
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
  // Read by its place on the keyboard: with Alt, a Mac types another sign.
  if (event.altKey && event.shiftKey && event.code === 'KeyT') {
    return WORDS_KEY
  }
  if (STEP_LETTER.test(event.key)) {
    return event.shiftKey ? `Shift+${event.key.toUpperCase()}` : event.key.toLowerCase()
  }
  const hasShiftName = event.shiftKey && SHIFTED_KEYS.has(event.key)
  return hasShiftName ? `Shift+${event.key}` : event.key
}
