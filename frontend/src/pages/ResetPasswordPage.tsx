import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import PasswordFields from '../components/PasswordFields'
import { ErrorBox, Loading, Spinner } from '../components/ui'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { User } from '../lib/types'
import { useFragmentToken } from './InvitePage'
import { AuthShell } from './LoginPage'

export default function ResetPasswordPage() {
  const { t } = useTranslation()
  const token = useFragmentToken()
  const { setUser } = useAuth()
  const navigate = useNavigate()
  const [info, setInfo] = useState<{ email: string | null } | null>(null)
  const [loadError, setLoadError] = useState<unknown>(null)
  const [password, setPassword] = useState('')
  const [valid, setValid] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    get<{ email: string | null }>(`/api/auth/token-info?kind=reset&token=${encodeURIComponent(token)}`)
      .then(setInfo)
      .catch(setLoadError)
  }, [token])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setUser(await post<User>('/api/auth/reset-password', { token, password }))
      navigate('/', { replace: true })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell title={t('auth.resetPassword')}>
      {loadError ? (
        <ErrorBox error={loadError} />
      ) : !info ? (
        <Loading />
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <input type="email" className="hidden" autoComplete="username" value={info.email ?? ''} readOnly />
          <p className="text-sm text-stone-600">{info.email}</p>
          <PasswordFields onChange={(pw, ok) => (setPassword(pw), setValid(ok))} />
          <ErrorBox error={error} />
          <button className="btn-primary w-full" disabled={busy || !valid}>
            {busy && <Spinner className="h-4 w-4" />} {t('auth.savePassword')}
          </button>
        </form>
      )}
    </AuthShell>
  )
}
