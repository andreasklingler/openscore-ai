import { describe, expect, it } from 'vitest'

import { reviewShortcutOfKeyPress, type ShortcutKeyPress } from './reviewShortcuts.ts'

function keyPress(overrides: Partial<ShortcutKeyPress>): ShortcutKeyPress {
  return {
    key: 'a',
    altKey: false,
    ctrlKey: false,
    metaKey: false,
    repeat: false,
    target: document.body,
    ...overrides,
  }
}

describe('reviewShortcutOfKeyPress', () => {
  it.each([
    ['a', 'accept'],
    ['K', 'keep'],
    ['n', 'next_issue'],
    ['P', 'previous_issue'],
  ] as const)('maps the key %s to %s', (key, expectedShortcut) => {
    expect(reviewShortcutOfKeyPress(keyPress({ key }))).toBe(expectedShortcut)
  })

  it('ignores other keys', () => {
    expect(reviewShortcutOfKeyPress(keyPress({ key: 'x' }))).toBeNull()
  })

  it.each([{ altKey: true }, { ctrlKey: true }, { metaKey: true }, { repeat: true }])(
    'ignores a key press with %o',
    (modifier) => {
      expect(reviewShortcutOfKeyPress(keyPress(modifier))).toBeNull()
    },
  )

  it('ignores typing into a text field', () => {
    const textField = document.createElement('input')

    expect(reviewShortcutOfKeyPress(keyPress({ target: textField }))).toBeNull()
  })
})
