import type { ReviewStateResponse } from '../../api/apiClient.ts'

/** The score's metadata as read from the sheet; `null` where the sheet does not show it. */
type ScoreMetadata = Pick<ReviewStateResponse, 'title' | 'composer' | 'date_text'>

const METADATA_SEPARATOR = ' · '

/**
 * The line under the review heading: title, composer and date as written on the sheet, joined
 * in that order, leaving out what is not known. `null` when nothing is known.
 */
export function scoreMetadataLine({ title, composer, date_text }: ScoreMetadata): string | null {
  const trimmedValues = [title, composer, date_text].map((value) => value?.trim() ?? '')
  const knownValues = trimmedValues.filter((value) => value !== '')
  if (knownValues.length === 0) {
    return null
  }
  return knownValues.join(METADATA_SEPARATOR)
}
