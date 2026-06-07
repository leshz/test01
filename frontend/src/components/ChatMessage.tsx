import type { ReactNode } from 'react'
import type { ChatResponse } from '../types/invoice'
import { getExportUrl } from '../services/api'
import styles from '../pages/Chat.module.css'

export type MessageRole = 'user' | 'assistant' | 'error'

export interface ChatMessageData {
  id: string
  role: MessageRole
  /** Plain text bubble content (used for user messages, errors, text/help responses). */
  text?: string
  /** Structured assistant response (table/download), rendered specially. */
  response?: ChatResponse
}

function TableBubble({ response }: { response: Extract<ChatResponse, { type: 'table' }> }) {
  if (response.rows.length === 0) {
    return <p className={styles.bubbleText}>No invoices found.</p>
  }

  return (
    <div className={styles.tableWrapper}>
      <table className={styles.table}>
        <thead>
          <tr>
            {response.columns.map((col) => (
              <th key={col}>{col}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {response.rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, cellIndex) => (
                <td key={cellIndex}>{cell === null || cell === '' ? '—' : cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function DownloadBubble({ response }: { response: Extract<ChatResponse, { type: 'download' }> }) {
  return (
    <div>
      <p className={styles.bubbleText}>Your export is ready.</p>
      <a className={styles.downloadLink} href={getExportUrl()} download={response.filename}>
        Download {response.filename}
      </a>
    </div>
  )
}

export default function ChatMessage({ message }: { message: ChatMessageData }) {
  const bubbleClass =
    message.role === 'user'
      ? `${styles.bubble} ${styles.bubbleUser}`
      : message.role === 'error'
        ? `${styles.bubble} ${styles.bubbleError}`
        : `${styles.bubble} ${styles.bubbleAssistant}`

  let content: ReactNode

  if (message.response) {
    switch (message.response.type) {
      case 'table':
        content = <TableBubble response={message.response} />
        break
      case 'download':
        content = <DownloadBubble response={message.response} />
        break
      case 'help':
      case 'text':
        content = <p className={styles.bubbleText}>{message.response.text}</p>
        break
    }
  } else {
    content = <p className={styles.bubbleText}>{message.text}</p>
  }

  return (
    <div className={styles.messageRow} data-role={message.role}>
      <div className={bubbleClass}>{content}</div>
    </div>
  )
}
