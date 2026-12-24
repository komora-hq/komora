import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { ItemCard } from '@/api/schema'
import { formatDay, useLanguage } from '@/i18n'
import { Picture } from './Picture'
import { Tag } from './Tag'

/** Things next to each other on blue shelves, as in the picture on the front page. */
export function Shelf({ children }: { children: ReactNode }) {
  return <ul className="grid w-full grid-cols-2 sm:grid-cols-3 lg:grid-cols-4">{children}</ul>
}

/** One thing on a shelf. Says who shares it, unless there is something else to say. */
export function Thing({ item, note }: { item: ItemCard; note?: ReactNode }) {
  const { t } = useTranslation()
  const language = useLanguage()
  return (
    <li>
      <Link to={`/items/${item.id}`} className="group flex h-full flex-col rounded-lg">
        <span className="relative flex h-36 items-end justify-center border-b-[5px] border-primary px-3 sm:h-44">
          <Picture
            thing={item}
            className="hop size-28 rounded-t-lg group-hover:text-primary motion-safe:group-hover:-translate-y-2 sm:size-36"
          />
          {item.taken && (
            <Tag className="top-3 left-3">
              {item.back_on
                ? t('things.back', { date: formatDay(item.back_on, language) })
                : t('things.out')}
            </Tag>
          )}
        </span>
        <span className="flex min-w-0 flex-col px-3 pt-2.5 pb-7">
          <span className="line-clamp-2 font-medium break-words">{item.title}</span>
          <span className="line-clamp-2 text-sm break-words text-muted-foreground">
            {note ?? (item.mine ? t('item.yours') : item.owner.name)}
          </span>
        </span>
      </Link>
    </li>
  )
}
