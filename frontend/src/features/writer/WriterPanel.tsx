import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { userErrorMessage } from '../../api/apiRequestError.ts'
import { fetchWriter, saveWriter } from '../../api/writer.ts'
import { Notice } from '../../components/Notice.tsx'
import { reviewStateQueryKey } from '../../lib/queryKeys.ts'
import { WriterForm } from './WriterForm.tsx'

type WriterPanelProps = {
  jobId: string
}

/** Say whose handwriting the piece is in, and see what that writer is often misread on. */
export function WriterPanel({ jobId }: WriterPanelProps) {
  const queryClient = useQueryClient()
  const queryKey = ['writer', jobId]
  const writerQuery = useQuery({ queryKey, queryFn: () => fetchWriter(jobId) })
  const save = useMutation({
    mutationFn: saveWriter,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey })
      // The doubts depend on the writer's habits.
      await queryClient.invalidateQueries({ queryKey: reviewStateQueryKey(jobId) })
    },
  })
  const error = save.error ?? writerQuery.error

  return (
    <>
      {writerQuery.data !== undefined && (
        <WriterForm
          // A saved name comes back trimmed, so the form starts again from what is stored.
          key={`${writerQuery.data.writer ?? ''}-${writerQuery.data.checks_habits}`}
          overview={writerQuery.data}
          isSaving={save.isPending}
          onSave={(change) => save.mutate({ jobId, ...change })}
        />
      )}
      {error !== null && (
        <Notice tone="error" role="alert">
          {userErrorMessage(error)}
        </Notice>
      )}
    </>
  )
}
