import { useEffect, useRef, useState } from 'react'

import type { JobResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import styles from './DeleteJob.module.css'
import { deleteErrorMessage } from './deleteErrorMessage.ts'
import { useDeleteJob } from './useDeleteJob.ts'

type DeleteJobProps = {
  job: JobResponse
}

/** Delete an upload, after the user confirms it: there is no way to get it back. */
export function DeleteJob({ job }: DeleteJobProps) {
  const [isConfirming, setIsConfirming] = useState(false)
  const deleteMutation = useDeleteJob()
  const deleteButtonRef = useRef<HTMLButtonElement>(null)
  const cancelButtonRef = useRef<HTMLButtonElement>(null)
  const hasOpenedConfirmation = useRef(false)

  // Opening and closing the confirmation removes the focused button, so keyboard users would
  // lose their place: move the focus to the safe choice, and back afterwards.
  useEffect(() => {
    if (isConfirming) {
      hasOpenedConfirmation.current = true
      cancelButtonRef.current?.focus()
    } else if (hasOpenedConfirmation.current) {
      deleteButtonRef.current?.focus()
    }
  }, [isConfirming])

  if (!isConfirming) {
    return (
      <div className={styles.actions}>
        <Button
          ref={deleteButtonRef}
          variant="secondary"
          aria-label={`Delete ${job.upload_file_name}`}
          onClick={() => setIsConfirming(true)}
        >
          Delete
        </Button>
      </div>
    )
  }

  function cancel(): void {
    deleteMutation.reset()
    setIsConfirming(false)
  }

  return (
    <div role="group" aria-label="Confirm deleting" className={styles.confirmation}>
      <p className={styles.warning}>
        Delete {job.upload_file_name}? The PDF, its score and your review are removed for good. The
        AI readings are kept, so uploading the same sheet again costs nothing.
      </p>
      <div className={styles.buttons}>
        <Button
          variant="primary"
          disabled={deleteMutation.isPending}
          onClick={() => deleteMutation.mutate(job.id)}
        >
          {deleteMutation.isPending ? 'Deleting…' : 'Delete for good'}
        </Button>
        <Button
          ref={cancelButtonRef}
          variant="secondary"
          disabled={deleteMutation.isPending}
          onClick={cancel}
        >
          Cancel
        </Button>
      </div>
      {deleteMutation.error !== null && (
        <Notice tone="error" role="alert">
          {deleteErrorMessage(deleteMutation.error)}
        </Notice>
      )}
    </div>
  )
}
