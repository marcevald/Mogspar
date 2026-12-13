// The tab bar at the bottom of Home and of a game: `items` is [{ key, label, icon }].
export default function BottomNav({ items, active, onChange, label }) {
  return (
    <nav className="bnav" aria-label={label}>
      {items.map(({ key, label: text, icon }) => (
        <button
          key={key}
          type="button"
          className={`nit ${active === key ? 'on' : ''}`}
          aria-current={active === key ? 'page' : undefined}
          onClick={() => onChange(key)}
        >
          {icon}
          {text}
        </button>
      ))}
    </nav>
  )
}
