const CONFIRM_PATH_PATTERN = /^\/jobs\/([^/]+)\/check\/?$/

/** The address of the confirm step of a job. */
export function confirmPathOfJob(jobId: string): string {
  return `/jobs/${encodeURIComponent(jobId)}/check`
}

/** The job whose confirm step `pathname` shows, or `null` for any other address. */
export function jobIdFromConfirmPath(pathname: string): string | null {
  const encodedJobId = CONFIRM_PATH_PATTERN.exec(pathname)?.[1]
  if (encodedJobId === undefined) {
    return null
  }
  return decodeURIComponent(encodedJobId)
}
