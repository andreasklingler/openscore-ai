import { type ChangeEvent, type DragEvent, type FormEvent, useRef, useState } from 'react'

import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { DocumentIcon } from './DocumentIcon.tsx'
import { describePickedFiles, describeUploading } from './pickedFiles.ts'
import styles from './UploadForm.module.css'
import { uploadErrorMessage } from './uploadErrorMessage.ts'
import { useUploadPdfs } from './useUploadPdfs.ts'

const FILE_INPUT_ID = 'sheet-pdf'
const PICKED_FILE_NAME_ID = 'sheet-pdf-name'

type UploadFormProps = {
  /** Whether this installation can read pieces overnight. */
  offersOvernightReading?: boolean
}

/**
 * Pick PDFs of music sheets, with the file picker or by dropping them on the drop zone, and upload
 * them, each as its own piece; shows the backend's message for each rejected one.
 */
export function UploadForm({ offersOvernightReading = false }: UploadFormProps) {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([])
  const [checkPartsFirst, setCheckPartsFirst] = useState(true)
  const [readOvernight, setReadOvernight] = useState(false)
  // A new key mounts a fresh, empty file input after an upload or a drop.
  const [fileInputKey, setFileInputKey] = useState(0)
  const [isFileDraggedOver, setIsFileDraggedOver] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const { mutation: uploadMutation, finishedCount } = useUploadPdfs()

  function pickFiles(pickedFiles: File[]) {
    setSelectedFiles(pickedFiles)
    uploadMutation.reset()
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    pickFiles(Array.from(event.target.files ?? []))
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
    const droppedFiles = Array.from(event.dataTransfer.files)
    if (droppedFiles.length === 0) {
      return
    }
    clearFileInput()
    pickFiles(droppedFiles)
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    uploadMutation.mutate(
      { files: selectedFiles, checkPartsFirst, readOvernight },
      {
        onSuccess: (failedUploads) => {
          // What was rejected stays picked.
          setSelectedFiles(failedUploads.map((failedUpload) => failedUpload.file))
          clearFileInput()
        },
      },
    )
  }

  const isUploadDisabled = selectedFiles.length === 0 || uploadMutation.isPending
  const wasBatchUpload = (uploadMutation.variables?.files.length ?? 0) > 1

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
        <span className={styles.hint}>Several at once make several pieces.</span>
        {/* Hidden: the "Choose a PDF" button opens it, so it needs no own tab stop. */}
        <input
          key={fileInputKey}
          ref={fileInputRef}
          id={FILE_INPUT_ID}
          className={styles.fileInput}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          tabIndex={-1}
          // Clicking the label would otherwise pick new files while a batch is still sent.
          disabled={uploadMutation.isPending}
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
            {describePickedFiles(selectedFiles)}
          </span>
        </div>
      </div>
      <label className={styles.checkFirst}>
        <input
          type="checkbox"
          // An overnight reading always waits for this check.
          checked={checkPartsFirst || readOvernight}
          disabled={readOvernight}
          onChange={(event) => {
            setCheckPartsFirst(event.target.checked)
          }}
        />
        Check title and parts before reading
      </label>
      {offersOvernightReading && (
        <label className={styles.checkFirst}>
          <input
            type="checkbox"
            checked={readOvernight}
            onChange={(event) => {
              setReadOvernight(event.target.checked)
            }}
          />
          Read overnight: cheaper, ready within hours. The PC has to stay on.
        </label>
      )}
      <div className={styles.actions}>
        <Button variant="primary" type="submit" isMainAction disabled={isUploadDisabled}>
          {uploadMutation.isPending
            ? describeUploading({ finishedCount, fileCount: selectedFiles.length })
            : 'Upload'}
        </Button>
      </div>
      {uploadMutation.data?.map((failedUpload, index) => (
        // Two files may share a name, and the list never changes its order.
        <Notice key={`${index}-${failedUpload.file.name}`} tone="error" role="alert">
          {wasBatchUpload && `${failedUpload.file.name}: `}
          {uploadErrorMessage(failedUpload.error)}
        </Notice>
      ))}
    </form>
  )
}
