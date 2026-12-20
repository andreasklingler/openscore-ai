import { type ChangeEvent, type FormEvent, useRef, useState } from 'react'

import styles from './UploadForm.module.css'
import { uploadErrorMessage } from './uploadErrorMessage.ts'
import { useUploadPdf } from './useUploadPdf.ts'

const FILE_INPUT_ID = 'sheet-pdf'

/** Pick a PDF of a music sheet and upload it; shows the backend's message if it is rejected. */
export function UploadForm() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const uploadMutation = useUploadPdf()

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const pickedFile = event.target.files?.item(0) ?? null
    setSelectedFile(pickedFile)
    uploadMutation.reset()
  }

  function clearSelectedFile() {
    setSelectedFile(null)
    formRef.current?.reset()
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (selectedFile === null) {
      return
    }
    uploadMutation.mutate(selectedFile, { onSuccess: clearSelectedFile })
  }

  const isUploadDisabled = selectedFile === null || uploadMutation.isPending

  return (
    <form ref={formRef} className={styles.form} onSubmit={handleSubmit}>
      <label htmlFor={FILE_INPUT_ID}>PDF of a music sheet</label>
      <input
        id={FILE_INPUT_ID}
        type="file"
        accept="application/pdf,.pdf"
        onChange={handleFileChange}
      />
      <button type="submit" disabled={isUploadDisabled}>
        {uploadMutation.isPending ? 'Uploading…' : 'Upload'}
      </button>
      {uploadMutation.error !== null && (
        <p role="alert" className={styles.error}>
          {uploadErrorMessage(uploadMutation.error)}
        </p>
      )}
    </form>
  )
}
