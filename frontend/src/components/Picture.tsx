import { cn } from 'cn'
import { createElement } from 'react'
import { photoUrl } from '@/api/client'
import type { ItemCard } from '@/api/schema'
import { categoryIcon } from '@/categories'

/** The first photo of a thing, or the icon of its category. */
export function Picture({
  thing,
  className,
}: {
  thing: Pick<ItemCard, 'photo' | 'category_id'>
  className?: string
}) {
  return thing.photo ? (
    <img
      src={photoUrl(thing.photo, 'small')}
      alt=""
      loading="lazy"
      className={cn('object-cover', className)}
    />
  ) : (
    createElement(categoryIcon(thing.category_id), {
      'aria-hidden': true,
      viewBox: '-3 -3 30 30', // Some room around it, whatever its size.
      strokeWidth: 1.2,
      className,
    })
  )
}
