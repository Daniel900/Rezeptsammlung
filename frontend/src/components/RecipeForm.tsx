import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { parseIngredientLines } from '../lib/parseIngredients'
import type { Ingredient, RecipeInput, Step, Visibility } from '../lib/types'
import Icon from './Icon'

function move<T>(arr: T[], from: number, to: number): T[] {
  if (to < 0 || to >= arr.length) return arr
  const next = [...arr]
  const [item] = next.splice(from, 1)
  next.splice(to, 0, item)
  return next
}

function toInt(v: string): number | null {
  if (!v.trim()) return null
  const n = parseInt(v, 10)
  return Number.isFinite(n) && n >= 0 ? n : null
}

/** Remove empty rows before saving. */
export function cleanRecipe<T extends RecipeInput>(r: T): T {
  return {
    ...r,
    title: r.title.trim(),
    ingredients: r.ingredients.filter((i) => i.name.trim()),
    steps: r.steps.filter((s) => s.text.trim()),
  }
}

export default function RecipeForm({
  value,
  onChange,
  showVisibility = false,
  uncertain,
}: {
  value: RecipeInput
  onChange: (r: RecipeInput) => void
  showVisibility?: boolean
  uncertain?: string[]
}) {
  const { t } = useTranslation()
  const [tagInput, setTagInput] = useState(value.tags.join(', '))
  const [pasteOpen, setPasteOpen] = useState(false)
  const [pasteText, setPasteText] = useState('')
  const set = <K extends keyof RecipeInput>(key: K, v: RecipeInput[K]) => onChange({ ...value, [key]: v })

  const setIng = (i: number, patch: Partial<Ingredient>) =>
    set('ingredients', value.ingredients.map((ing, j) => (j === i ? { ...ing, ...patch } : ing)))
  const setStep = (i: number, patch: Partial<Step>) =>
    set('steps', value.steps.map((s, j) => (j === i ? { ...s, ...patch } : s)))
  const lastSection = (arr: { section: string }[]) => (arr.length ? arr[arr.length - 1].section : '')

  return (
    <div className="space-y-6">
      {uncertain && uncertain.length > 0 && (
        <div className="alert-warn">
          <p className="mb-1 flex items-center gap-1.5 font-semibold">
            <Icon name="alert" className="h-4 w-4" /> {t('import.uncertainTitle')}
          </p>
          <ul className="list-disc space-y-0.5 pl-5">
            {uncertain.map((u, i) => (
              <li key={i}>{u}</li>
            ))}
          </ul>
        </div>
      )}

      <section className="card space-y-4 p-4 sm:p-5">
        <div>
          <label className="label" htmlFor="title">
            {t('recipe.titleField')} *
          </label>
          <input
            id="title"
            className="input text-lg font-medium"
            required
            maxLength={200}
            value={value.title}
            onChange={(e) => set('title', e.target.value)}
          />
        </div>
        <div>
          <label className="label" htmlFor="description">
            {t('recipe.description')}
          </label>
          <textarea
            id="description"
            className="input min-h-16"
            rows={2}
            maxLength={20000}
            value={value.description}
            onChange={(e) => set('description', e.target.value)}
          />
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="col-span-2 sm:col-span-2">
            <label className="label" htmlFor="servings">
              {t('recipe.servings')}
            </label>
            <input
              id="servings"
              className="input"
              placeholder={t('recipe.servingsPlaceholder')}
              maxLength={50}
              value={value.servings}
              onChange={(e) => set('servings', e.target.value)}
            />
          </div>
          <div>
            <label className="label" htmlFor="prep">
              {t('recipe.prepMinutes')}
            </label>
            <input
              id="prep"
              className="input"
              inputMode="numeric"
              value={value.prep_time_minutes ?? ''}
              onChange={(e) => set('prep_time_minutes', toInt(e.target.value))}
            />
          </div>
          <div>
            <label className="label" htmlFor="cook">
              {t('recipe.cookMinutes')}
            </label>
            <input
              id="cook"
              className="input"
              inputMode="numeric"
              value={value.cook_time_minutes ?? ''}
              onChange={(e) => set('cook_time_minutes', toInt(e.target.value))}
            />
          </div>
        </div>
        <div>
          <label className="label" htmlFor="tags">
            {t('recipe.tags')}
          </label>
          <input
            id="tags"
            className="input"
            placeholder={t('recipe.tagsPlaceholder')}
            value={tagInput}
            onChange={(e) => {
              setTagInput(e.target.value)
              set(
                'tags',
                Array.from(
                  new Set(
                    e.target.value
                      .split(',')
                      .map((s) => s.trim().toLowerCase().slice(0, 50))
                      .filter(Boolean),
                  ),
                ).slice(0, 30),
              )
            }}
          />
        </div>
        {showVisibility && (
          <div>
            <label className="label" htmlFor="visibility">
              {t('share.visibility')}
            </label>
            <select
              id="visibility"
              className="input"
              value={value.visibility ?? 'private'}
              onChange={(e) => set('visibility', e.target.value as Visibility)}
            >
              <option value="private">{t('visibility.private')}</option>
              <option value="users">{t('visibility.users')}</option>
            </select>
          </div>
        )}
      </section>

      <section className="card space-y-3 p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xl font-semibold">{t('recipe.ingredients')}</h2>
          <button type="button" className="btn-ghost text-sm" onClick={() => setPasteOpen((o) => !o)}>
            {t('recipe.pasteList')}
          </button>
        </div>
        {pasteOpen && (
          <div className="space-y-2 rounded-xl bg-stone-50 p-3">
            <textarea
              className="input font-mono text-sm"
              rows={6}
              placeholder={t('recipe.pastePlaceholder')}
              value={pasteText}
              onChange={(e) => setPasteText(e.target.value)}
              aria-label={t('recipe.pasteList')}
            />
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                set('ingredients', [...value.ingredients, ...parseIngredientLines(pasteText, lastSection(value.ingredients))])
                setPasteText('')
                setPasteOpen(false)
              }}
            >
              {t('recipe.pasteAdd')}
            </button>
          </div>
        )}
        <p className="text-xs text-stone-500">{t('recipe.sectionHint')}</p>
        <ul className="space-y-2">
          {value.ingredients.map((ing, i) => (
            <li key={i} className="rounded-xl border border-stone-200 p-2">
              <div className="grid grid-cols-[4.5rem_4.5rem_minmax(0,1fr)] gap-2 sm:grid-cols-[5rem_5rem_minmax(0,2fr)_minmax(0,1.3fr)_minmax(0,1fr)]">
                <input
                  className="input px-2"
                  placeholder={t('recipe.qty')}
                  aria-label={t('recipe.qty')}
                  maxLength={50}
                  value={ing.quantity}
                  onChange={(e) => setIng(i, { quantity: e.target.value })}
                />
                <input
                  className="input px-2"
                  placeholder={t('recipe.unit')}
                  aria-label={t('recipe.unit')}
                  maxLength={50}
                  value={ing.unit}
                  onChange={(e) => setIng(i, { unit: e.target.value })}
                />
                <input
                  className="input"
                  placeholder={t('recipe.ingredientName')}
                  aria-label={t('recipe.ingredientName')}
                  maxLength={200}
                  value={ing.name}
                  onChange={(e) => setIng(i, { name: e.target.value })}
                />
                <input
                  className="input col-span-2 sm:col-span-1"
                  placeholder={t('recipe.note')}
                  aria-label={t('recipe.note')}
                  maxLength={200}
                  value={ing.note}
                  onChange={(e) => setIng(i, { note: e.target.value })}
                />
                <input
                  className="input text-xs text-brand-800"
                  placeholder={t('recipe.section')}
                  aria-label={t('recipe.section')}
                  maxLength={100}
                  value={ing.section}
                  onChange={(e) => setIng(i, { section: e.target.value })}
                />
              </div>
              <div className="mt-1 flex justify-end gap-1">
                <button type="button" className="btn-icon h-8 w-8" disabled={i === 0} aria-label={t('common.moveUp')}
                  onClick={() => set('ingredients', move(value.ingredients, i, i - 1))}>
                  <Icon name="up" className="h-4 w-4" />
                </button>
                <button type="button" className="btn-icon h-8 w-8" disabled={i === value.ingredients.length - 1}
                  aria-label={t('common.moveDown')} onClick={() => set('ingredients', move(value.ingredients, i, i + 1))}>
                  <Icon name="down" className="h-4 w-4" />
                </button>
                <button type="button" className="btn-icon h-8 w-8 hover:text-red-700" aria-label={t('common.remove')}
                  onClick={() => set('ingredients', value.ingredients.filter((_, j) => j !== i))}>
                  <Icon name="trash" className="h-4 w-4" />
                </button>
              </div>
            </li>
          ))}
        </ul>
        <button
          type="button"
          className="btn-secondary"
          onClick={() =>
            set('ingredients', [
              ...value.ingredients,
              { section: lastSection(value.ingredients), quantity: '', unit: '', name: '', note: '' },
            ])
          }
        >
          <Icon name="plus" className="h-4 w-4" /> {t('recipe.addIngredient')}
        </button>
      </section>

      <section className="card space-y-3 p-4 sm:p-5">
        <h2 className="text-xl font-semibold">{t('recipe.steps')}</h2>
        <ol className="space-y-2">
          {value.steps.map((step, i) => (
            <li key={i} className="flex gap-2 rounded-xl border border-stone-200 p-2">
              <span className="mt-2 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-100 text-sm font-semibold text-brand-800">
                {i + 1}
              </span>
              <div className="min-w-0 flex-1 space-y-2">
                <textarea
                  className="input"
                  rows={3}
                  maxLength={5000}
                  aria-label={t('recipe.stepN', { n: i + 1 })}
                  value={step.text}
                  onChange={(e) => setStep(i, { text: e.target.value })}
                />
                <div className="flex items-center gap-1">
                  <input
                    className="input max-w-56 py-1 text-xs text-brand-800"
                    placeholder={t('recipe.section')}
                    aria-label={t('recipe.section')}
                    maxLength={100}
                    value={step.section}
                    onChange={(e) => setStep(i, { section: e.target.value })}
                  />
                  <span className="flex-1" />
                  <button type="button" className="btn-icon h-8 w-8" disabled={i === 0} aria-label={t('common.moveUp')}
                    onClick={() => set('steps', move(value.steps, i, i - 1))}>
                    <Icon name="up" className="h-4 w-4" />
                  </button>
                  <button type="button" className="btn-icon h-8 w-8" disabled={i === value.steps.length - 1}
                    aria-label={t('common.moveDown')} onClick={() => set('steps', move(value.steps, i, i + 1))}>
                    <Icon name="down" className="h-4 w-4" />
                  </button>
                  <button type="button" className="btn-icon h-8 w-8 hover:text-red-700" aria-label={t('common.remove')}
                    onClick={() => set('steps', value.steps.filter((_, j) => j !== i))}>
                    <Icon name="trash" className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </li>
          ))}
        </ol>
        <button
          type="button"
          className="btn-secondary"
          onClick={() => set('steps', [...value.steps, { section: lastSection(value.steps), text: '' }])}
        >
          <Icon name="plus" className="h-4 w-4" /> {t('recipe.addStep')}
        </button>
      </section>

      <section className="card space-y-4 p-4 sm:p-5">
        <div>
          <label className="label" htmlFor="notes">
            {t('recipe.notes')}
          </label>
          <textarea
            id="notes"
            className="input"
            rows={3}
            maxLength={20000}
            value={value.notes}
            onChange={(e) => set('notes', e.target.value)}
          />
        </div>
        <div>
          <label className="label" htmlFor="source">
            {t('recipe.source')}
          </label>
          <input
            id="source"
            className="input"
            placeholder={t('recipe.sourcePlaceholder')}
            maxLength={300}
            value={value.source_note}
            onChange={(e) => set('source_note', e.target.value)}
          />
        </div>
      </section>
    </div>
  )
}
