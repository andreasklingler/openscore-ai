import { type ChangeEvent, type DragEvent, type FormEvent, useRef, useState } from 'react'

import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { DocumentIcon } from './DocumentIcon.tsx'
import styles from './UploadForm.module.css'
import { uploadErrorMessage } from './uploadErrorMessage.ts'
import { useUploadPdf } from './useUploadPdf.ts'

const FILE_INPUT_ID = 'sheet-pdf'

/**
 * Pick a PDF of a music sheet, with the file picker or by dropping it on the drop zone, and upload
 * it; shows the backend's message if it is rejected.
 */
export function UploadForm() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  // A new key mounts a fresh, empty file input after an upload or a drop.
  const [fileInputKey, setFileInputKey] = useState(0)
  const [isFileDraggedOver, setIsFileDraggedOver] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const uploadMutation = useUploadPdf()

  function pickFile(pickedFile: File | null) {
    setSelectedFile(pickedFile)
    uploadMutation.reset()
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    pickFile(event.target.files?.item(0) ?? null)
  }

  function clearFileInput() {
    setFileInputKey((previousKey) => previousKey + 1)
  }

  function openFilePicker() {
    fileInputRef.current?.click()
  }

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    // Without this the browser opens the dropped file instead of handing it to the page.
    event.preventDefault()
    setIsFileDraggedOver(true)
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>) {
    const isStillInsideDropZone =
      event.relatedTarget instanceof Node && event.currentTarget.contains(event.relatedTarget)
    if (!isStillInsideDropZone) {
      setIsFileDraggedOver(false)
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsFileDraggedOver(false)
    const droppedFile = event.dataTransfer.files.item(0)
    if (droppedFile === null) {
      return
    }
    clearFileInput()
    pickFile(droppedFile)
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (selectedFile === null) {
      return
    }
    uploadMutation.mutate(selectedFile, {
      onSuccess: () => {
        setSelectedFile(null)
        clearFileInput()
      },
    })
  }

  const isUploadDisabled = selectedFile === null || uploadMutation.isPending

  return (
    <form className={styles.form} onSubmit={handleSubmit}>
      <div
        className={styles.dropZone}
        data-file-dragged-over={isFileDraggedOver}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        <DocumentIcon className={styles.icon} />
        <label className={styles.label} htmlFor={FILE_INPUT_ID}>
          PDF of a music sheet
        </label>
        <p className={styles.hint}>Drop it here or choose it from your files.</p>
        {/* Hidden: the "Choose a PDF" button opens it, so it needs no own tab stop. */}
        <input
          key={fileInputKey}
          ref={fileInputRef}
          id={FILE_INPUT_ID}
          className={styles.fileInput}
          type="file"
          accept="application/pdf,.pdf"
          tabIndex={-1}
          onChange={handleFileChange}
        />
        <div className={styles.picker}>
          <Button variant="secondary" onClick={openFilePicker}>
            Choose a PDF
          </Button>
          <span className={styles.fileName}>{selectedFile?.name ?? 'No file chosen'}</span>
        </div>
      </div>
      <div className={styles.actions}>
        <Button variant="primary" type="submit" isMainAction disabled={isUploadDisabled}>
          {uploadMutation.isPending ? 'Uploading…' : 'Upload'}
        </Button>
      </div>
      {uploadMutation.error !== null && (
        <Notice tone="error" role="alert">
          {uploadErrorMessage(uploadMutation.error)}
        </Notice>
      )}
    </form>
  )
}
