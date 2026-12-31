const DOWNLOAD_PATH_PATTERN = /^\/jobs\/([^/]+)\/download\/?$/

/** The address of the download screen of a job. */
export function downloadPathOfJob(jobId: string): string {
  return `/jobs/${encodeURIComponent(jobId)}/download`
}

/** The job whose download screen `pathname` shows, or `null` for any other address. */
export function jobIdFromDownloadPath(pathname: string): string | null {
  const pathMatch = DOWNLOAD_PATH_PATTERN.exec(pathname)
  const encodedJobId = pathMatch?.[1]
  if (encodedJobId === undefined) {
    return null
  }
  return decodeURIComponent(encodedJobId)
}
