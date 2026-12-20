import { type ChangeEvent, type FormEvent, useState } from 'react'

import styles from './UploadForm.module.css'
import { uploadErrorMessage } from './uploadErrorMessage.ts'
import { useUploadPdf } from './useUploadPdf.ts'

const FILE_INPUT_ID = 'sheet-pdf'

/** Pick a PDF of a music sheet and upload it; shows the backend's message if it is rejected. */
export function UploadForm() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  // A new key mounts a fresh, empty file input after a successful upload.
  const [fileInputKey, setFileInputKey] = useState(0)
  const uploadMutation = useUploadPdf()

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const pickedFile = event.target.files?.item(0) ?? null
    setSelectedFile(pickedFile)
    uploadMutation.reset()
  }

  function clearSelectedFile() {
    setSelectedFile(null)
    setFileInputKey((previousKey) => previousKey + 1)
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
    <form className={styles.form} onSubmit={handleSubmit}>
      <label htmlFor={FILE_INPUT_ID}>PDF of a music sheet</label>
      <input
        key={fileInputKey}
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
