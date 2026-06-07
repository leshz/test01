/**
 * Formats a numeric/decimal-string value (as returned by the backend, where
 * Decimal fields may be serialized as numbers or strings) to a 2-decimal
 * string for display. Returns an em dash for null/undefined/invalid values.
 */
export function formatAmount(value: number | string | null | undefined): string {
  if (value === null || value === undefined) return '—'
  const num = typeof value === 'string' ? Number(value) : value
  if (Number.isNaN(num)) return String(value)
  return num.toFixed(2)
}

/** Formats an ISO date string (YYYY-MM-DD or full timestamp) for display. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  return value
}
