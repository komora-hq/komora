import { useTranslation } from 'react-i18next'
import { Shelves } from '@/components/Shelves'
import { SignInButtons } from '@/components/SignInButtons'

export function Welcome() {
  const { t } = useTranslation()
  return (
    <div className="grid flex-1 items-center gap-12 md:grid-cols-[1fr_minmax(0,26rem)] md:gap-16">
      <title>{t('name')}</title>
      <div className="flex flex-col gap-6">
        <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
          {t('tagline')}
        </h1>
        <p className="max-w-md text-lg text-muted-foreground">{t('signIn.intro')}</p>
        <SignInButtons />
      </div>
      <Shelves />
    </div>
  )
}
