import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import Icon from '../components/Icon'
import RecipeForm, { cleanRecipe } from '../components/RecipeForm'
import { ErrorBox, Loading, Spinner } from '../components/ui'
import { api, del, get, post, put } from '../lib/api'
import { emptyRecipe, type Recipe, type RecipeInput } from '../lib/types'

export default function RecipeEditPage() {
  const { id } = useParams()
  const isNew = !id
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [recipe, setRecipe] = useState<Recipe | null>(null)
  const [form, setForm] = useState<RecipeInput | null>(isNew ? { ...emptyRecipe(), visibility: 'private' } : null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (isNew) return
    get<Recipe>(`/api/recipes/${id}`)
      .then((r) => {
        setRecipe(r)
        setForm({ ...r, visibility: r.can_manage ? r.visibility : null })
      })
      .catch(setError)
  }, [id, isNew])

  if (!form) return error ? <ErrorBox error={error} /> : <Loading />

  async function save(e: React.FormEvent) {
    e.preventDefault()
    if (!form) return
    setBusy(true)
    setError(null)
    try {
      const data = cleanRecipe(form)
      const saved = isNew ? await post<Recipe>('/api/recipes', data) : await put<Recipe>(`/api/recipes/${id}`, data)
      navigate(`/recipes/${saved.id}`, { replace: true })
    } catch (err) {
      setError(err)
      setBusy(false)
    }
  }

  async function uploadPhoto(file: File) {
    const fd = new FormData()
    fd.append('file', file)
    setError(null)
    try {
      setRecipe(await api<Recipe>('PUT', `/api/recipes/${id}/photo`, fd))
    } catch (err) {
      setError(err)
    }
  }

  return (
    <form onSubmit={save} className="mx-auto max-w-3xl space-y-5 pb-24">
      <div className="flex items-center gap-2">
        <Link to={isNew ? '/' : `/recipes/${id}`} className="btn-ghost -ml-2">
          <Icon name="left" className="h-4 w-4" /> {t('common.back')}
        </Link>
        <h1 className="text-2xl font-semibold">{isNew ? t('recipes.new') : t('recipe.editTitle')}</h1>
      </div>

      {!isNew && recipe && (
        <section className="card flex items-center gap-4 p-4">
          <div className="h-20 w-20 shrink-0 overflow-hidden rounded-xl bg-brand-50">
            {recipe.has_photo ? (
              <img
                src={`/api/recipes/${recipe.id}/photo?v=${encodeURIComponent(recipe.updated_at)}`}
                alt=""
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="flex h-full items-center justify-center text-brand-200">
                <Icon name="image" className="h-8 w-8" />
              </div>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => e.target.files?.[0] && void uploadPhoto(e.target.files[0])}
            />
            <button type="button" className="btn-secondary" onClick={() => fileRef.current?.click()}>
              <Icon name="camera" className="h-4 w-4" /> {recipe.has_photo ? t('recipe.changePhoto') : t('recipe.addPhoto')}
            </button>
            {recipe.has_photo && (
              <button
                type="button"
                className="btn-ghost text-red-700"
                onClick={async () => {
                  await del(`/api/recipes/${recipe.id}/photo`)
                  setRecipe({ ...recipe, has_photo: false })
                }}
              >
                {t('recipe.removePhoto')}
              </button>
            )}
          </div>
        </section>
      )}

      <RecipeForm value={form} onChange={setForm} showVisibility={isNew || !!recipe?.can_manage} />

      <ErrorBox error={error} />
      <div className="fixed inset-x-0 bottom-16 z-10 border-t border-stone-200 bg-white/95 p-3 backdrop-blur sm:static sm:border-0 sm:bg-transparent sm:p-0">
        <div className="mx-auto flex max-w-3xl justify-end gap-2">
          <Link to={isNew ? '/' : `/recipes/${id}`} className="btn-secondary">
            {t('common.cancel')}
          </Link>
          <button className="btn-primary" disabled={busy || !form.title.trim()}>
            {busy && <Spinner className="h-4 w-4" />} {t('common.save')}
          </button>
        </div>
      </div>
    </form>
  )
}
