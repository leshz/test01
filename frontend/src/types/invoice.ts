// Shape returned by the backend's _serialize_invoice (see apps.invoices.views / pipeline)
export interface Invoice {
  id: number
  invoice_date: string | null
  total_amount: number | string | null
  tax_amount: number | string | null
  currency: string | null
  filename: string
  created_at: string
}

// Discriminated union for POST /api/chat responses (apps.chat.views.chat_view)
export interface ChatTableResponse {
  type: 'table'
  columns: string[]
  rows: Array<Array<string | number | null>>
}

export interface ChatDownloadResponse {
  type: 'download'
  url: string
  filename: string
}

export interface ChatHelpResponse {
  type: 'help'
  text: string
}

export interface ChatTextResponse {
  type: 'text'
  text: string
}

export type ChatResponse =
  | ChatTableResponse
  | ChatDownloadResponse
  | ChatHelpResponse
  | ChatTextResponse

// Shape returned by POST /api/upload (success or degraded)
export interface UploadResponse {
  invoice: Invoice
  message: string
}

// Shape returned by GET /api/dashboard
export interface DashboardData {
  total_invoices: number
  total_value: string
  total_tax: string
  recent_invoices: Invoice[]
}
