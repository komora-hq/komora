import { useMutation, useSuspenseQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { api } from '@/api/client'
import { usageQuery } from '@/api/queries'
import type { CommunityUsage, PersonUsage, Plan } from '@/api/schema'
import { ErrorText } from '@/components/ErrorText'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'

const PLANS: Plan[] = ['free', 'plus', 'unlimited']

/** How much people and communities use, to change plans and to stop someone using the AI. */
export function AdminUsage() {
  const { t } = useTranslation()
  const { data } = useSuspenseQuery(usageQuery)
  return (
    <div className="flex max-w-5xl flex-col gap-12">
      <p className="text-muted-foreground">
        {t('admin.usage.intro', { today: data.ai_today, month: data.ai_month })}
      </p>
      <section aria-labelledby="usage-people" className="flex flex-col gap-4">
        <h2 id="usage-people" className="text-xl font-semibold">
          {t('admin.usage.people')}
        </h2>
        {data.people.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="text-sm text-muted-foreground">
                <tr className="border-b">
                  <th className="py-2 pr-4 font-medium">{t('admin.usage.person')}</th>
                  <th className="py-2 pr-4 text-right font-medium">{t('admin.usage.today')}</th>
                  <th className="py-2 pr-4 text-right font-medium">{t('admin.usage.month')}</th>
                  <th className="py-2 font-medium">
                    <span className="sr-only">{t('admin.usage.ai')}</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.people.map((person) => (
                  <PersonRow key={person.id} person={person} />
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-muted-foreground">{t('admin.usage.nobody')}</p>
        )}
      </section>
      <section aria-labelledby="usage-communities" className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <h2 id="usage-communities" className="text-xl font-semibold">
            {t('admin.usage.communities')}
          </h2>
          <p className="text-muted-foreground">{t('admin.usage.plansIntro')}</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="text-sm text-muted-foreground">
              <tr className="border-b">
                <th className="py-2 pr-4 font-medium">{t('admin.usage.community')}</th>
                <th className="py-2 pr-4 text-right font-medium">{t('admin.usage.members')}</th>
                <th className="py-2 pr-4 text-right font-medium">{t('admin.usage.things')}</th>
                <th className="py-2 pr-4 text-right font-medium">{t('admin.usage.month')}</th>
                <th className="py-2 font-medium">{t('admin.usage.plan')}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.communities.map((community) => (
                <CommunityRow key={community.slug} community={community} />
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

function PersonRow({ person }: { person: PersonUsage }) {
  const { t } = useTranslation()
  const block = useMutation({ mutationFn: () => api.blockAI(person.id, !person.ai_blocked) })
  return (
    <tr>
      <td className="py-3 pr-4">
        <div className="font-medium break-words">{person.name}</div>
        {person.email && (
          <div className="text-sm break-all text-muted-foreground">{person.email}</div>
        )}
      </td>
      <td className="py-3 pr-4 text-right tabular-nums">{person.ai_today}</td>
      <td className="py-3 pr-4 text-right tabular-nums">{person.ai_month}</td>
      <td className="py-3 text-right">
        <Button
          variant={person.ai_blocked ? 'outline' : 'ghost'}
          size="sm"
          disabled={block.isPending}
          onClick={() => block.mutate()}
        >
          {person.ai_blocked ? t('admin.usage.unblock') : t('admin.usage.block')}
        </Button>
        <ErrorText error={block.error} />
      </td>
    </tr>
  )
}

function CommunityRow({ community }: { community: CommunityUsage }) {
  const { t } = useTranslation()
  const change = useMutation({ mutationFn: (plan: Plan) => api.changePlan(community.slug, plan) })
  const id = `plan-${community.slug}`
  return (
    <tr>
      <td className="py-3 pr-4 font-medium break-words">
        <label htmlFor={id}>{community.name}</label>
      </td>
      <td className="py-3 pr-4 text-right tabular-nums">{community.members}</td>
      <td className="py-3 pr-4 text-right tabular-nums">{community.items}</td>
      <td className="py-3 pr-4 text-right tabular-nums">{community.ai_month}</td>
      <td className="py-3">
        <NativeSelect
          id={id}
          value={change.isPending ? change.variables : community.plan}
          disabled={change.isPending}
          onChange={(event) => change.mutate(event.target.value as Plan)}
        >
          {PLANS.map((plan) => (
            <NativeSelectOption key={plan} value={plan}>
              {t(`admin.usage.plans.${plan}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <ErrorText error={change.error} />
      </td>
    </tr>
  )
}
