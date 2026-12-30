import { fireEvent, renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { useUndoKeys } from './useUndoKeys.ts'

describe('useUndoKeys', () => {
  it('undoes with Ctrl+Z and redoes with Ctrl+Y', () => {
    const keys = { undo: vi.fn(), redo: vi.fn() }
    renderHook(() => useUndoKeys(keys))

    fireEvent.keyDown(window, { key: 'z', ctrlKey: true })
    fireEvent.keyDown(window, { key: 'y', ctrlKey: true })
    fireEvent.keyDown(window, { key: 'z', ctrlKey: true, repeat: true })

    expect(keys.undo).toHaveBeenCalledTimes(1)
    expect(keys.redo).toHaveBeenCalledTimes(1)
  })

  it('redoes with Ctrl+Shift+Z too', () => {
    const keys = { undo: vi.fn(), redo: vi.fn() }
    renderHook(() => useUndoKeys(keys))

    fireEvent.keyDown(window, { key: 'Z', ctrlKey: true, shiftKey: true })

    expect(keys.redo).toHaveBeenCalledTimes(1)
    expect(keys.undo).not.toHaveBeenCalled()
  })
})
