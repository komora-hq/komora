import { useTranslation } from 'react-i18next'
import { type Language, languages, setLanguage } from '@/i18n'
import { NativeSelect, NativeSelectOption } from './ui/native-select'

export function LanguageSelect() {
  const { t, i18n } = useTranslation()
  return (
    <NativeSelect
      aria-label={t('account.language')}
      value={i18n.language}
      onChange={(event) => setLanguage(event.target.value as Language)}
    >
      {Object.entries(languages).map(([code, name]) => (
        <NativeSelectOption key={code} value={code} lang={code}>
          {name}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  )
}
