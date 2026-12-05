import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { parseServings, scaleQuantity } from '../lib/scale'
import type { Ingredient, PublicRecipe, Step } from '../lib/types'
import Icon from './Icon'
import { formatMinutes } from './ui'

function groupBySection<T extends { section: string }>(items: T[]): { section: string; items: T[] }[] {
  const groups: { section: string; items: T[] }[] = []
  for (const item of items) {
    const last = groups[groups.length - 1]
    if (last && last.section === item.section) last.items.push(item)
    else groups.push({ section: item.section, items: [item] })
  }
  return groups
}

type DisplayRecipe = Pick<
  PublicRecipe,
  'title' | 'description' | 'servings' | 'prep_time_minutes' | 'cook_time_minutes' | 'tags' | 'notes' | 'ingredients' | 'steps'
>

/** Read-only recipe rendering. All values are rendered as text (React escapes them). */
export default function RecipeDisplay({
  recipe,
  photoUrl,
  headerExtra,
}: {
  recipe: DisplayRecipe
  photoUrl?: string | null
  headerExtra?: React.ReactNode
}) {
  const { t, i18n } = useTranslation()
  const baseServings = parseServings(recipe.servings)
  const [servings, setServings] = useState<number | null>(baseServings)
  const factor = baseServings && servings ? servings / baseServings : 1
  const [done, setDone] = useState<Set<number>>(new Set())

  const toggleStep = (i: number) =>
    setDone((prev) => {
      const next = new Set(prev)
      if (next.has(i)) next.delete(i)
      else next.add(i)
      return next
    })

  let stepIndex = 0
  return (
    <article className="space-y-6">
      <header className="space-y-3">
        {photoUrl && (
          <img src={photoUrl} alt="" className="max-h-96 w-full rounded-2xl object-cover shadow-sm print:max-h-60" />
        )}
        <h1 className="text-3xl font-semibold leading-tight sm:text-4xl">{recipe.title}</h1>
        {headerExtra}
        <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-stone-600">
          {recipe.prep_time_minutes ? (
            <span className="inline-flex items-center gap-1.5">
              <Icon name="clock" className="h-4 w-4" /> {t('recipe.prep')}: {formatMinutes(t, recipe.prep_time_minutes)}
            </span>
          ) : null}
          {recipe.cook_time_minutes ? (
            <span className="inline-flex items-center gap-1.5">
              <Icon name="flame" className="h-4 w-4" /> {t('recipe.cook')}: {formatMinutes(t, recipe.cook_time_minutes)}
            </span>
          ) : null}
        </div>
        {recipe.tags.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {recipe.tags.map((tg) => (
              <span key={tg} className="chip">
                {tg}
              </span>
            ))}
          </div>
        )}
        {recipe.description && <p className="whitespace-pre-line text-stone-700">{recipe.description}</p>}
      </header>

      <div className="grid gap-6 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <section className="card h-fit p-5 md:sticky md:top-20" aria-labelledby="ingredients-h">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 id="ingredients-h" className="text-xl font-semibold">
              {t('recipe.ingredients')}
            </h2>
            {baseServings ? (
              <div className="no-print flex items-center gap-1" aria-label={t('recipe.servings')}>
                <button
                  className="btn-icon h-8 w-8 border border-stone-200"
                  onClick={() => setServings((s) => Math.max(1, (s ?? baseServings) - 1))}
                  aria-label={t('recipe.lessServings')}
                >
                  −
                </button>
                <span className="min-w-16 text-center text-sm font-medium" aria-live="polite">
                  {servings} {t('recipe.servingsShort')}
                </span>
                <button
                  className="btn-icon h-8 w-8 border border-stone-200"
                  onClick={() => setServings((s) => (s ?? baseServings) + 1)}
                  aria-label={t('recipe.moreServings')}
                >
                  +
                </button>
              </div>
            ) : null}
          </div>
          {recipe.servings && (
            <p className="mb-3 text-sm text-stone-500">
              {factor !== 1 ? t('recipe.scaledFrom', { servings: recipe.servings }) : recipe.servings}
            </p>
          )}
          {recipe.ingredients.length === 0 && <p className="text-sm text-stone-500">—</p>}
          {groupBySection<Ingredient>(recipe.ingredients).map((g, gi) => (
            <div key={gi} className="mb-3 last:mb-0">
              {g.section && <h3 className="mb-1 mt-2 font-sans text-sm font-semibold text-brand-800">{g.section}</h3>}
              <ul className="divide-y divide-stone-100">
                {g.items.map((ing, i) => (
                  <li key={i} className="flex gap-3 py-1.5">
                    <span className="w-20 shrink-0 text-right font-medium tabular-nums text-stone-900">
                      {scaleQuantity(ing.quantity, factor, i18n.language)} {ing.unit}
                    </span>
                    <span>
                      {ing.name}
                      {ing.note && <span className="text-stone-500">, {ing.note}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>

        <section aria-labelledby="steps-h">
          <h2 id="steps-h" className="mb-3 text-xl font-semibold">
            {t('recipe.steps')}
          </h2>
          {groupBySection<Step>(recipe.steps).map((g, gi) => (
            <div key={gi} className="mb-4">
              {g.section && <h3 className="mb-2 font-sans text-sm font-semibold text-brand-800">{g.section}</h3>}
              <ol className="space-y-3">
                {g.items.map((step) => {
                  const idx = stepIndex++
                  const isDone = done.has(idx)
                  return (
                    <li key={idx}>
                      <button
                        type="button"
                        onClick={() => toggleStep(idx)}
                        className={`flex w-full gap-3 rounded-xl p-2 text-left transition hover:bg-white ${
                          isDone ? 'opacity-45' : ''
                        }`}
                        aria-pressed={isDone}
                      >
                        <span
                          className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${
                            isDone ? 'bg-green-600 text-white' : 'bg-brand-100 text-brand-800'
                          }`}
                        >
                          {isDone ? <Icon name="check" className="h-4 w-4" /> : idx + 1}
                        </span>
                        <span className={`whitespace-pre-line pt-0.5 leading-relaxed ${isDone ? 'line-through' : ''}`}>
                          {step.text}
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ol>
            </div>
          ))}
          {recipe.notes && (
            <div className="mt-6 rounded-xl border border-amber-200 bg-amber-50 p-4">
              <h3 className="mb-1 font-sans text-sm font-semibold text-amber-900">{t('recipe.notes')}</h3>
              <p className="whitespace-pre-line text-sm text-amber-950">{recipe.notes}</p>
            </div>
          )}
        </section>
      </div>
    </article>
  )
}
