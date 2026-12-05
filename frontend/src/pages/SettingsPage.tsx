import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import LanguageSwitch from '../components/LanguageSwitch'
import PasswordFields from '../components/PasswordFields'
import { ErrorBox, Spinner } from '../components/ui'
import { patch, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { User } from '../lib/types'

export default function SettingsPage() {
  const { t } = useTranslation()
  const { user, setUser } = useAuth()
  const navigate = useNavigate()
  const [name, setName] = useState(user?.display_name ?? '')
  const [profileMsg, setProfileMsg] = useState<string | null>(null)
  const [current, setCurrent] = useState('')
  const [newPw, setNewPw] = useState('')
  const [valid, setValid] = useState(false)
  const [pwMsg, setPwMsg] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [formKey, setFormKey] = useState(0)

  if (!user) return null

  const saveLocale = async (locale: 'de' | 'en') => {
    try {
      setUser(await patch<User>('/api/auth/me', { locale }))
    } catch (e) {
      setError(e)
    }
  }

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      setUser(await patch<User>('/api/auth/me', { display_name: name }))
      setProfileMsg(t('common.saved'))
    } catch (err) {
      setError(err)
    }
  }

  async function changePassword(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setPwMsg(null)
    try {
      setUser(await post<User>('/api/auth/change-password', { current_password: current, new_password: newPw }))
      setPwMsg(t('settings.passwordChanged'))
      setCurrent('')
      setFormKey((k) => k + 1)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-xl space-y-6">
      <h1 className="text-3xl font-semibold">{t('settings.title')}</h1>
      <ErrorBox error={error} />

      <section className="card space-y-4 p-5">
        <h2 className="text-lg font-semibold">{t('settings.profile')}</h2>
        <p className="text-sm text-stone-600">{user.email}</p>
        <form onSubmit={saveProfile} className="flex gap-2">
          <input
            className="input"
            aria-label={t('auth.displayName')}
            value={name}
            maxLength={100}
            required
            onChange={(e) => setName(e.target.value)}
          />
          <button className="btn-secondary shrink-0">{t('common.save')}</button>
        </form>
        {profileMsg && <p className="text-sm text-green-700">{profileMsg}</p>}
        <div>
          <p className="label">{t('settings.language')}</p>
          <LanguageSwitch onChange={(l) => void saveLocale(l)} />
        </div>
      </section>

      <section className="card p-5">
        <h2 className="mb-4 text-lg font-semibold">{t('settings.changePassword')}</h2>
        <form key={formKey} onSubmit={changePassword} className="space-y-4">
          <input type="email" className="hidden" autoComplete="username" value={user.email} readOnly />
          <div>
            <label className="label" htmlFor="current-password">
              {t('settings.currentPassword')}
            </label>
            <input
              id="current-password"
              type="password"
              className="input"
              autoComplete="current-password"
              required
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
            />
          </div>
          <PasswordFields onChange={(pw, ok) => (setNewPw(pw), setValid(ok))} />
          {pwMsg && <div className="alert-ok">{pwMsg}</div>}
          <button className="btn-primary" disabled={busy || !valid || !current}>
            {busy && <Spinner className="h-4 w-4" />} {t('settings.changePassword')}
          </button>
        </form>
      </section>

      <section className="card space-y-3 p-5">
        <h2 className="text-lg font-semibold">{t('settings.sessions')}</h2>
        <p className="text-sm text-stone-600">{t('settings.logoutAllHint')}</p>
        <button
          className="btn-danger"
          onClick={async () => {
            await post('/api/auth/logout-all')
            setUser(null)
            navigate('/login')
          }}
        >
          {t('settings.logoutAll')}
        </button>
      </section>
    </div>
  )
}
