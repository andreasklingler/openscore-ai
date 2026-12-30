/** MuseScore's Insert (a bar before this one) and Ctrl+Delete (remove the bar). */
import type { BarAction } from '../../api/barChanges.ts'

const ACTION_OF_KEY: ReadonlyMap<string, BarAction> = new Map([
  ['Insert', 'insert_before'],
  ['Ctrl+Delete', 'remove'],
])

export function barActionOfKey(key: string): BarAction | undefined {
  return ACTION_OF_KEY.get(key)
}
