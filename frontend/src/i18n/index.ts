import i18next from 'i18next'
import { initReactI18next } from 'react-i18next'
import en from './en.json'
import uk from './uk.json'

export const languages = { en: 'English', uk: 'Українська' }
export type Language = keyof typeof languages

declare module 'i18next' {
  interface CustomTypeOptions {
    resources: { translation: typeof en }
  }
}

const STORAGE_KEY = 'komora-language'

function firstLanguage(): Language {
  const wanted = [localStorage.getItem(STORAGE_KEY), ...navigator.languages]
  const known = wanted.map((tag) => tag?.split('-')[0]).find((tag) => tag && tag in languages)
  return (known as Language | undefined) ?? 'en'
}

const setPageLanguage = (language: string) => {
  document.documentElement.lang = language
}
i18next.on('languageChanged', setPageLanguage)

void i18next.use(initReactI18next).init({
  lng: firstLanguage(),
  fallbackLng: 'en',
  resources: { en: { translation: en }, uk: { translation: uk satisfies typeof en } },
  interpolation: { escapeValue: false }, // React already does this.
})

export function setLanguage(language: Language) {
  localStorage.setItem(STORAGE_KEY, language)
  void i18next.changeLanguage(language)
}

/** Dates the way this person's region writes them, in the language they picked. */
export function formatDate(date: string, language: string, options: Intl.DateTimeFormatOptions) {
  const locale = navigator.languages.find((tag) => tag.startsWith(language)) ?? language
  return new Intl.DateTimeFormat(locale, options).format(new Date(date))
}
