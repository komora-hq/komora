import { useSuspenseQuery } from '@tanstack/react-query'
import { PlusIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { myItemsQuery } from '@/api/queries'
import { ButtonLink } from '@/components/ButtonLink'
import { PageHead } from '@/components/PageHead'
import { Shelf, Thing } from '@/components/Shelf'

export function MyThings() {
  const { t } = useTranslation()
  const { data: items } = useSuspenseQuery(myItemsQuery)
  return (
    <div className="flex flex-col items-start gap-6">
      <PageHead title={t('myThings.title')} />
      {items.length === 0 && <p className="max-w-lg text-muted-foreground">{t('myThings.empty')}</p>}
      <ButtonLink to="/items/new">
        <PlusIcon data-icon="inline-start" />
        {t('things.add')}
      </ButtonLink>
      {items.length > 0 && (
        <Shelf>
          {items.map((item) => (
            <Thing
              key={item.id}
              item={item}
              note={item.communities.map(({ name }) => name).join(', ') || t('item.private')}
            />
          ))}
        </Shelf>
      )}
    </div>
  )
}
