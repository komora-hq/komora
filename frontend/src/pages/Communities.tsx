import { useSuspenseQuery } from '@tanstack/react-query'
import { ChevronRightIcon, PlusIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { communitiesQuery } from '@/api/queries'
import { ButtonLink } from '@/components/ButtonLink'
import { NewCommunityForm } from '@/components/NewCommunityForm'
import { Badge } from '@/components/ui/badge'

/** The communities someone is in. */
export function Communities() {
  const { t } = useTranslation()
  const { data: communities } = useSuspenseQuery(communitiesQuery)
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <title>{`${t('home.title')} · ${t('name')}`}</title>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-semibold tracking-tight">{t('home.title')}</h1>
        {communities.length > 0 && (
          <ButtonLink to="/new" variant="outline">
            <PlusIcon data-icon="inline-start" />
            {t('home.new')}
          </ButtonLink>
        )}
      </div>
      {communities.length === 0 ? (
        <>
          <p className="max-w-lg text-muted-foreground">{t('home.empty')}</p>
          <NewCommunityForm />
        </>
      ) : (
        <ul>
          {communities.map((community) => (
            <li key={community.slug} className="border-b-3 border-primary/80">
              <Link
                to={`/c/${community.slug}`}
                className="group flex items-center gap-3 rounded-t-lg px-3 pt-6 pb-4 hover:bg-muted"
              >
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="flex items-center gap-2">
                    <span className="truncate text-lg font-medium">{community.name}</span>
                    {community.role !== 'member' && (
                      <Badge variant="secondary">{t(`roles.${community.role}`)}</Badge>
                    )}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {t('community.people', { count: community.member_count })}
                  </span>
                </span>
                <ChevronRightIcon className="size-5 shrink-0 text-muted-foreground" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
