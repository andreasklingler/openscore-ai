import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { uploadPdf } from '../../api/jobs.ts'
import { JOBS_QUERY_KEY } from '../../lib/queryKeys.ts'

export type FailedUpload = {
  file: File
  error: Error
}

type Uploads = {
  files: File[]
  checkPartsFirst: boolean
  readOvernight: boolean
}

/**
 * Upload PDFs one after another, each as its own piece. A rejected file does not stop the others;
 * the result lists the rejected ones. The piece list is fetched again after each upload.
 */
export function useUploadPdfs() {
  const queryClient = useQueryClient()
  const [finishedCount, setFinishedCount] = useState(0)

  async function uploadEach({
    files,
    checkPartsFirst,
    readOvernight,
  }: Uploads): Promise<FailedUpload[]> {
    const failedUploads: FailedUpload[] = []
    setFinishedCount(0)
    for (const file of files) {
      try {
        await uploadPdf(file, { checkPartsFirst, readOvernight })
        await queryClient.invalidateQueries({ queryKey: JOBS_QUERY_KEY })
      } catch (error) {
        failedUploads.push({ file, error: asError(error) })
      }
      setFinishedCount((count) => count + 1)
    }
    return failedUploads
  }

  const mutation = useMutation({ mutationFn: uploadEach })
  return { mutation, finishedCount }
}

function asError(error: unknown): Error {
  return error instanceof Error ? error : new Error(String(error))
}
