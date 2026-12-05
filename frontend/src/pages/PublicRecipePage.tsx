import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import LanguageSwitch from '../components/LanguageSwitch'
import RecipeDisplay from '../components/RecipeDisplay'
import { Loading } from '../components/ui'
import { get } from '../lib/api'
import type { PublicRecipe } from '../lib/types'

export default function PublicRecipePage() {
  const { token } = useParams()
  const { t } = useTranslation()
  const [recipe, setRecipe] = useState<PublicRecipe | null>(null)
  const [notFound, setNotFound] = useState(false)

  useEffect(() => {
    // Keep share links out of search engines even if someone posts them publicly.
    const meta = document.createElement('meta')
    meta.name = 'robots'
    meta.content = 'noindex, nofollow'
    document.head.appendChild(meta)
    return () => meta.remove()
  }, [])

  useEffect(() => {
    get<PublicRecipe>(`/api/public/${encodeURIComponent(token ?? '')}`)
      .then((r) => {
        setRecipe(r)
        document.title = r.title
      })
      .catch(() => setNotFound(true))
  }, [token])

  return (
    <div className="min-h-dvh">
      <header className="no-print border-b border-stone-200 bg-paper/90">
        <div className="mx-auto flex h-14 max-w-5xl items-center gap-2 px-4">
          <img src="/icon.svg" alt="" className="h-7 w-7" />
          <span className="font-serif text-lg font-semibold">{t('app.name')}</span>
          <div className="ml-auto">
            <LanguageSwitch />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        {notFound ? (
          <div className="card mx-auto max-w-md p-8 text-center">
            <h1 className="mb-2 text-2xl font-semibold">{t('public.notFound')}</h1>
            <p className="text-stone-600">{t('public.notFoundHint')}</p>
          </div>
        ) : !recipe ? (
          <Loading />
        ) : (
          <>
            <RecipeDisplay
              recipe={recipe}
              photoUrl={recipe.has_photo ? `/api/public/${encodeURIComponent(token ?? '')}/photo` : null}
              headerExtra={<p className="text-sm text-stone-500">{t('public.sharedBy', { name: recipe.owner_name })}</p>}
            />
          </>
        )}
      </main>
    </div>
  )
}
