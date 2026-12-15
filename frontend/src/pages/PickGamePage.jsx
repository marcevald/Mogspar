import { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { api } from '../api'
import GameChoiceCards from '../components/GameChoice'

// Shown on Home until the account has a current game: everything after follows the one picked
export default function PickGamePage() {
  const { refreshUser } = useAuth()
  const [saving, setSaving] = useState(null)
  const [err, setErr] = useState('')

  async function choose(variant) {
    setErr('')
    setSaving(variant)
    try {
      await api.auth.setCurrentVariant(variant)
      await refreshUser()
    } catch (e) {
      setErr(e.message)
      setSaving(null)
    }
  }

  return (
    <div className="screen app">
      <header className="ahead">
        <div>
          <h1 className="atitle">Which game do you play?</h1>
          <div className="asub">Your games and statistics follow the game you pick. You can switch any time.</div>
        </div>
      </header>
      <main className="cont">
        {err && <div className="alt altw" role="alert">{err}</div>}
        <GameChoiceCards onChoose={choose} busy={saving} />
      </main>
    </div>
  )
}
