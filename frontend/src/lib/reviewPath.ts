const REVIEW_PATH_PATTERN = /^\/jobs\/([^/]+)\/review\/?$/

/** The address of the review screen of a job. */
export function reviewPathOfJob(jobId: string): string {
  return `/jobs/${encodeURIComponent(jobId)}/review`
}

/** The job whose review screen `pathname` shows, or `null` for any other address. */
export function jobIdFromReviewPath(pathname: string): string | null {
  const pathMatch = REVIEW_PATH_PATTERN.exec(pathname)
  const encodedJobId = pathMatch?.[1]
  if (encodedJobId === undefined) {
    return null
  }
  return decodeURIComponent(encodedJobId)
}
