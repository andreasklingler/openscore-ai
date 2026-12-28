/** What a key does on the review screen. */
export type ReviewShortcut = 'accept' | 'keep' | 'next_issue' | 'previous_issue'

const SHORTCUTS_BY_KEY: Readonly<Record<string, ReviewShortcut>> = {
  a: 'accept',
  k: 'keep',
  n: 'next_issue',
  p: 'previous_issue',
}

const ELEMENTS_THAT_TAKE_TYPING: ReadonlySet<string> = new Set(['INPUT', 'TEXTAREA', 'SELECT'])

/** The parts of a key press that decide whether it is a shortcut. */
export type ShortcutKeyPress = Pick<
  KeyboardEvent,
  'key' | 'altKey' | 'ctrlKey' | 'metaKey' | 'repeat' | 'target'
>

export function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false
  }
  return ELEMENTS_THAT_TAKE_TYPING.has(target.tagName) || target.isContentEditable
}

/**
 * The shortcut of a key press: `A` accept, `K` keep, `N` / `P` next and previous issue.
 * Key presses with Ctrl, Alt or Meta, held-down repeats and typing into a field are none,
 * so browser shortcuts and text input keep working.
 */
export function reviewShortcutOfKeyPress(keyPress: ShortcutKeyPress): ReviewShortcut | null {
  if (keyPress.altKey || keyPress.ctrlKey || keyPress.metaKey || keyPress.repeat) {
    return null
  }
  if (isTypingTarget(keyPress.target)) {
    return null
  }
  return SHORTCUTS_BY_KEY[keyPress.key.toLowerCase()] ?? null
}
