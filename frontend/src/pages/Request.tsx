import { useMutation, useSuspenseQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { api } from '@/api/client'
import { myItemsQuery, requestQuery } from '@/api/queries'
import type { OfferInfo, RequestDetail } from '@/api/schema'
import { useMarkRead } from '@/api/useMarkRead'
import { ButtonLink } from '@/components/ButtonLink'
import { ConfirmButton } from '@/components/ConfirmButton'
import { ErrorText } from '@/components/ErrorText'
import { PersonLine } from '@/components/PersonLine'
import { Shelf, Thing } from '@/components/Shelf'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { formatDay, useLanguage } from '@/i18n'

export function Request() {
  const { t } = useTranslation()
  const language = useLanguage()
  const id = useParams().id!
  const { data: request } = useSuspenseQuery(requestQuery(id))
  useMarkRead('request_id', id)
  const close = useMutation({ mutationFn: () => api.closeRequest(id) })

  function note({ item, by_owner, kept_until }: OfferInfo) {
    if (!by_owner) return t('request.mightFit')
    if (!request.mine) return item.owner.name
    return kept_until
      ? t('request.kept', { date: formatDay(kept_until, language) })
      : t('request.offered')
  }

  return (
    <div className="flex max-w-3xl flex-col gap-10">
      <title>{`${request.title} · ${t('name')}`}</title>
      <div className="flex flex-col items-start gap-4">
        <div className="flex flex-col gap-1">
          <Link
            to={`/c/${request.community.slug}/requests`}
            className="text-muted-foreground underline underline-offset-4"
          >
            {request.community.name}
          </Link>
          <h1 className="text-3xl font-semibold tracking-tight text-balance break-words">
            {request.title}
          </h1>
          {request.needed_until && (
            <p className="text-lg text-muted-foreground">
              {t('requests.until', { date: formatDay(request.needed_until, language) })}
            </p>
          )}
        </div>
        {request.details && <p className="break-words whitespace-pre-wrap">{request.details}</p>}
        {request.mine ? (
          <p className="text-muted-foreground">{t('request.yours')}</p>
        ) : (
          <PersonLine name={request.author.name}>{t('request.looking')}</PersonLine>
        )}
        {!request.open && <p className="rounded-lg bg-muted p-4">{t('request.closed')}</p>}
        {request.can_close && (
          <ConfirmButton
            variant="outline"
            label={t('request.close')}
            title={t('request.closeTitle')}
            text={t('request.closeText')}
            action={close}
          />
        )}
      </div>
      {request.open && !request.mine && <HaveOne request={request} />}
      {(request.items.length > 0 || (request.open && request.mine)) && (
        <section aria-labelledby="offers" className="flex flex-col gap-3">
          <h2 id="offers" className="text-xl font-semibold">
            {t('request.offers')}
          </h2>
          {request.items.length ? (
            <Shelf>
              {request.items.map((offer) => (
                <Thing key={offer.item.id} item={offer.item} note={note(offer)} />
              ))}
            </Shelf>
          ) : (
            <p className="text-muted-foreground">{t('request.noOffers')}</p>
          )}
        </section>
      )}
    </div>
  )
}

/** Answer someone's request by adding a new thing, or with one that is already here. */
function HaveOne({ request }: { request: RequestDetail }) {
  const { t } = useTranslation()
  const { data: myItems } = useSuspenseQuery(myItemsQuery)
  const [chosen, setChosen] = useState('')
  const offer = useMutation({
    mutationFn: () => api.offerItem(request.id, chosen),
    onSuccess: () => setChosen(''),
  })
  const offered = request.items.filter(({ by_owner }) => by_owner).map(({ item }) => item.id)
  const others = myItems.filter(({ id }) => !offered.includes(id))
  const newItem = new URLSearchParams({ request: request.id, title: request.title })
  return (
    <section aria-labelledby="have-one" className="flex flex-col items-start gap-4">
      <h2 id="have-one" className="text-xl font-semibold">
        {t('request.haveOne')}
      </h2>
      <ButtonLink to={`/items/new?${newItem}`} size="lg">
        {t('request.add')}
      </ButtonLink>
      {others.length > 0 && (
        <form
          className="flex w-full max-w-md flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault()
            offer.mutate()
          }}
        >
          <label className="flex min-w-0 flex-1 basis-56 flex-col gap-2 text-sm text-muted-foreground">
            {t('request.choose')}
            <NativeSelect
              required
              className="text-foreground"
              value={chosen}
              onChange={(event) => setChosen(event.target.value)}
            >
              <NativeSelectOption value="">{t('itemForm.choose')}</NativeSelectOption>
              {others.map(({ id, title }) => (
                <NativeSelectOption key={id} value={id}>
                  {title}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </label>
          <Button type="submit" variant="outline" disabled={!chosen || offer.isPending}>
            {t('request.offer')}
          </Button>
        </form>
      )}
      <ErrorText error={offer.error} />
    </section>
  )
}
