/** As `ALLOWED_ENDING_NUMBERS` of the backend. */
const HIGHEST_ENDING_NUMBER = 8

/** `1` or `2, 3` as ending numbers; none for an empty text, null for anything else. */
export function endingNumbersOf(typed: string): number[] | null {
  const words = typed.split(/[\s,.]+/).filter((word) => word !== '')
  const numbers = words.map(Number)
  const areEndings = numbers.every(
    (number) => Number.isInteger(number) && number >= 1 && number <= HIGHEST_ENDING_NUMBER,
  )
  return areEndings ? [...new Set(numbers)].sort((first, second) => first - second) : null
}
