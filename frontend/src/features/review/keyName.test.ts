import { describe, expect, it } from 'vitest'

import { keyNameOf } from './keyName.ts'

describe('keyNameOf', () => {
  it.each([
    { press: { key: 'a' }, name: 'a' },
    { press: { key: 'ArrowUp', ctrlKey: true }, name: 'Ctrl+ArrowUp' },
    { press: { key: 'L', metaKey: true }, name: 'Ctrl+l' },
    { press: { key: 'Delete', shiftKey: true }, name: 'Shift+Delete' },
    { press: { key: 'S', shiftKey: true }, name: 'S' },
    { press: { key: 'A' }, name: 'a' },
    { press: { key: 'A', shiftKey: true }, name: 'Shift+A' },
    { press: { key: 'T', code: 'KeyT', altKey: true, shiftKey: true }, name: 'Alt+Shift+T' },
  ])('names $name', ({ press, name }) => {
    expect(keyNameOf(new KeyboardEvent('keydown', press))).toBe(name)
  })
})
