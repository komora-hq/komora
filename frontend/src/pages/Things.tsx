import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { PlusIcon, XIcon } from 'lucide-react'
import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams, useSearchParams } from 'react-router'
import { itemSearchQuery, similarItemsQuery } from '@/api/queries'
import { useCategories } from '@/categories'
import { ButtonLink } from '@/components/ButtonLink'
import { SearchBox } from '@/components/SearchBox'
import { Shelf, Thing } from '@/components/Shelf'
import { Button } from '@/components/ui/button'

/** Everything that is shared in a community. The search is kept in the page's address. */
export function Things() {
  const { t } = useTranslation()
  const slug = useParams().slug!
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const selected = params.getAll('category')

  const found = useInfiniteQuery({ ...itemSearchQuery(slug, q, selected), throwOnError: true })
  const similar = useQuery(similarItemsQuery(slug, q, selected))
  const onSearch = useCallback(
    (text: string) =>
      setParams(
        (previous) => {
          if (text.trim()) previous.set('q', text)
          else previous.delete('q')
          return previous
        },
        { replace: true },
      ),
    [setParams],
  )
  const setCategories = (categories: string[]) =>
    setParams(
      (previous) => {
        previous.delete('category')
        for (const id of categories) previous.append('category', id)
        return previous
      },
      { replace: true },
    )
  if (!found.data) return null

  const [first] = found.data.pages
  const items = found.data.pages.flatMap((page) => page.items)
  if (!q && !selected.length && !items.length) return <EmptyShelves slug={slug} />
  const searched = q.trim()
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <SearchBox value={q} onSearch={onSearch} />
        </div>
        <ButtonLink
          to={`/items/new?community=${slug}`}
          size="lg"
          className="max-sm:w-12 max-sm:px-0 sm:pl-5"
        >
          <PlusIcon />
          <span className="max-sm:sr-only">{t('things.add')}</span>
        </ButtonLink>
      </div>
      <Categories
        counts={new Map(first.categories.map(({ id, count }) => [id, count]))}
        selected={selected}
        onChange={setCategories}
      />
      <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
        <div aria-live="polite" className="text-muted-foreground">
          {first.total > 0 && <p>{t('things.count', { count: first.total })}</p>}
          {first.misspelt && <p>{t('things.misspelt')}</p>}
          {!first.total && !similar.isLoading && <p>{t('things.nothing')}</p>}
        </div>
        {selected.length > 0 && (
          <Button variant="ghost" className="-my-2 -ml-3" onClick={() => setCategories([])}>
            <XIcon data-icon="inline-start" />
            {t('things.clearCategories')}
          </Button>
        )}
      </div>
      {items.length > 0 && (
        <Shelf>
          {items.map((item) => (
            <Thing key={item.id} item={item} />
          ))}
        </Shelf>
      )}
      {found.hasNextPage && (
        <Button
          variant="outline"
          className="self-center"
          disabled={found.isFetchingNextPage}
          onClick={() => void found.fetchNextPage()}
        >
          {t('things.more')}
        </Button>
      )}
      {!!similar.data?.length && (
        <section aria-labelledby="similar" className="flex flex-col gap-3">
          <h2 id="similar" className="text-xl font-semibold">
            {t('things.similar')}
          </h2>
          <Shelf>
            {similar.data.map((item) => (
              <Thing key={item.id} item={item} />
            ))}
          </Shelf>
        </section>
      )}
      {searched && (
        <ButtonLink
          to={`/c/${slug}/requests/new?${new URLSearchParams({ title: searched })}`}
          variant={first.total ? 'outline' : 'default'}
          className="self-start"
        >
          {t('things.askCommunity')}
        </ButtonLink>
      )}
    </div>
  )
}

/** Buttons that narrow the search. The numbers say how much is behind each. */
function Categories({
  counts,
  selected,
  onChange,
}: {
  counts: Map<string, number>
  selected: string[]
  onChange: (categories: string[]) => void
}) {
  const { t } = useTranslation()
  const shown = useCategories().filter(({ id }) => counts.has(id) || selected.includes(id))
  if (shown.length < 2 && !selected.length) return null
  return (
    <div
      role="group"
      aria-label={t('things.categories')}
      className="-mx-5 flex gap-2 overflow-x-auto px-5 py-1 sm:mx-0 sm:flex-wrap sm:px-0"
    >
      {shown.map(({ id, name }) => {
        const isOn = selected.includes(id)
        return (
          <Button
            key={id}
            variant={isOn ? 'default' : 'outline'}
            aria-pressed={isOn}
            className="rounded-full"
            onClick={() =>
              onChange(isOn ? selected.filter((other) => other !== id) : [...selected, id])
            }
          >
            {name}
            <span className={isOn ? 'opacity-80' : 'text-muted-foreground'}>
              {counts.get(id) ?? 0}
            </span>
          </Button>
        )
      })}
    </div>
  )
}

function EmptyShelves({ slug }: { slug: string }) {
  const { t } = useTranslation()
  return (
    <div className="flex max-w-lg flex-col items-start gap-5">
      <div className="flex flex-col gap-1">
        <h2 className="text-xl font-semibold">{t('things.emptyTitle')}</h2>
        <p className="text-muted-foreground">{t('things.emptyText')}</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <ButtonLink to={`/items/new?community=${slug}`}>
          <PlusIcon data-icon="inline-start" />
          {t('things.add')}
        </ButtonLink>
        <ButtonLink to={`/c/${slug}/people`} variant="outline">
          {t('things.invite')}
        </ButtonLink>
      </div>
    </div>
  )
}
