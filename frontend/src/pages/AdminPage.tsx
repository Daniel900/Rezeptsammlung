import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate } from 'react-router-dom'
import Icon from '../components/Icon'
import { ErrorBox, Loading } from '../components/ui'
import { del, get, patch, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { AdminUser, Invite } from '../lib/types'

function CopyBox({ label, url }: { label: string; url: string }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  return (
    <div className="space-y-2 rounded-xl border border-green-200 bg-green-50 p-3">
      <p className="text-sm text-green-900">{label}</p>
      <div className="flex gap-2">
        <input className="input font-mono text-xs" readOnly value={url} onFocus={(e) => e.target.select()} aria-label={label} />
        <button
          className="btn-secondary shrink-0"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(url)
              setCopied(true)
            } catch {
              /* ignore */
            }
          }}
        >
          <Icon name={copied ? 'check' : 'copy'} className="h-4 w-4" /> {copied ? t('common.copied') : t('common.copy')}
        </button>
      </div>
    </div>
  )
}

export default function AdminPage() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const [users, setUsers] = useState<AdminUser[] | null>(null)
  const [invites, setInvites] = useState<Invite[]>([])
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<'user' | 'admin'>('user')
  const [newInvite, setNewInvite] = useState<string | null>(null)
  const [resetLink, setResetLink] = useState<{ email: string; url: string } | null>(null)
  const [error, setError] = useState<unknown>(null)

  const load = () => {
    get<AdminUser[]>('/api/admin/users').then(setUsers).catch(setError)
    get<Invite[]>('/api/admin/invites').then(setInvites).catch(setError)
  }
  useEffect(load, [])

  if (user?.role !== 'admin') return <Navigate to="/" replace />
  if (!users) return error ? <ErrorBox error={error} /> : <Loading />

  const run = async (fn: () => Promise<void>) => {
    setError(null)
    try {
      await fn()
    } catch (e) {
      setError(e)
    }
  }

  const fmt = (d: string) => new Date(d).toLocaleDateString(i18n.language)
  const inviteState = (i: Invite) =>
    i.used_at ? 'used' : i.revoked_at ? 'revoked' : new Date(i.expires_at) < new Date() ? 'expired' : 'open'

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-3xl font-semibold">{t('admin.title')}</h1>
      <ErrorBox error={error} />

      <section className="card space-y-4 p-5">
        <h2 className="text-lg font-semibold">{t('admin.invite')}</h2>
        <p className="text-sm text-stone-600">{t('admin.inviteHint')}</p>
        <form
          className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(e) => {
            e.preventDefault()
            void run(async () => {
              const inv = await post<Invite>('/api/admin/invites', { email: email || null, role })
              setNewInvite(inv.url)
              setEmail('')
              load()
            })
          }}
        >
          <input
            type="email"
            className="input"
            placeholder={t('admin.emailOptional')}
            aria-label={t('auth.email')}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <select className="input sm:w-36" value={role} onChange={(e) => setRole(e.target.value as 'user' | 'admin')} aria-label={t('admin.role')}>
            <option value="user">{t('admin.roles.user')}</option>
            <option value="admin">{t('admin.roles.admin')}</option>
          </select>
          <button className="btn-primary shrink-0">{t('admin.createInvite')}</button>
        </form>
        {newInvite && <CopyBox label={t('admin.inviteCreated')} url={newInvite} />}
        {invites.length > 0 && (
          <ul className="divide-y divide-stone-100 rounded-xl border border-stone-200 text-sm">
            {invites.map((i) => {
              const state = inviteState(i)
              return (
                <li key={i.id} className="flex items-center gap-3 px-3 py-2">
                  <div className="min-w-0 flex-1">
                    <div className="truncate">{i.email || t('admin.anyEmail')}</div>
                    <div className="text-xs text-stone-500">
                      {fmt(i.created_at)} · {t(`admin.roles.${i.role}`)}
                    </div>
                  </div>
                  <span className="chip">{t(`admin.inviteState.${state}`)}</span>
                  {state === 'open' && (
                    <button
                      className="btn-ghost py-1 text-red-700"
                      onClick={() => void run(async () => (await del(`/api/admin/invites/${i.id}`), load()))}
                    >
                      {t('share.revoke')}
                    </button>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <section className="card space-y-4 p-5">
        <h2 className="text-lg font-semibold">{t('admin.users')}</h2>
        {resetLink && <CopyBox label={t('admin.resetCreated', { email: resetLink.email })} url={resetLink.url} />}
        <ul className="divide-y divide-stone-100 rounded-xl border border-stone-200">
          {users.map((u) => (
            <li key={u.id} className="flex flex-wrap items-center gap-2 px-3 py-3 text-sm">
              <div className="min-w-0 flex-1">
                <div className="truncate font-medium">
                  {u.display_name} {!u.is_active && <span className="chip ml-1">{t('admin.inactive')}</span>}
                </div>
                <div className="truncate text-xs text-stone-500">{u.email}</div>
              </div>
              <select
                className="input w-auto py-1"
                value={u.role}
                disabled={u.id === user.id}
                aria-label={t('admin.role')}
                onChange={(e) =>
                  void run(async () => (await patch(`/api/admin/users/${u.id}`, { role: e.target.value }), load()))
                }
              >
                <option value="user">{t('admin.roles.user')}</option>
                <option value="admin">{t('admin.roles.admin')}</option>
              </select>
              <button
                className="btn-ghost py-1"
                onClick={() =>
                  void run(async () => {
                    const r = await post<{ url: string }>(`/api/admin/users/${u.id}/reset-link`)
                    setResetLink({ email: u.email, url: r.url })
                  })
                }
              >
                {t('admin.resetLink')}
              </button>
              {u.id !== user.id && (
                <button
                  className={`btn-ghost py-1 ${u.is_active ? 'text-red-700' : ''}`}
                  onClick={() =>
                    void run(async () => (await patch(`/api/admin/users/${u.id}`, { is_active: !u.is_active }), load()))
                  }
                >
                  {u.is_active ? t('admin.deactivate') : t('admin.activate')}
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
