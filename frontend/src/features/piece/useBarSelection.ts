import { useState } from 'react'

import { type BarSelection, selectionAfterClick } from '../review/barSelection.ts'

/** The selected bars of the score and the voices they are limited to. */
export function useBarSelection() {
  const [bars, setBars] = useState<BarSelection | null>(null)
  const [partIds, setPartIds] = useState<readonly string[]>([])

  function clickBar({ barIndex, isRange }: { barIndex: number; isRange: boolean }): void {
    setBars((selection) => selectionAfterClick({ selection, barIndex, isRange }))
  }

  function clear(): void {
    setBars(null)
    setPartIds([])
  }

  return { bars, partIds, setPartIds, clickBar, clear }
}
