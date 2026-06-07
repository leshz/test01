import { useEffect, useState } from 'react'
import * as api from '../services/api'
import { ApiError } from '../services/api'
import type { DashboardData } from '../types/invoice'
import { formatAmount, formatDate } from '../utils/format'
import styles from './Dashboard.module.css'

export default function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let cancelled = false

    api
      .getDashboard()
      .then((result) => {
        if (!cancelled) setData(result)
      })
      .catch((err) => {
        if (cancelled) return
        const message =
          err instanceof ApiError ? err.message : 'Failed to load dashboard data.'
        setError(message)
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div>
      <h1 className={styles.heading}>Dashboard</h1>

      {isLoading && <p className={styles.loading}>Loading dashboard…</p>}
      {error && <p className={styles.error}>{error}</p>}

      {data && (
        <>
          <div className={styles.statGrid}>
            <div className={styles.statCard}>
              <p className={styles.statLabel}>Total Invoices</p>
              <p className={styles.statValue}>{data.total_invoices}</p>
            </div>
            <div className={styles.statCard}>
              <p className={styles.statLabel}>Total Invoice Value</p>
              <p className={styles.statValue}>{formatAmount(data.total_value)}</p>
            </div>
            <div className={styles.statCard}>
              <p className={styles.statLabel}>Total Tax Value</p>
              <p className={styles.statValue}>{formatAmount(data.total_tax)}</p>
            </div>
          </div>

          <h2 className={styles.sectionTitle}>Recent Uploads</h2>
          {data.recent_invoices.length === 0 ? (
            <p className={styles.empty}>No invoices uploaded yet.</p>
          ) : (
            <div className={styles.tableWrapper}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Total</th>
                    <th>Tax</th>
                    <th>Currency</th>
                    <th>Filename</th>
                    <th>Uploaded</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent_invoices.map((invoice) => (
                    <tr key={invoice.id}>
                      <td>{formatDate(invoice.invoice_date)}</td>
                      <td>{formatAmount(invoice.total_amount)}</td>
                      <td>{formatAmount(invoice.tax_amount)}</td>
                      <td>{invoice.currency ?? '—'}</td>
                      <td>{invoice.filename}</td>
                      <td>{formatDate(invoice.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  )
}
