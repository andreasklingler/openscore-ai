import type { ReviewIssueResponse } from '../../api/apiClient.ts'

/** The parts that the open issues are about, each once, in the order of the issues. */
export function partNamesOfIssues(openIssues: readonly ReviewIssueResponse[]): string[] {
  const partNames = openIssues.map((issue) => issue.part_name ?? null)
  return [...new Set(partNames.filter((partName) => partName !== null))]
}

export type PartFilterInput = {
  openIssues: readonly ReviewIssueResponse[]
  /** The chosen part, or `null` for all parts. */
  partName: string | null
}

/**
 * The issues shown for the chosen part: its own, and those about no part (a page or the whole
 * score), which concern every part. A part without open issues shows all issues again.
 */
export function issuesOfPart({
  openIssues,
  partName,
}: PartFilterInput): readonly ReviewIssueResponse[] {
  if (partName === null || !partNamesOfIssues(openIssues).includes(partName)) {
    return openIssues
  }
  return openIssues.filter((issue) => (issue.part_name ?? partName) === partName)
}
