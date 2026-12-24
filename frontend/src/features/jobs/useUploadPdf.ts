import { useMutation, useQueryClient } from '@tanstack/react-query'

import { uploadPdf } from '../../api/jobs.ts'
import { JOBS_QUERY_KEY } from '../../lib/queryKeys.ts'

/** Upload a PDF; on success the job list is fetched again so the new job shows up. */
export function useUploadPdf() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ file, checkPartsFirst }: { file: File; checkPartsFirst: boolean }) =>
      uploadPdf(file, { checkPartsFirst }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: JOBS_QUERY_KEY })
    },
  })
}
