import Spinner from './Spinner'

// In place of a page that can't load without the server. Whoever shows it keeps retrying and
// replaces it once the server answers.
export default function NoConnectionScreen() {
  return (
    <div className="screen" style={{ justifyContent: 'center', alignItems: 'center', gap: 12, padding: 24 }}>
      <div style={{ fontSize: 32 }}>♠</div>
      <p style={{ fontWeight: 500 }}>No connection</p>
      <p className="txt-s" style={{ textAlign: 'center' }}>Retrying… You're still logged in.</p>
      <Spinner />
    </div>
  )
}
