import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'
import Icon from '../components/Icon'
import { ErrorBox, Loading, formatMinutes } from '../components/ui'
import { get } from '../lib/api'
import type { RecipeSummary } from '../lib/types'

const SCOPES = ['all', 'mine', 'shared', 'users'] as const

export default function RecipeListPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const scope = (params.get('scope') as (typeof SCOPES)[number]) || 'all'
  const tag = params.get('tag') || ''
  const [q, setQ] = useState(params.get('q') || '')
  const [data, setData] = useState<{ items: RecipeSummary[]; total: number } | null>(null)
  const [tags, setTags] = useState<string[]>([])
  const [error, setError] = useState<unknown>(null)

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  useEffect(() => {
    get<string[]>('/api/recipes/tags').then(setTags).catch(() => {})
  }, [])

  useEffect(() => {
    const handle = setTimeout(() => {
      const qs = new URLSearchParams({ scope, limit: '200' })
      if (q.trim()) qs.set('q', q.trim())
      if (tag) qs.set('tag', tag)
      get<{ items: RecipeSummary[]; total: number }>(`/api/recipes?${qs}`)
        .then((d) => {
          setData(d)
          setError(null)
        })
        .catch(setError)
    }, 250)
    return () => clearTimeout(handle)
  }, [scope, tag, q])

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h1 className="text-3xl font-semibold">{t('recipes.title')}</h1>
        <div className="flex gap-2">
          <Link to="/import" className="btn-secondary">
            <Icon name="sparkles" className="h-4 w-4" /> {t('nav.import')}
          </Link>
          <Link to="/recipes/new" className="btn-primary">
            <Icon name="plus" className="h-4 w-4" /> {t('recipes.new')}
          </Link>
        </div>
      </div>

      <div className="relative">
        <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-stone-400" />
        <input
          type="search"
          className="input pl-10"
          placeholder={t('recipes.search')}
          aria-label={t('recipes.search')}
          value={q}
          maxLength={100}
          onChange={(e) => {
            setQ(e.target.value)
            setParam('q', e.target.value)
          }}
        />
      </div>

      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" role="tablist">
        {SCOPES.map((s) => (
          <button
            key={s}
            role="tab"
            aria-selected={scope === s}
            className={`shrink-0 rounded-full px-3 py-1.5 text-sm font-medium ${
              scope === s ? 'bg-stone-800 text-white' : 'bg-white text-stone-600 border border-stone-200 hover:bg-stone-50'
            }`}
            onClick={() => setParam('scope', s === 'all' ? '' : s)}
          >
            {t(`recipes.scope.${s}`)}
          </button>
        ))}
      </div>

      {tags.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {tags.map((tg) => (
            <button
              key={tg}
              className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                tag === tg ? 'border-brand-700 bg-brand-700 text-white' : 'border-brand-100 bg-brand-50 text-brand-800'
              }`}
              onClick={() => setParam('tag', tag === tg ? '' : tg)}
            >
              #{tg}
            </button>
          ))}
        </div>
      )}

      <ErrorBox error={error} />
      {!data ? (
        <Loading />
      ) : data.items.length === 0 ? (
        <div className="card flex flex-col items-center gap-3 px-6 py-14 text-center">
          <Icon name="book" className="h-10 w-10 text-brand-600" />
          <p className="text-lg font-medium">{q || tag ? t('recipes.noResults') : t('recipes.empty')}</p>
          {!q && !tag && <p className="max-w-md text-sm text-stone-500">{t('recipes.emptyHint')}</p>}
        </div>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {data.items.map((r) => (
            <li key={r.id}>
              <Link
                to={`/recipes/${r.id}`}
                className="card group flex h-full overflow-hidden transition hover:border-brand-200 hover:shadow-md sm:flex-col"
              >
                <div className="aspect-square w-28 shrink-0 bg-brand-50 sm:aspect-[16/10] sm:w-full">
                  {r.has_photo ? (
                    <img
                      src={`/api/recipes/${r.id}/photo`}
                      alt=""
                      loading="lazy"
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center font-serif text-4xl text-brand-200">
                      {r.title.charAt(0).toUpperCase()}
                    </div>
                  )}
                </div>
                <div className="flex min-w-0 flex-1 flex-col gap-1.5 p-3 sm:p-4">
                  <h2 className="line-clamp-2 text-lg font-semibold leading-snug group-hover:text-brand-800">
                    {r.title}
                  </h2>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-stone-500">
                    {r.total_time_minutes ? (
                      <span className="inline-flex items-center gap-1">
                        <Icon name="clock" className="h-3.5 w-3.5" /> {formatMinutes(t, r.total_time_minutes)}
                      </span>
                    ) : null}
                    {!r.is_mine && <span>{t('recipes.by', { name: r.owner_name })}</span>}
                    {r.is_mine && r.visibility === 'users' && (
                      <span className="inline-flex items-center gap-1">
                        <Icon name="users" className="h-3.5 w-3.5" /> {t('visibility.users')}
                      </span>
                    )}
                  </div>
                  {r.tags.length > 0 && (
                    <div className="mt-auto flex flex-wrap gap-1 pt-1">
                      {r.tags.slice(0, 4).map((tg) => (
                        <span key={tg} className="chip">
                          {tg}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
