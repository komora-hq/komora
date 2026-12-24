import { useTranslation } from 'react-i18next'
import { NewWorkspaceForm } from '@/components/NewWorkspaceForm'

export function NewWorkspace() {
  const { t } = useTranslation()
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <title>{`${t('newWorkspace.title')} · ${t('name')}`}</title>
      <div className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">{t('newWorkspace.title')}</h1>
        <p className="max-w-lg text-muted-foreground">{t('newWorkspace.intro')}</p>
      </div>
      <NewWorkspaceForm />
    </div>
  )
}
