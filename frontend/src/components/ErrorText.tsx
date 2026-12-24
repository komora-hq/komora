import { useTranslation } from 'react-i18next'
import { ApiError } from '@/api/client'

/** Says what went wrong with something the person just tried. */
export function ErrorText({ error }: { error: Error | null }) {
  const { t } = useTranslation()
  if (!error) return null
  return (
    <p role="alert" className="text-sm text-destructive">
      {t(`errors.${error instanceof ApiError ? error.code : 'unexpected'}`)}
    </p>
  )
}
