import { type ChangeEvent, type DragEvent, type FormEvent, useRef, useState } from 'react'

import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { DocumentIcon } from './DocumentIcon.tsx'
import styles from './UploadForm.module.css'
import { uploadErrorMessage } from './uploadErrorMessage.ts'
import { useUploadPdf } from './useUploadPdf.ts'

const FILE_INPUT_ID = 'sheet-pdf'
const PICKED_FILE_NAME_ID = 'sheet-pdf-name'

/**
 * Pick a PDF of a music sheet, with the file picker or by dropping it on the drop zone, and upload
 * it; shows the backend's message if it is rejected.
 */
export function UploadForm() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [checkPartsFirst, setCheckPartsFirst] = useState(true)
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
    // Picking a file resets the upload, so a drop must not cut off an upload that is running.
    if (uploadMutation.isPending) {
      return
    }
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
    uploadMutation.mutate(
      { file: selectedFile, checkPartsFirst },
      {
        onSuccess: () => {
          setSelectedFile(null)
          clearFileInput()
        },
      },
    )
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
          <Button
            variant="secondary"
            onClick={openFilePicker}
            disabled={uploadMutation.isPending}
            aria-describedby={PICKED_FILE_NAME_ID}
          >
            Choose a PDF
          </Button>
          <span id={PICKED_FILE_NAME_ID} className={styles.fileName}>
            {selectedFile?.name ?? 'No file chosen'}
          </span>
        </div>
      </div>
      <label className={styles.checkFirst}>
        <input
          type="checkbox"
          checked={checkPartsFirst}
          onChange={(event) => {
            setCheckPartsFirst(event.target.checked)
          }}
        />
        Check title and parts before reading
      </label>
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
