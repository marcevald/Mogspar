import { createContext, useContext, useState } from 'react'
import { createPortal } from 'react-dom'

// The dock is the panel just above the bottom nav that holds a screen's main action
// (confirm a bid, save a round, start the game), where a thumb reaches it. A view deep in
// the page renders <Dock>…</Dock>; it appears in the <DockSlot> its screen placed between
// the scrolling content and the nav.
const DockContext = createContext(null)

export function DockProvider({ children }) {
  const [slot, setSlot] = useState(null)
  return <DockContext.Provider value={{ slot, setSlot }}>{children}</DockContext.Provider>
}

export function DockSlot() {
  const ctx = useContext(DockContext)
  return <div ref={ctx.setSlot} style={{ display: 'contents' }} />
}

export function Dock({ children, label, last = false }) {
  const ctx = useContext(DockContext)
  if (!ctx?.slot) return null
  return createPortal(
    <section className={`dock ${last ? 'last' : ''}`} aria-label={label}>{children}</section>,
    ctx.slot,
  )
}
