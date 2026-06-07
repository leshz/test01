import type { ChatResponse, DashboardData, Invoice } from '../types/invoice'

// Base URL of the Django backend. Set VITE_API_BASE_URL in frontend/.env.local
// (gitignored) to override the default, e.g.:
//   VITE_API_BASE_URL=http://localhost:8000
const BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000'

/**
 * Thrown when the backend responds with a non-2xx status. Carries the parsed
 * error payload (when JSON) so the UI can render a meaningful message.
 */
export class ApiError extends Error {
  status: number
  payload: unknown

  constructor(status: number, message: string, payload?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

interface ErrorPayload {
  error?: string
  message?: string
}

function isErrorPayload(value: unknown): value is ErrorPayload {
  return typeof value === 'object' && value !== null
}

async function handleResponse<T>(response: Response): Promise<T> {
  const contentType = response.headers.get('content-type') ?? ''
  const isJson = contentType.includes('application/json')
  const payload = isJson ? await response.json().catch(() => undefined) : undefined

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`
    if (isErrorPayload(payload)) {
      message = payload.error ?? payload.message ?? message
    }
    throw new ApiError(response.status, message, payload)
  }

  return payload as T
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    ...init,
    credentials: 'include',
  })
  return handleResponse<T>(response)
}

function postJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------

export interface AuthResponse {
  authenticated: boolean
  error?: string
}

export function login(accessKey: string): Promise<AuthResponse> {
  return postJson<AuthResponse>('/api/login', { access_key: accessKey })
}

export function logout(): Promise<AuthResponse> {
  return postJson<AuthResponse>('/api/logout', {})
}

export function getSession(): Promise<AuthResponse> {
  return request<AuthResponse>('/api/session', { method: 'GET' })
}

// ---------------------------------------------------------------------------
// Upload
// ---------------------------------------------------------------------------

export interface UploadResult {
  invoice: Invoice
  message: string
}

export function uploadFile(file: File): Promise<UploadResult> {
  const formData = new FormData()
  formData.append('file', file)
  return request<UploadResult>('/api/upload', {
    method: 'POST',
    body: formData,
  })
}

// ---------------------------------------------------------------------------
// Chat
// ---------------------------------------------------------------------------

export function sendMessage(message: string): Promise<ChatResponse> {
  return postJson<ChatResponse>('/api/chat', { message })
}

// ---------------------------------------------------------------------------
// Export & Dashboard
// ---------------------------------------------------------------------------

/**
 * Full URL of the CSV export endpoint. Browser navigation to this URL sends
 * the session cookie automatically (same-site GET), so a simple anchor click
 * or window.location assignment triggers the download with auth intact.
 */
export function getExportUrl(): string {
  return `${BASE_URL}/api/export`
}

/** Triggers the CSV download by navigating the browser to the export URL. */
export function triggerExportDownload(): void {
  window.location.href = getExportUrl()
}

export function getDashboard(): Promise<DashboardData> {
  return request<DashboardData>('/api/dashboard', { method: 'GET' })
}
