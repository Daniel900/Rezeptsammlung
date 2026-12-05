import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import Icon from '../components/Icon'
import RecipeForm, { cleanRecipe } from '../components/RecipeForm'
import { ErrorBox, Loading, Spinner, errorMessage } from '../components/ui'
import { ApiError, get, post, put } from '../lib/api'
import type { DraftRecipe, ImportItem, ImportJob, RecipeInput, Visibility } from '../lib/types'

function toInput(d: DraftRecipe): RecipeInput {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { uncertain, ...rest } = d
  return { ...rest, visibility: null }
}

export default function ImportJobPage() {
  const { jobId } = useParams()
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [job, setJob] = useState<ImportJob | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [editing, setEditing] = useState<ImportItem | null>(null)
  const [draft, setDraft] = useState<RecipeInput | null>(null)
  const [extraTags, setExtraTags] = useState('')
  const [visibility, setVisibility] = useState<Visibility>('private')
  const [saving, setSaving] = useState(false)

  const applyJob = useCallback((j: ImportJob, initSelection = false) => {
    setJob(j)
    setSelected((prev) => {
      const pending = j.items.filter((i) => i.status === 'pending')
      if (initSelection || prev.size === 0) {
        return new Set(pending.filter((i) => i.possible_duplicate_of.length === 0 && i.recipe.title).map((i) => i.id))
      }
      return new Set([...prev].filter((id) => pending.some((i) => i.id === id)))
    })
  }, [])

  const running = job?.status === 'queued' || job?.status === 'running'

  useEffect(() => {
    get<ImportJob>(`/api/imports/${jobId}`).then((j) => applyJob(j, true)).catch(setError)
  }, [jobId, applyJob])

  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => {
      get<ImportJob>(`/api/imports/${jobId}`)
        .then((j) => applyJob(j, j.status === 'done'))
        .catch(setError)
    }, 2000)
    return () => clearInterval(timer)
  }, [running, jobId, applyJob])

  if (error && !job) return <ErrorBox error={error} />
  if (!job) return <Loading />

  const act = async (fn: () => Promise<ImportJob>) => {
    setError(null)
    try {
      applyJob(await fn())
    } catch (e) {
      setError(e)
    }
  }

  const pending = job.items.filter((i) => i.status === 'pending')
  const saved = job.items.filter((i) => i.status === 'saved')
  const failedPages = job.pages.filter((p) => p.status === 'failed')
  const progress = job.pages_total ? Math.round((job.pages_done / job.pages_total) * 100) : 0

  async function saveSelected() {
    if (!job) return
    const items = job.items.filter((i) => selected.has(i.id) && i.status === 'pending')
    if (items.some((i) => !i.recipe.title.trim())) {
      setError(new Error('title_missing'))
      return
    }
    setSaving(true)
    setError(null)
    try {
      await post(`/api/imports/${job.id}/save`, {
        items: items.map((i) => ({ item_id: i.id, recipe: cleanRecipe(toInput(i.recipe)) })),
        extra_tags: extraTags.split(',').map((s) => s.trim()).filter(Boolean),
        visibility,
      })
      const updated = await get<ImportJob>(`/api/imports/${job.id}`)
      applyJob(updated)
      if (updated.items.every((i) => i.status !== 'pending')) navigate('/')
    } catch (e) {
      setError(e)
    } finally {
      setSaving(false)
    }
  }

  async function saveDraft() {
    if (!editing || !draft || !job) return
    await act(() =>
      put<ImportJob>(`/api/imports/${job.id}/items/${editing.id}`, { recipe: cleanRecipe(draft) }),
    )
    setEditing(null)
  }

  // ---- Editing a single draft ----
  if (editing && draft) {
    return (
      <div className="mx-auto max-w-3xl space-y-5 pb-24">
        <div className="flex items-center gap-2">
          <button className="btn-ghost -ml-2" onClick={() => setEditing(null)}>
            <Icon name="left" className="h-4 w-4" /> {t('import.backToList')}
          </button>
          <span className="text-sm text-stone-500">
            {t('import.fromPages', { pages: editing.source_pages.join(', ') })}
          </span>
        </div>
        <RecipeForm value={draft} onChange={setDraft} uncertain={editing.recipe.uncertain} />
        <ErrorBox error={error} />
        <div className="fixed inset-x-0 bottom-16 z-10 border-t border-stone-200 bg-white/95 p-3 backdrop-blur sm:static sm:border-0 sm:bg-transparent sm:p-0">
          <div className="mx-auto flex max-w-3xl justify-end gap-2">
            <button className="btn-secondary" onClick={() => setEditing(null)}>
              {t('common.cancel')}
            </button>
            <button className="btn-primary" disabled={!draft.title.trim()} onClick={() => void saveDraft()}>
              {t('import.applyChanges')}
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="flex items-center gap-2">
        <Link to="/import" className="btn-ghost -ml-2">
          <Icon name="left" className="h-4 w-4" /> {t('common.back')}
        </Link>
      </div>
      <div>
        <h1 className="text-2xl font-semibold">{t('import.reviewTitle')}</h1>
        <p className="truncate text-sm text-stone-500">{job.source_names.join(', ')}</p>
      </div>

      {running && (
        <section className="card space-y-3 p-5" aria-live="polite">
          <div className="flex items-center gap-2 font-medium">
            <Spinner /> {t('import.analysing', { done: job.pages_done, total: job.pages_total })}
          </div>
          <div className="h-2.5 overflow-hidden rounded-full bg-stone-100">
            <div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${Math.max(progress, 4)}%` }} />
          </div>
          <p className="text-sm text-stone-500">{t('import.analysingHint')}</p>
        </section>
      )}

      {job.status === 'failed' && (
        <div className="alert-error">
          {t('import.failed')} {job.error && `(${errorMessage(t, new ApiError(0, job.error))})`}
        </div>
      )}

      {failedPages.length > 0 && !running && (
        <section className="alert-warn space-y-2">
          <p className="font-semibold">{t('import.failedPages')}</p>
          <ul className="space-y-1">
            {failedPages.map((p) => (
              <li key={p.page_no} className="flex items-center gap-2">
                <span className="flex-1">
                  {t('import.page', { n: p.page_no })} ({p.source_name}) – {t(`errors.${p.error}`, { defaultValue: p.error ?? '' })}
                </span>
                <button
                  className="btn-secondary py-1"
                  onClick={() => void act(() => post<ImportJob>(`/api/imports/${job.id}/pages/${p.page_no}/retry`))}
                >
                  <Icon name="refresh" className="h-4 w-4" /> {t('import.retry')}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!running && job.items.length === 0 && job.status === 'done' && (
        <div className="card p-6 text-center text-stone-600">{t('import.nothingFound')}</div>
      )}

      {job.items.length > 0 && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-stone-600">
              {t('import.found', { n: job.items.length })}
              {saved.length > 0 && ` · ${t('import.savedCount', { n: saved.length })}`}
            </p>
            {pending.length > 1 && (
              <div className="flex gap-1 text-sm">
                <button className="btn-ghost py-1" onClick={() => setSelected(new Set(pending.map((i) => i.id)))}>
                  {t('import.selectAll')}
                </button>
                <button className="btn-ghost py-1" onClick={() => setSelected(new Set())}>
                  {t('import.selectNone')}
                </button>
              </div>
            )}
          </div>

          <ul className="space-y-3">
            {job.items.map((item, idx) => {
              const r = item.recipe
              const next = job.items[idx + 1]
              const isPending = item.status === 'pending'
              return (
                <li
                  key={item.id}
                  className={`card p-4 ${item.status === 'discarded' ? 'opacity-50' : ''} ${
                    selected.has(item.id) ? 'border-brand-600 ring-1 ring-brand-600' : ''
                  }`}
                >
                  <div className="flex items-start gap-3">
                    {isPending ? (
                      <input
                        type="checkbox"
                        className="mt-1.5 h-5 w-5 accent-brand-700"
                        checked={selected.has(item.id)}
                        aria-label={t('import.select', { title: r.title || t('import.untitled') })}
                        onChange={(e) =>
                          setSelected((prev) => {
                            const s = new Set(prev)
                            if (e.target.checked) s.add(item.id)
                            else s.delete(item.id)
                            return s
                          })
                        }
                      />
                    ) : (
                      <span className="mt-1 w-5 text-green-700">{item.status === 'saved' && <Icon name="check" />}</span>
                    )}
                    <div className="min-w-0 flex-1">
                      <h2 className="font-sans text-lg font-semibold leading-snug">
                        {r.title || <span className="italic text-stone-400">{t('import.untitled')}</span>}
                      </h2>
                      <p className="text-xs text-stone-500">
                        {t('import.summary', {
                          ingredients: r.ingredients.length,
                          steps: r.steps.length,
                          pages: item.source_pages.join(', '),
                        })}
                        {item.edited && ` · ${t('import.edited')}`}
                      </p>
                      {r.ingredients.length > 0 && (
                        <p className="mt-1 line-clamp-2 text-sm text-stone-600">
                          {r.ingredients.map((i) => i.name).join(' · ')}
                        </p>
                      )}
                      <div className="mt-2 space-y-1">
                        {(r.uncertain?.length ?? 0) > 0 && (
                          <p className="flex items-center gap-1 text-xs text-amber-800">
                            <Icon name="alert" className="h-3.5 w-3.5" /> {t('import.uncertainCount', { n: r.uncertain!.length })}
                          </p>
                        )}
                        {item.possible_duplicate_of.map((d) => (
                          <p key={d.id} className="text-xs text-amber-800">
                            {t('import.duplicate')}{' '}
                            <Link className="underline" to={`/recipes/${d.id}`}>
                              {d.title}
                            </Link>
                          </p>
                        ))}
                        {item.status === 'saved' && item.saved_recipe_id && (
                          <Link className="text-sm text-brand-800 underline" to={`/recipes/${item.saved_recipe_id}`}>
                            {t('import.openSaved')}
                          </Link>
                        )}
                      </div>
                    </div>
                  </div>
                  {item.status !== 'saved' && (
                    <div className="mt-3 flex flex-wrap justify-end gap-2 border-t border-stone-100 pt-3">
                      {isPending && next && next.status === 'pending' && (
                        <button
                          className="btn-ghost py-1 text-sm"
                          title={t('import.mergeHint')}
                          onClick={() =>
                            void act(() =>
                              post<ImportJob>(`/api/imports/${job.id}/merge?first=${item.id}&second=${next.id}`),
                            )
                          }
                        >
                          <Icon name="merge" className="h-4 w-4" /> {t('import.mergeNext')}
                        </button>
                      )}
                      <button
                        className="btn-ghost py-1 text-sm"
                        onClick={() => void act(() => post<ImportJob>(`/api/imports/${job.id}/items/${item.id}/discard`))}
                      >
                        {isPending ? t('import.discard') : t('import.restore')}
                      </button>
                      {isPending && (
                        <button
                          className="btn-secondary py-1 text-sm"
                          onClick={() => {
                            setDraft(toInput(item.recipe))
                            setEditing(item)
                            window.scrollTo(0, 0)
                          }}
                        >
                          <Icon name="edit" className="h-4 w-4" /> {t('import.review')}
                        </button>
                      )}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>

          {pending.length > 0 && (
            <section className="card space-y-4 p-4 sm:p-5">
              <h2 className="text-lg font-semibold">{t('import.saveOptions')}</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="label" htmlFor="extra-tags">
                    {t('import.extraTags')}
                  </label>
                  <input
                    id="extra-tags"
                    className="input"
                    placeholder={t('import.extraTagsPlaceholder')}
                    value={extraTags}
                    onChange={(e) => setExtraTags(e.target.value)}
                  />
                </div>
                <div>
                  <label className="label" htmlFor="bulk-visibility">
                    {t('share.visibility')}
                  </label>
                  <select
                    id="bulk-visibility"
                    className="input"
                    value={visibility}
                    onChange={(e) => setVisibility(e.target.value as Visibility)}
                  >
                    <option value="private">{t('visibility.private')}</option>
                    <option value="users">{t('visibility.users')}</option>
                  </select>
                </div>
              </div>
              {error instanceof Error && error.message === 'title_missing' ? (
                <div className="alert-error">{t('import.titleMissing')}</div>
              ) : (
                <ErrorBox error={error} />
              )}
              <div className="flex justify-end">
                <button className="btn-primary" disabled={saving || selected.size === 0} onClick={() => void saveSelected()}>
                  {saving && <Spinner className="h-4 w-4" />}
                  {t('import.saveSelected', { n: selected.size })}
                </button>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  )
}
