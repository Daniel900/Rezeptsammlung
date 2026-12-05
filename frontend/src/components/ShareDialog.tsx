import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { del, get, post, put } from '../lib/api'
import type { ShareLink, Sharing, Visibility } from '../lib/types'
import Icon from './Icon'
import { ErrorBox, Loading, Modal } from './ui'

export default function ShareDialog({
  recipeId,
  onClose,
  onVisibilityChange,
}: {
  recipeId: string
  onClose: () => void
  onVisibilityChange: (v: Visibility) => void
}) {
  const { t, i18n } = useTranslation()
  const base = `/api/recipes/${recipeId}/sharing`
  const [sharing, setSharing] = useState<Sharing | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [email, setEmail] = useState('')
  const [permission, setPermission] = useState<'view' | 'edit'>('view')
  const [expires, setExpires] = useState('30')
  const [newLink, setNewLink] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    get<Sharing>(base).then(setSharing).catch(setError)
  }, [base])

  const run = async (fn: () => Promise<void>) => {
    setError(null)
    try {
      await fn()
    } catch (e) {
      setError(e)
    }
  }

  const setVisibility = (v: Visibility) =>
    run(async () => {
      setSharing(await put<Sharing>(`${base}/visibility`, { visibility: v }))
      onVisibilityChange(v)
    })

  const addUser = (e: React.FormEvent) => {
    e.preventDefault()
    void run(async () => {
      setSharing(await post<Sharing>(`${base}/users`, { email, permission }))
      setEmail('')
    })
  }

  const createLink = () =>
    run(async () => {
      const link = await post<ShareLink>(`${base}/links`, {
        expires_in_days: expires === 'never' ? null : Number(expires),
      })
      setNewLink(link.url)
      setCopied(false)
      setSharing(await get<Sharing>(base))
    })

  const copy = async () => {
    if (!newLink) return
    try {
      await navigator.clipboard.writeText(newLink)
      setCopied(true)
    } catch {
      /* clipboard not available: the link is visible and selectable */
    }
  }

  const fmt = (d: string) => new Date(d).toLocaleDateString(i18n.language)

  return (
    <Modal title={t('share.title')} onClose={onClose}>
      {!sharing ? (
        <Loading />
      ) : (
        <div className="space-y-6">
          <ErrorBox error={error} />

          <section>
            <h3 className="mb-2 font-sans text-sm font-semibold">{t('share.visibility')}</h3>
            <div className="grid gap-2">
              {(['private', 'users'] as const).map((v) => (
                <label
                  key={v}
                  className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 ${
                    sharing.visibility === v ? 'border-brand-600 bg-brand-50' : 'border-stone-200'
                  }`}
                >
                  <input
                    type="radio"
                    name="visibility"
                    className="mt-1 accent-brand-700"
                    checked={sharing.visibility === v}
                    onChange={() => void setVisibility(v)}
                  />
                  <span>
                    <span className="flex items-center gap-1.5 font-medium">
                      <Icon name={v === 'users' ? 'users' : 'lock'} className="h-4 w-4" />
                      {t(`visibility.${v}`)}
                    </span>
                    <span className="text-sm text-stone-500">{t(`visibility.${v}Hint`)}</span>
                  </span>
                </label>
              ))}
            </div>
          </section>

          <section>
            <h3 className="mb-2 font-sans text-sm font-semibold">{t('share.people')}</h3>
            <form onSubmit={addUser} className="flex flex-col gap-2 sm:flex-row">
              <input
                type="email"
                required
                className="input"
                placeholder={t('share.emailPlaceholder')}
                aria-label={t('auth.email')}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <select
                className="input sm:w-32"
                value={permission}
                onChange={(e) => setPermission(e.target.value as 'view' | 'edit')}
                aria-label={t('share.permission')}
              >
                <option value="view">{t('share.view')}</option>
                <option value="edit">{t('share.edit')}</option>
              </select>
              <button className="btn-primary shrink-0">{t('share.add')}</button>
            </form>
            {sharing.shares.length > 0 && (
              <ul className="mt-3 divide-y divide-stone-100 rounded-xl border border-stone-200">
                {sharing.shares.map((s) => (
                  <li key={s.user.id} className="flex items-center gap-3 px-3 py-2">
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium">{s.user.display_name}</div>
                      <div className="truncate text-xs text-stone-500">{s.user.email}</div>
                    </div>
                    <span className="chip">{t(`share.${s.permission}`)}</span>
                    <button
                      className="btn-icon"
                      aria-label={t('share.remove')}
                      title={t('share.remove')}
                      onClick={() =>
                        void run(async () => setSharing(await del<Sharing>(`${base}/users/${s.user.id}`)))
                      }
                    >
                      <Icon name="x" className="h-4 w-4" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h3 className="mb-1 font-sans text-sm font-semibold">{t('share.links')}</h3>
            <p className="mb-2 text-sm text-stone-500">{t('share.linksHint')}</p>
            <div className="flex gap-2">
              <select
                className="input"
                value={expires}
                onChange={(e) => setExpires(e.target.value)}
                aria-label={t('share.expires')}
              >
                <option value="7">{t('share.expiresDays', { n: 7 })}</option>
                <option value="30">{t('share.expiresDays', { n: 30 })}</option>
                <option value="365">{t('share.expiresDays', { n: 365 })}</option>
                <option value="never">{t('share.never')}</option>
              </select>
              <button className="btn-secondary shrink-0" onClick={() => void createLink()}>
                <Icon name="link" className="h-4 w-4" /> {t('share.createLink')}
              </button>
            </div>
            {newLink && (
              <div className="mt-3 space-y-2 rounded-xl border border-green-200 bg-green-50 p-3">
                <p className="text-xs text-green-900">{t('share.linkOnce')}</p>
                <div className="flex gap-2">
                  <input
                    className="input font-mono text-xs"
                    readOnly
                    value={newLink}
                    onFocus={(e) => e.target.select()}
                    aria-label={t('share.links')}
                  />
                  <button className="btn-secondary shrink-0" onClick={() => void copy()}>
                    <Icon name={copied ? 'check' : 'copy'} className="h-4 w-4" />
                    {copied ? t('common.copied') : t('common.copy')}
                  </button>
                </div>
              </div>
            )}
            {sharing.links.length > 0 && (
              <ul className="mt-3 divide-y divide-stone-100 rounded-xl border border-stone-200">
                {sharing.links.map((l) => (
                  <li key={l.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                    <Icon name="link" className="h-4 w-4 text-stone-400" />
                    <div className="flex-1">
                      {t('share.linkCreated', { date: fmt(l.created_at) })}
                      <div className="text-xs text-stone-500">
                        {l.expires_at ? t('share.validUntil', { date: fmt(l.expires_at) }) : t('share.noExpiry')}
                      </div>
                    </div>
                    <button
                      className="btn-ghost text-red-700"
                      onClick={() =>
                        void run(async () => {
                          await del(`${base}/links/${l.id}`)
                          setSharing(await get<Sharing>(base))
                        })
                      }
                    >
                      {t('share.revoke')}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </Modal>
  )
}
