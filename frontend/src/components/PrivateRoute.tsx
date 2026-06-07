import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../contexts/useAuth'
import NavBar from './NavBar'

/**
 * Guards nested routes: shows a loading state while the session check is in
 * flight, redirects to /login when unauthenticated, otherwise renders the
 * authenticated shell (NavBar + matched child route via <Outlet />).
 */
export default function PrivateRoute() {
  const { authenticated, isLoading } = useAuth()

  if (isLoading) {
    return (
      <div className="app-shell">
        <div className="app-content">
          <p>Loading…</p>
        </div>
      </div>
    )
  }

  if (!authenticated) {
    return <Navigate to="/login" replace />
  }

  return (
    <div className="app-shell">
      <NavBar />
      <div className="app-content">
        <Outlet />
      </div>
    </div>
  )
}
