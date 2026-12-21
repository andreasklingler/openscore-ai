type ProgressCounts = {
  doneCount: number
  totalCount: number
}

/**
 * How far along `doneCount` of `totalCount` is, in percent from 0 to 100. Nothing to do counts
 * as done (100), so "0 of 0 issues decided" shows a full bar. Counts outside the range are clamped.
 */
export function progressPercent({ doneCount, totalCount }: ProgressCounts): number {
  if (totalCount <= 0) {
    return 100
  }
  const percent = (doneCount / totalCount) * 100
  return Math.min(100, Math.max(0, percent))
}
