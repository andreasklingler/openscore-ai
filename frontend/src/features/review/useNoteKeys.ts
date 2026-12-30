import { useEffect, useEffectEvent } from 'react'

import { barActionOfKey } from './barKeys.ts'
import { keyNameOf, WORDS_KEY } from './keyName.ts'
import { isRemoveOrInsertKey } from './noteRemoveAndInsert.ts'
import { isTypingTarget } from './reviewShortcuts.ts'
import { articulationOfKey } from './useArticulations.ts'
import { isSpannerToggleKey } from './useSpanners.ts'

/** Keys that add or remove a note or a bar. */
function isStructureKey(keyName: string): boolean {
  return isRemoveOrInsertKey(keyName) || barActionOfKey(keyName) !== undefined
}

/** Enter on a focused button or link presses it, not the note. */
function isControl(target: EventTarget | null): boolean {
  const controls = 'button, a, select, summary, [role="button"]'
  return target instanceof Element && target.closest(controls) !== null
}

/**
 * Offer key presses to the pinned note first: a key it uses does not scroll the page or act as a
 * review shortcut, so `a` enters the note A while a note is open.
 */
export function useNoteKeys(pressKey: (key: string) => boolean): void {
  const offerKey = useEffectEvent((event: KeyboardEvent) => {
    // AltGr, which some keyboards need for some signs, counts as Alt.
    const hasAltKey = !event.getModifierState('AltGraph') && event.altKey
    const keyName = keyNameOf(event)
    // Other keys with Alt stay the browser's.
    const isOtherAltKey = hasAltKey && keyName !== WORDS_KEY
    // A held key would remove or insert note after note.
    const isEnter = event.key === 'Enter'
    const isToggle = articulationOfKey(event.key) !== undefined || isSpannerToggleKey(keyName)
    const isHeldOnceOnlyKey = event.repeat && (isEnter || isToggle || isStructureKey(keyName))
    const isPressingAControl = isEnter && isControl(event.target)
    const isForTheNote = !isOtherAltKey && !isHeldOnceOnlyKey && !isPressingAControl
    if (!isForTheNote || isTypingTarget(event.target)) {
      return
    }
    if (pressKey(keyName)) {
      event.preventDefault()
      event.stopPropagation()
    }
  })

  useEffect(() => {
    window.addEventListener('keydown', offerKey, true)
    return () => window.removeEventListener('keydown', offerKey, true)
  }, [])
}
