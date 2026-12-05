import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import PasswordFields from '../components/PasswordFields'
import { ErrorBox, Loading, Spinner } from '../components/ui'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { User } from '../lib/types'
import { AuthShell } from './LoginPage'

/** Reads the one-time token from the URL fragment (never sent to servers) and removes it from the address bar. */
export function useFragmentToken(): string {
  const [token] = useState(() => window.location.hash.slice(1))
  useEffect(() => {
    if (window.location.hash) history.replaceState(null, '', window.location.pathname)
  }, [])
  return token
}

export default function InvitePage() {
  const { t, i18n } = useTranslation()
  const token = useFragmentToken()
  const { setUser } = useAuth()
  const navigate = useNavigate()
  const [info, setInfo] = useState<{ email: string | null } | null>(null)
  const [loadError, setLoadError] = useState<unknown>(null)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [valid, setValid] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    get<{ email: string | null }>(`/api/auth/token-info?kind=invite&token=${encodeURIComponent(token)}`)
      .then(setInfo)
      .catch(setLoadError)
  }, [token])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const user = await post<User>('/api/auth/accept-invite', {
        token,
        display_name: name,
        password,
        email: info?.email ? undefined : email,
        locale: i18n.language === 'en' ? 'en' : 'de',
      })
      setUser(user)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell title={t('auth.acceptInvite')}>
      {loadError ? (
        <ErrorBox error={loadError} />
      ) : !info ? (
        <Loading />
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <p className="text-sm text-stone-600">{t('auth.inviteIntro')}</p>
          <div>
            <label className="label" htmlFor="email">
              {t('auth.email')}
            </label>
            {info.email ? (
              <input id="email" className="input bg-stone-50" value={info.email} readOnly />
            ) : (
              <input
                id="email"
                type="email"
                className="input"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            )}
          </div>
          <div>
            <label className="label" htmlFor="name">
              {t('auth.displayName')}
            </label>
            <input
              id="name"
              className="input"
              required
              maxLength={100}
              autoComplete="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <PasswordFields onChange={(pw, ok) => (setPassword(pw), setValid(ok))} />
          <ErrorBox error={error} />
          <button className="btn-primary w-full" disabled={busy || !valid}>
            {busy && <Spinner className="h-4 w-4" />} {t('auth.createAccount')}
          </button>
        </form>
      )}
    </AuthShell>
  )
}
