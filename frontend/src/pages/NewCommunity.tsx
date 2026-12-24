import { useTranslation } from 'react-i18next'
import { NewCommunityForm } from '@/components/NewCommunityForm'

export function NewCommunity() {
  const { t } = useTranslation()
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <title>{`${t('newCommunity.title')} · ${t('name')}`}</title>
      <div className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">{t('newCommunity.title')}</h1>
        <p className="max-w-lg text-muted-foreground">{t('newCommunity.intro')}</p>
      </div>
      <NewCommunityForm />
    </div>
  )
}
