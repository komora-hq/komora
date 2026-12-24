import { useMutation, useQuery, useSuspenseQueries, useSuspenseQuery } from '@tanstack/react-query'
import { SparklesIcon } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, useNavigate, useParams, useSearchParams } from 'react-router'
import { api } from '@/api/client'
import {
  communitiesQuery,
  itemQuery,
  requestQuery,
  suggestionQuery,
  useSession,
} from '@/api/queries'
import type { ItemDetail, ItemFields, ItemSuggestion, PhotoInfo } from '@/api/schema'
import { useCategories } from '@/categories'
import { ErrorText } from '@/components/ErrorText'
import { Field } from '@/components/Field'
import { PageHead } from '@/components/PageHead'
import { PhotoPicker } from '@/components/PhotoPicker'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Textarea } from '@/components/ui/textarea'
import { useLanguage } from '@/i18n'

export function NewItem() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const { data: communities } = useSuspenseQuery(communitiesQuery)
  const requests = useSuspenseQueries({ queries: params.getAll('request').map(requestQuery) })
  const request = requests.at(0)?.data
  const only = communities.length === 1 ? communities[0].slug : undefined
  const community = request?.community.slug ?? params.get('community') ?? only
  return (
    <div className="flex max-w-xl flex-col gap-8">
      <div className="flex flex-col gap-2">
        <PageHead title={t('itemForm.new')} />
        {request && (
          <p className="text-muted-foreground">
            {t('itemForm.forRequest', { name: request.author.name, title: request.title })}
          </p>
        )}
      </div>
      <ItemForm
        start={{
          title: params.get('title') ?? '',
          description: '',
          other_names: '',
          category_id: '',
          communities: community ? [community] : [],
          photos: [],
        }}
        alwaysIn={request?.community.slug}
        save={(fields) => api.createItem({ ...fields, answers_request: request?.id })}
        pageAfter={({ id }) => (request ? `/requests/${request.id}` : `/items/${id}`)}
      />
    </div>
  )
}

export function EditItem() {
  const { t } = useTranslation()
  const id = useParams().id!
  const { data: item } = useSuspenseQuery(itemQuery(id))
  if (!item.mine) return <Navigate to={`/items/${id}`} replace />
  return (
    <div className="flex max-w-xl flex-col gap-8">
      <PageHead title={t('itemForm.edit')} />
      <ItemForm
        isEdit
        start={{ ...item, communities: item.communities.map(({ slug }) => slug) }}
        save={(fields) => api.updateItem(id, fields)}
        pageAfter={() => `/items/${id}`}
      />
    </div>
  )
}

type Draft = Omit<ItemFields, 'photos'> & { photos: PhotoInfo[] }

const FROM_PHOTOS = ['title', 'description', 'category_id'] as const

function ItemForm({
  start,
  isEdit = false,
  alwaysIn,
  save,
  pageAfter,
}: {
  start: Draft
  isEdit?: boolean
  /** Someone asked for it in this community, so it is shared there in any case. */
  alwaysIn?: string
  save: (fields: ItemFields) => Promise<ItemDetail>
  pageAfter: (item: ItemDetail) => string
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const categories = useCategories()
  const { data: communities } = useSuspenseQuery(communitiesQuery)
  const [draft, setDraft] = useState<Draft>(start)
  const change = (part: Partial<Draft>) => setDraft((before) => ({ ...before, ...part }))

  // Once someone has named it, look for a category that fits. What they choose always wins.
  const [named, setNamed] = useState({ title: start.title, description: start.description })
  const suggestion = useQuery({
    ...suggestionQuery(named.title.trim(), named.description.trim()),
    enabled: !!named.title.trim() && !draft.category_id,
  })
  const suggested = suggestion.data?.category_id ?? ''
  const category = draft.category_id || suggested
  const categoryHint = draft.category_id
    ? undefined
    : suggestion.isLoading
      ? t('itemForm.suggesting')
      : suggested && t('itemForm.suggested')

  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      for (const file of files) {
        const photo = await api.uploadPhoto(file)
        setDraft((before) => ({ ...before, photos: [...before.photos, photo] }))
      }
    },
  })

  // The photos fill in what is still empty, and what they filled in before. What someone typed stays.
  const { photo_suggestions: canLook } = useSession()
  const language = useLanguage()
  const [fromPhotos, setFromPhotos] = useState<ItemSuggestion>()
  const isOpen = (field: (typeof FROM_PHOTOS)[number], { [field]: value }: Draft) =>
    !value.trim() || value === fromPhotos?.[field]
  const look = useMutation({
    mutationFn: () =>
      api.suggestItem({
        photos: draft.photos.map(({ id }) => id),
        title: isOpen('title', draft) ? null : draft.title,
        language,
      }),
    onSuccess: (seen) => {
      setDraft((before) => {
        const open = FROM_PHOTOS.filter((field) => isOpen(field, before))
        return { ...before, ...Object.fromEntries(open.map((field) => [field, seen[field]])) }
      })
      setFromPhotos(seen)
    },
  })
  const hasOpen = FROM_PHOTOS.some((field) => isOpen(field, draft))

  const saving = useMutation({
    mutationFn: () => {
      const { title, description, other_names, communities, photos } = draft
      return save({
        title,
        description,
        other_names,
        category_id: category,
        communities,
        photos: photos.map(({ id }) => id),
      })
    },
    onSuccess: (item) => navigate(pageAfter(item), { replace: true }),
  })

  return (
    <form
      className="flex flex-col gap-7"
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        saving.mutate()
      }}
    >
      <div className="flex flex-col gap-3">
        <PhotoPicker
          photos={draft.photos}
          upload={upload}
          onRemove={(photo) => change({ photos: draft.photos.filter((other) => other !== photo) })}
        >
          {canLook && draft.photos.length > 0 && hasOpen && (
            <Button
              variant="outline"
              className="aria-disabled:pointer-events-none aria-disabled:opacity-50"
              disabled={look.isPending || upload.isPending}
              focusableWhenDisabled
              onClick={() => look.mutate()}
            >
              <SparklesIcon data-icon="inline-start" />
              {look.isPending ? t('itemForm.looking') : t('itemForm.fillIn')}
            </Button>
          )}
        </PhotoPicker>
        <ErrorText error={look.error} />
        <p role="status" className="text-sm empty:-mt-3">
          {look.isSuccess && t('itemForm.filledIn')}
        </p>
      </div>
      <Field id="title" label={t('itemForm.title')}>
        <Input
          id="title"
          required
          maxLength={100}
          autoComplete="off"
          placeholder={t('itemForm.titleExample')}
          value={draft.title}
          onChange={(event) => change({ title: event.target.value.trimStart() })}
          onBlur={() => setNamed(draft)}
        />
      </Field>
      <Field id="description" label={t('itemForm.description')} optional>
        <Textarea
          id="description"
          maxLength={2000}
          placeholder={t('itemForm.descriptionExample')}
          value={draft.description}
          onChange={(event) => change({ description: event.target.value })}
          onBlur={() => setNamed(draft)}
        />
      </Field>
      <Field id="category" label={t('itemForm.category')} hint={categoryHint}>
        <NativeSelect
          id="category"
          required
          aria-describedby={categoryHint ? 'category-hint' : undefined}
          value={category}
          onChange={(event) => change({ category_id: event.target.value })}
        >
          <NativeSelectOption value="">{t('itemForm.choose')}</NativeSelectOption>
          {categories.map(({ id, name }) => (
            <NativeSelectOption key={id} value={id}>
              {name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
      {isEdit && (
        <Field
          id="other-names"
          label={t('itemForm.otherNames')}
          optional
          hint={t('itemForm.otherNamesHint')}
        >
          <Input
            id="other-names"
            maxLength={300}
            autoComplete="off"
            aria-describedby="other-names-hint"
            value={draft.other_names}
            onChange={(event) => change({ other_names: event.target.value })}
          />
        </Field>
      )}
      <fieldset className="flex flex-col gap-3">
        <legend className="mb-3 text-sm font-medium">{t('itemForm.shareIn')}</legend>
        {communities.map(({ slug, name }) => (
          <Label key={slug} className="text-base font-normal">
            <Checkbox
              checked={draft.communities.includes(slug)}
              disabled={slug === alwaysIn}
              onCheckedChange={(isOn) =>
                change({
                  communities: isOn
                    ? [...draft.communities, slug]
                    : draft.communities.filter((other) => other !== slug),
                })
              }
            />
            <span className="min-w-0 break-words">{name}</span>
          </Label>
        ))}
        {!draft.communities.length && (
          <p className="text-sm text-muted-foreground">{t('itemForm.nobody')}</p>
        )}
      </fieldset>
      <ErrorText error={saving.error} />
      <Button
        type="submit"
        size="lg"
        className="self-start"
        disabled={saving.isPending || upload.isPending}
      >
        {isEdit ? t('itemForm.save') : t('itemForm.add')}
      </Button>
    </form>
  )
}
