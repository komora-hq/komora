import i18next from 'i18next'
import { initReactI18next, useTranslation } from 'react-i18next'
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

export const useLanguage = () => useTranslation().i18n.language as Language

/** The way this person's region writes things, in the language they picked. */
export const localeOf = (language: Language) =>
  navigator.languages.find((tag) => tag.startsWith(language)) ?? language

export function formatDate(
  date: string | Date,
  language: Language,
  options: Intl.DateTimeFormatOptions,
) {
  return new Intl.DateTimeFormat(localeOf(language), options).format(new Date(date))
}

/** The server sends days without a time, as 2027-01-05. They are the same day everywhere. */
const dayFormat = (language: Language) =>
  new Intl.DateTimeFormat(localeOf(language), { day: 'numeric', month: 'long', timeZone: 'UTC' })

export const formatDay = (day: string, language: Language) =>
  dayFormat(language).format(new Date(day))

export const formatDays = (first: string, last: string, language: Language) =>
  dayFormat(language).formatRange(new Date(first), new Date(last))

/** "Keycloak, Google and Microsoft", in the language that is shown. */
export const formatList = (names: string[], language: Language) =>
  new Intl.ListFormat(localeOf(language), { type: 'conjunction' }).format(names)
