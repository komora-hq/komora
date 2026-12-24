import { useSuspenseQueries } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'
import { membersQuery, useSession, communityQuery } from '@/api/queries'
import { Invites } from '@/components/Invites'
import { PersonIcon } from '@/components/PersonIcon'
import { Badge } from '@/components/ui/badge'
import { formatDate } from '@/i18n'

export function Community() {
  const { t, i18n } = useTranslation()
  const slug = useParams().slug!
  const { user } = useSession()
  const [{ data: community }, { data: members }] = useSuspenseQueries({
    queries: [communityQuery(slug), membersQuery(slug)],
  })
  return (
    <div className="flex max-w-2xl flex-col gap-12">
      <title>{`${community.name} · ${t('name')}`}</title>
      <div className="flex flex-col gap-1">
        <h1 className="text-3xl font-semibold tracking-tight text-balance break-words">
          {community.name}
        </h1>
        <p className="text-muted-foreground">
          {t('community.people', { count: community.member_count })}
        </p>
      </div>
      {community.role !== 'member' && <Invites slug={slug} />}
      <section aria-labelledby="people" className="flex flex-col gap-3">
        <h2 id="people" className="text-xl font-semibold">
          {t('community.peopleTitle')}
        </h2>
        <ul className="divide-y">
          {members.map((member) => (
            <li key={member.id} className="flex items-center gap-3 py-3">
              <PersonIcon name={member.name} />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate font-medium">
                  {member.name}
                  {member.id === user?.id && (
                    <span className="font-normal text-muted-foreground"> ({t('community.you')})</span>
                  )}
                </span>
                <span className="text-sm text-muted-foreground">
                  {t('community.since', {
                    date: formatDate(member.joined_at, i18n.language, {
                      day: 'numeric',
                      month: 'long',
                      year: 'numeric',
                    }),
                  })}
                </span>
              </span>
              {member.role !== 'member' && (
                <Badge variant="secondary">{t(`roles.${member.role}`)}</Badge>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
