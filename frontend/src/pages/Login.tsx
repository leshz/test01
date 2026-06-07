import { useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/useAuth'
import styles from './Login.module.css'

export default function Login() {
  const [accessKey, setAccessKey] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const { login } = useAuth()
  const navigate = useNavigate()

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!accessKey.trim() || isSubmitting) return

    setError(null)
    setIsSubmitting(true)
    try {
      const ok = await login(accessKey.trim())
      if (ok) {
        navigate('/', { replace: true })
      } else {
        setError('Invalid access key. Please try again.')
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className={styles.wrapper}>
      <div className={styles.card}>
        <h1 className={styles.title}>Tax Tracker Agent</h1>
        <p className={styles.subtitle}>Enter your access key to continue</p>

        {error && <div className={styles.error}>{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="access-key">
              Access key
            </label>
            <input
              id="access-key"
              className={styles.input}
              type="password"
              autoComplete="current-password"
              value={accessKey}
              onChange={(e) => setAccessKey(e.target.value)}
              placeholder="Enter your access key"
              disabled={isSubmitting}
              autoFocus
            />
          </div>

          <button className={styles.submit} type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </div>
    </div>
  )
}
