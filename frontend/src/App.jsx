import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import AuthPage from './pages/AuthPage'
import HomePage from './pages/HomePage'
import GamePage from './pages/GamePage'
import NewGamePage from './pages/NewGamePage'
import VerifyEmailPage from './pages/VerifyEmailPage'
import CheckEmailPage from './pages/CheckEmailPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import AdminPage from './pages/AdminPage'
import Spinner from './components/Spinner'
import NoConnectionScreen from './components/NoConnectionScreen'
import ConnectionBanner from './components/ConnectionBanner'
import UpdateBar from './components/UpdateBar'
import useWakeLock from './hooks/useWakeLock'

function RequireAuth({ children }) {
  const { user, loading, unreachable } = useAuth()
  if (loading) return <Spinner className="min-h-screen" />
  if (unreachable) return <NoConnectionScreen />
  if (!user) return <Navigate to="/login" replace />
  // Decided from /auth/me, not from the server's 403s: an unverified User sees only this screen
  if (!user.email_verified) return <CheckEmailPage />
  return children
}

function RedirectIfAuthed({ children }) {
  const { user, loading, unreachable } = useAuth()
  if (loading) return <Spinner className="min-h-screen" />
  // A saved token we couldn't check yet: not the login form
  if (unreachable) return <NoConnectionScreen />
  if (user) return <Navigate to="/" replace />
  return children
}

function WakeLockWhileAuthed() {
  const { user } = useAuth()
  useWakeLock(Boolean(user))
  return null
}

// The "No connection" banner and the "New version" bar, above every page. The banner stays
// away while NoConnectionScreen already says it.
function SystemBars() {
  const { unreachable } = useAuth()
  return (
    <div className="sysbars">
      {!unreachable && <ConnectionBanner />}
      <UpdateBar />
    </div>
  )
}

export default function App() {
  return (
    <>
      <WakeLockWhileAuthed />
      <SystemBars />
      <Routes>
        <Route path="/login" element={<RedirectIfAuthed><AuthPage /></RedirectIfAuthed>} />
        {/* Public, logged in or not: opened from the link in an email, or to ask for a reset link */}
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/" element={<RequireAuth><HomePage /></RequireAuth>} />
        <Route path="/new" element={<RequireAuth><NewGamePage /></RequireAuth>} />
        <Route path="/game/:code" element={<RequireAuth><GamePage /></RequireAuth>} />
        {/* Admins only: AdminPage sends anyone else home, and the API refuses them */}
        <Route path="/admin" element={<RequireAuth><AdminPage /></RequireAuth>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  )
}
