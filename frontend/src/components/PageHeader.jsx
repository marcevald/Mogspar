// The ♠ Møgspar heading at the top of the screens outside the app (sign-in, email links)
export default function PageHeader({ tagline }) {
  return (
    <div style={{ textAlign: 'center', padding: '48px 0 32px' }}>
      <span style={{ fontSize: 42, color: 'var(--text-primary)', display: 'block', marginBottom: 8 }}>♠</span>
      <h1 className="font-display" style={{ fontSize: 32, fontWeight: 500, letterSpacing: -0.5, color: 'var(--text-primary)' }}>Møgspar</h1>
      {tagline && <p style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 5 }}>{tagline}</p>}
    </div>
  )
}
