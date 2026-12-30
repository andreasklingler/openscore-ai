import type { JobResponse, PieceResponse } from '../../api/apiClient.ts'
import { describeChoir, instrumentNames } from './pieceText.ts'

export const NOTES_LEFT_FILTER = 'Notes left'

/** A job and, once the library has loaded, what is known about its piece. */
export type LibraryEntry = {
  job: JobResponse
  piece: PieceResponse | undefined
}

/** The filters a piece belongs under: its choir, instruments and tags, and open notes. */
export function filtersOfEntry({ job, piece }: LibraryEntry): string[] {
  const filters: string[] = []
  if (piece !== undefined) {
    const choir = describeChoir(piece)
    if (choir !== '') {
      filters.push(choir)
    }
    filters.push(...instrumentNames(piece).map((name) => `With ${name.toLowerCase()}`))
    filters.push(...piece.tags)
  }
  const hasNotesLeft = job.coloured_note_count !== null && job.coloured_note_count > 0
  if (hasNotesLeft) {
    filters.push(NOTES_LEFT_FILTER)
  }
  return filters
}

/** Whether every word of the search is in the title, composer, first words or file name. */
export function matchesSearch({ job, piece }: LibraryEntry, search: string): boolean {
  const searchedTexts = [job.upload_file_name, piece?.title, piece?.composer, piece?.first_words]
  const searchedText = searchedTexts.filter(Boolean).join(' ').toLowerCase()
  const searchedWords = search.toLowerCase().split(/\s+/)
  return searchedWords.every((word) => searchedText.includes(word))
}
