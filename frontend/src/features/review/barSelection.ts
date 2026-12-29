/** A run of bars the user selected, counted from 0 in the order they are drawn. */
export type BarSelection = {
  /** The bar clicked first; a shift-click stretches the run from here. */
  anchorBar: number
  firstBar: number
  lastBar: number
}

export function selectionAfterClick({
  selection,
  barIndex,
  isRange,
}: {
  selection: BarSelection | null
  barIndex: number
  /** Whether Shift was held. */
  isRange: boolean
}): BarSelection {
  const anchorBar = isRange && selection !== null ? selection.anchorBar : barIndex
  return {
    anchorBar,
    firstBar: Math.min(anchorBar, barIndex),
    lastBar: Math.max(anchorBar, barIndex),
  }
}

/** Every selected bar, as drawn and counted from 0. */
export function barIndicesOf({ firstBar, lastBar }: BarSelection): number[] {
  return Array.from({ length: lastBar - firstBar + 1 }, (_, offset) => firstBar + offset)
}
