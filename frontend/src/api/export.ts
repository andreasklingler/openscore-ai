import type { ExportFormat } from './apiClient.ts'

export type ExportOfJob = {
  jobId: string
  exportFormat: ExportFormat
}

/**
 * Where the browser downloads a reviewed job as a file, for a plain link: the backend names the
 * file after the upload, so the browser saves it without loading it into the page.
 */
export function exportFileUrl({ jobId, exportFormat }: ExportOfJob): string {
  const encodedJobId = encodeURIComponent(jobId)
  return `/api/v1/jobs/${encodedJobId}/export/${exportFormat}`
}
