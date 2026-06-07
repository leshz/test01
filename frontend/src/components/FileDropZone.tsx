import { useRef, useState } from 'react'
import type { ChangeEvent, DragEvent } from 'react'
import styles from './FileDropZone.module.css'

interface FileDropZoneProps {
  onFileSelected: (file: File) => void
  disabled?: boolean
  accept?: string
}

const DEFAULT_ACCEPT = '.pdf,.png,.jpg,.jpeg'

export default function FileDropZone({
  onFileSelected,
  disabled = false,
  accept = DEFAULT_ACCEPT,
}: FileDropZoneProps) {
  const [isDragActive, setIsDragActive] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    if (disabled) return
    setIsDragActive(true)
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsDragActive(false)
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsDragActive(false)
    if (disabled) return

    const file = event.dataTransfer.files?.[0]
    if (file) onFileSelected(file)
  }

  function handleClick() {
    if (disabled) return
    inputRef.current?.click()
  }

  function handleInputChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (file) onFileSelected(file)
    // Reset so selecting the same file twice still triggers onChange
    event.target.value = ''
  }

  const zoneClass = [
    styles.zone,
    isDragActive ? styles.zoneActive : '',
    disabled ? styles.zoneDisabled : '',
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <div
      className={zoneClass}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      onClick={handleClick}
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled}
    >
      <p className={styles.title}>Drag & drop an invoice here, or click to browse</p>
      <p className={styles.hint}>Accepted: PDF, PNG, JPG, JPEG — up to 25 MB</p>
      <input
        ref={inputRef}
        className={styles.input}
        type="file"
        accept={accept}
        disabled={disabled}
        onChange={handleInputChange}
      />
    </div>
  )
}
