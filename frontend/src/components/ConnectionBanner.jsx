import { useUnreachable } from '../connection'

// Shown on every page while the server can't be reached (connection.js keeps retrying)
export default function ConnectionBanner() {
  const unreachable = useUnreachable()
  if (!unreachable) return null
  return (
    <div className="sysbar sysbar-off" role="status">
      <span>No connection, retrying…</span>
    </div>
  )
}
