/** What the upload form says about the picked files. */
export function describePickedFiles(files: File[]): string {
  if (files.length === 0) {
    return 'No file chosen'
  }
  return files.map((file) => file.name).join(', ')
}

/** What the upload button says while files are being sent. */
export function describeUploading({
  finishedCount,
  fileCount,
}: {
  finishedCount: number
  fileCount: number
}): string {
  if (fileCount === 1) {
    return 'Uploading…'
  }
  // The count reaches fileCount just before the upload ends.
  return `Uploading ${Math.min(finishedCount + 1, fileCount)} of ${fileCount}…`
}
