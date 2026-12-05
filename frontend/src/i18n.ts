import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import de from './locales/de'
import en from './locales/en'

const stored = typeof localStorage !== 'undefined' ? localStorage.getItem('lang') : null
const browser = typeof navigator !== 'undefined' && navigator.language?.startsWith('en') ? 'en' : 'de'

void i18n.use(initReactI18next).init({
  resources: { de: { translation: de }, en: { translation: en } },
  lng: stored === 'en' || stored === 'de' ? stored : browser,
  fallbackLng: 'de',
  interpolation: { escapeValue: false }, // React already escapes output
})

i18n.on('languageChanged', (lng) => {
  document.documentElement.lang = lng
  try {
    localStorage.setItem('lang', lng)
  } catch {
    /* ignore */
  }
})
document.documentElement.lang = i18n.language

export default i18n
