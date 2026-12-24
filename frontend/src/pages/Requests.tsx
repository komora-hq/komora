import { useMutation, useSuspenseQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { api } from '@/api/client'
import { communityQuery, requestsQuery } from '@/api/queries'
import { ButtonLink } from '@/components/ButtonLink'
import { ErrorText } from '@/components/ErrorText'
import { Field } from '@/components/Field'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { today } from '@/days'
import { formatDay, useLanguage } from '@/i18n'

/** What people in a community are looking for right now. */
export function Requests() {
  const { t } = useTranslation()
  const language = useLanguage()
  const slug = useParams().slug!
  const { data: requests } = useSuspenseQuery(requestsQuery(slug))
  return (
    <div className="flex max-w-2xl flex-col items-start gap-6">
      {!requests.length && <p className="text-muted-foreground">{t('requests.empty')}</p>}
      <ButtonLink to={`/c/${slug}/requests/new`}>{t('requests.ask')}</ButtonLink>
      <ul className="w-full divide-y">
        {requests.map((request) => (
          <li key={request.id}>
            <Link
              to={`/requests/${request.id}`}
              className="-mx-3 flex items-center gap-4 rounded-lg px-3 py-4 hover:bg-muted"
            >
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="font-medium break-words">{request.title}</span>
                <span className="text-sm text-muted-foreground">
                  {[
                    request.mine ? t('request.yours') : request.author.name,
                    request.needed_until &&
                      t('requests.until', { date: formatDay(request.needed_until, language) }),
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </span>
              </span>
              {request.offers > 0 && (
                <Badge>{t('requests.offers', { count: request.offers })}</Badge>
              )}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function NewRequest() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const slug = useParams().slug!
  const [params] = useSearchParams()
  const { data: community } = useSuspenseQuery(communityQuery(slug))
  const [title, setTitle] = useState(params.get('title') ?? '')
  const [details, setDetails] = useState('')
  const [neededUntil, setNeededUntil] = useState('')
  const create = useMutation({
    mutationFn: () =>
      api.createRequest(slug, { title, details, needed_until: neededUntil || null }),
    onSuccess: ({ id }) => navigate(`/requests/${id}`, { replace: true }),
  })
  return (
    <form
      aria-labelledby="new-request"
      className="flex max-w-xl flex-col gap-7"
      onSubmit={(event) => {
        event.preventDefault()
        create.mutate()
      }}
    >
      <div className="flex flex-col gap-2">
        <h2 id="new-request" className="text-xl font-semibold">
          {t('requests.newTitle')}
        </h2>
        <p className="text-muted-foreground">
          {t('requests.newIntro', { community: community.name })}
        </p>
      </div>
      <Field id="what" label={t('requests.what')}>
        <Input
          id="what"
          required
          maxLength={100}
          autoComplete="off"
          placeholder={t('requests.whatExample')}
          value={title}
          onChange={(event) => setTitle(event.target.value.trimStart())}
        />
      </Field>
      <Field id="details" label={t('requests.details')} optional>
        <Textarea
          id="details"
          maxLength={2000}
          placeholder={t('requests.detailsExample')}
          value={details}
          onChange={(event) => setDetails(event.target.value)}
        />
      </Field>
      <Field
        id="needed-until"
        label={t('requests.neededUntil')}
        optional
        hint={t('requests.neededUntilHint')}
      >
        <Input
          id="needed-until"
          type="date"
          min={today()}
          aria-describedby="needed-until-hint"
          className="w-48"
          value={neededUntil}
          onChange={(event) => setNeededUntil(event.target.value)}
        />
      </Field>
      <ErrorText error={create.error} />
      <Button type="submit" size="lg" className="self-start" disabled={create.isPending}>
        {t('requests.send')}
      </Button>
    </form>
  )
}
