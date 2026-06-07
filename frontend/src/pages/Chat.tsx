import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import * as api from '../services/api'
import { ApiError } from '../services/api'
import FileDropZone from '../components/FileDropZone'
import ChatMessage from '../components/ChatMessage'
import type { ChatMessageData } from '../components/ChatMessage'
import styles from './Chat.module.css'

const ACCEPTED_EXTENSIONS = ['.pdf', '.png', '.jpg', '.jpeg']
const ACCEPTED_MIME_TYPES = ['application/pdf', 'image/png', 'image/jpeg']
const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024 // 25 MB

const PROCESSING_TEXT =
  'Processing your invoice, this may take 15–30 seconds…'

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`
}

function validateFile(file: File): string | null {
  const lowerName = file.name.toLowerCase()
  const hasValidExtension = ACCEPTED_EXTENSIONS.some((ext) => lowerName.endsWith(ext))
  const hasValidMime = file.type === '' || ACCEPTED_MIME_TYPES.includes(file.type)

  if (!hasValidExtension || !hasValidMime) {
    return 'Unsupported file type. Please upload a PDF, PNG, JPG, or JPEG file.'
  }

  if (file.size > MAX_FILE_SIZE_BYTES) {
    return 'File is too large. Maximum allowed size is 25 MB.'
  }

  return null
}

export default function Chat() {
  const [messages, setMessages] = useState<ChatMessageData[]>([])
  const [fileError, setFileError] = useState<string | null>(null)
  const [isProcessing, setIsProcessing] = useState(false)
  const [draft, setDraft] = useState('')
  const [isSending, setIsSending] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  function appendMessage(message: ChatMessageData) {
    setMessages((prev) => [...prev, message])
  }

  const isBusy = isProcessing || isSending

  async function handleFileSelected(file: File) {
    if (isBusy) return

    setFileError(null)
    const validationError = validateFile(file)
    if (validationError) {
      setFileError(validationError)
      return
    }

    appendMessage({ id: makeId(), role: 'user', text: `Uploading "${file.name}"…` })
    setIsProcessing(true)

    try {
      const result = await api.uploadFile(file)
      appendMessage({ id: makeId(), role: 'assistant', text: result.message })
    } catch (err) {
      let text = 'Something went wrong while uploading the file. Please try again.'
      if (err instanceof ApiError) {
        text = err.message || text
      }
      appendMessage({ id: makeId(), role: 'error', text })
    } finally {
      setIsProcessing(false)
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = draft.trim()
    if (!trimmed || isBusy) return

    appendMessage({ id: makeId(), role: 'user', text: trimmed })
    setDraft('')
    setIsSending(true)

    try {
      const response = await api.sendMessage(trimmed)
      appendMessage({ id: makeId(), role: 'assistant', response })
    } catch (err) {
      let text = 'Something went wrong while sending your message. Please try again.'
      if (err instanceof ApiError) {
        text = err.message || text
      }
      appendMessage({ id: makeId(), role: 'error', text })
    } finally {
      setIsSending(false)
    }
  }

  return (
    <div className={styles.layout}>
      <div className={styles.dropZoneWrapper}>
        <FileDropZone onFileSelected={handleFileSelected} disabled={isBusy} />
        {fileError && <p className={styles.fileError}>{fileError}</p>}
        {isProcessing && (
          <p className={styles.processing}>
            <span className={styles.spinner} aria-hidden="true" />
            {PROCESSING_TEXT}
          </p>
        )}
      </div>

      <div className={styles.messages}>
        {messages.length === 0 && (
          <p className={styles.empty}>
            Upload an invoice to get started, or type <code>/help</code> to see
            available commands.
          </p>
        )}
        {messages.map((message) => (
          <ChatMessage key={message.id} message={message} />
        ))}
        <div ref={messagesEndRef} />
      </div>

      <form className={styles.composer} onSubmit={handleSubmit}>
        <input
          className={styles.composerInput}
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Type a message or command (e.g. /list, /export, /help)…"
          disabled={isBusy}
        />
        <button className={styles.sendButton} type="submit" disabled={isBusy || !draft.trim()}>
          Send
        </button>
      </form>
    </div>
  )
}
