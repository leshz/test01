import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/useAuth'
import styles from './NavBar.module.css'

export default function NavBar() {
  const { logout } = useAuth()
  const navigate = useNavigate()

  async function handleLogout() {
    await logout()
    navigate('/login', { replace: true })
  }

  function linkClass({ isActive }: { isActive: boolean }) {
    return isActive ? `${styles.link} ${styles.linkActive}` : styles.link
  }

  return (
    <nav className={styles.bar}>
      <span className={styles.brand}>Tax Tracker Agent</span>
      <div className={styles.links}>
        <NavLink to="/" end className={linkClass}>
          Chat
        </NavLink>
        <NavLink to="/dashboard" className={linkClass}>
          Dashboard
        </NavLink>
        <button className={styles.logout} type="button" onClick={handleLogout}>
          Log out
        </button>
      </div>
    </nav>
  )
}
