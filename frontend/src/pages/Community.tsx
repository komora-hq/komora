import { useSuspenseQuery } from '@tanstack/react-query'
import { Suspense } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useParams } from 'react-router'
import { communityQuery } from '@/api/queries'

/** What the pages of one community have in common. */
export function Community() {
  const { t } = useTranslation()
  const slug = useParams().slug!
  const { data: community } = useSuspenseQuery(communityQuery(slug))
  const tabs = [
    { to: `/c/${slug}`, label: t('things.tab'), end: true },
    { to: `/c/${slug}/requests`, label: t('requests.tab') },
    { to: `/c/${slug}/people`, label: t('community.peopleTab') },
  ]
  return (
    <div className="flex flex-col gap-8">
      <title>{`${community.name} · ${t('name')}`}</title>
      <div className="flex flex-col gap-4">
        <h1 className="text-3xl font-semibold tracking-tight text-balance break-words">
          {community.name}
        </h1>
        <nav aria-label={community.name} className="flex gap-1 border-b">
          {tabs.map(({ to, label, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className="-mb-px rounded-t-lg border-b-3 border-transparent px-4 py-2.5 font-medium text-muted-foreground hover:text-foreground aria-[current=page]:border-primary aria-[current=page]:text-foreground"
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
      <Suspense>
        <Outlet />
      </Suspense>
    </div>
  )
}
