/** The files of a file input or a drop, as an array. */
export function filesOfList(fileList: Pick<FileList, 'length' | 'item'> | null): File[] {
  const files: File[] = []
  for (let index = 0; index < (fileList?.length ?? 0); index += 1) {
    const file = fileList?.item(index)
    if (file) {
      files.push(file)
    }
  }
  return files
}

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
  return `Uploading ${Math.min(finishedCount + 1, fileCount)} of ${fileCount}…`
}
