/** "Page 2 could not be read and will be missing from the export.", said beside the downloads. */
export function describeMissingPages(failedPageNumbers: readonly number[]): string {
  if (failedPageNumbers.length === 1) {
    return `Page ${failedPageNumbers[0]} could not be read and will be missing from the export.`
  }
  return `Pages ${failedPageNumbers.join(', ')} could not be read and will be missing from the export.`
}
