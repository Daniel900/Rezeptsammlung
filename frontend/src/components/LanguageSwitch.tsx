import { useTranslation } from 'react-i18next'

export default function LanguageSwitch({ onChange }: { onChange?: (lng: 'de' | 'en') => void }) {
  const { i18n } = useTranslation()
  return (
    <div className="inline-flex rounded-lg border border-stone-300 bg-white p-0.5 text-sm" role="group" aria-label="Language">
      {(['de', 'en'] as const).map((lng) => (
        <button
          key={lng}
          type="button"
          aria-pressed={i18n.language === lng}
          className={`rounded-md px-3 py-1 font-medium ${
            i18n.language === lng ? 'bg-brand-700 text-white' : 'text-stone-600 hover:bg-stone-100'
          }`}
          onClick={() => {
            void i18n.changeLanguage(lng)
            onChange?.(lng)
          }}
        >
          {lng === 'de' ? 'Deutsch' : 'English'}
        </button>
      ))}
    </div>
  )
}
