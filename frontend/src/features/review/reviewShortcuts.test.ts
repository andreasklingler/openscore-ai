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
  it('ignores other keys', () => {
    expect(reviewShortcutOfKeyPress(keyPress({ key: 'x' }))).toBeNull()
  })

  it('ignores typing into a text field', () => {
    const textField = document.createElement('input')

    expect(reviewShortcutOfKeyPress(keyPress({ target: textField }))).toBeNull()
  })
})
