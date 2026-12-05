import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import Icon from '../components/Icon'
import RecipeDisplay from '../components/RecipeDisplay'
import ShareDialog from '../components/ShareDialog'
import { ErrorBox, Loading } from '../components/ui'
import { del, get } from '../lib/api'
import type { Recipe } from '../lib/types'

/** Keeps the screen on while cooking (Screen Wake Lock API, where supported). */
function useWakeLock(active: boolean) {
  const lock = useRef<WakeLockSentinel | null>(null)
  useEffect(() => {
    if (!active || !('wakeLock' in navigator)) return
    let cancelled = false
    const request = () =>
      navigator.wakeLock
        .request('screen')
        .then((l) => {
          if (cancelled) void l.release()
          else lock.current = l
        })
        .catch(() => {})
    void request()
    const onVisible = () => document.visibilityState === 'visible' && void request()
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      cancelled = true
      document.removeEventListener('visibilitychange', onVisible)
      void lock.current?.release()
      lock.current = null
    }
  }, [active])
}

export default function RecipeViewPage() {
  const { id } = useParams()
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [recipe, setRecipe] = useState<Recipe | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [sharing, setSharing] = useState(false)
  const [cooking, setCooking] = useState(false)
  useWakeLock(cooking)

  useEffect(() => {
    get<Recipe>(`/api/recipes/${id}`).then(setRecipe).catch(setError)
  }, [id])

  if (error) return <ErrorBox error={error} />
  if (!recipe) return <Loading />

  async function remove() {
    if (!confirm(t('recipe.confirmDelete'))) return
    try {
      await del(`/api/recipes/${id}`)
      navigate('/', { replace: true })
    } catch (e) {
      setError(e)
    }
  }

  const wakeLockSupported = 'wakeLock' in navigator

  return (
    <div className="space-y-4">
      <div className="no-print flex flex-wrap items-center gap-2">
        <Link to="/" className="btn-ghost -ml-2">
          <Icon name="left" className="h-4 w-4" /> {t('common.back')}
        </Link>
        <div className="ml-auto flex flex-wrap gap-2">
          {wakeLockSupported && (
            <button
              className={cooking ? 'btn-primary' : 'btn-secondary'}
              onClick={() => setCooking((c) => !c)}
              aria-pressed={cooking}
              title={t('recipe.cookingModeHint')}
            >
              <Icon name="flame" className="h-4 w-4" /> {t('recipe.cookingMode')}
            </button>
          )}
          <button className="btn-secondary hidden sm:inline-flex" onClick={() => window.print()}>
            <Icon name="printer" className="h-4 w-4" />
            <span className="hidden sm:inline">{t('recipe.print')}</span>
          </button>
          {recipe.can_manage && (
            <button className="btn-secondary" onClick={() => setSharing(true)}>
              <Icon name="share" className="h-4 w-4" /> {t('share.button')}
            </button>
          )}
          {recipe.can_edit && (
            <Link to={`/recipes/${id}/edit`} className="btn-primary">
              <Icon name="edit" className="h-4 w-4" /> {t('common.edit')}
            </Link>
          )}
        </div>
      </div>

      {cooking && <div className="no-print alert-ok">{t('recipe.cookingModeOn')}</div>}

      <RecipeDisplay
        recipe={recipe}
        photoUrl={recipe.has_photo ? `/api/recipes/${recipe.id}/photo?v=${encodeURIComponent(recipe.updated_at)}` : null}
        headerExtra={
          <p className="flex flex-wrap items-center gap-2 text-sm text-stone-500">
            {recipe.can_manage ? (
              <span className="inline-flex items-center gap-1">
                <Icon name={recipe.visibility === 'users' ? 'users' : 'lock'} className="h-4 w-4" />
                {t(`visibility.${recipe.visibility}`)}
              </span>
            ) : (
              <span>{t('recipes.by', { name: recipe.owner.display_name })}</span>
            )}
            {recipe.source_note && <span>· {recipe.source_note}</span>}
          </p>
        }
      />

      {recipe.can_manage && (
        <div className="no-print border-t border-stone-200 pt-4">
          <button className="btn-danger" onClick={remove}>
            <Icon name="trash" className="h-4 w-4" /> {t('recipe.delete')}
          </button>
        </div>
      )}

      {sharing && (
        <ShareDialog
          recipeId={recipe.id}
          onClose={() => setSharing(false)}
          onVisibilityChange={(v) => setRecipe({ ...recipe, visibility: v })}
        />
      )}
    </div>
  )
}
