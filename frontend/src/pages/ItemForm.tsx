import { useMutation, useQuery, useSuspenseQueries, useSuspenseQuery } from '@tanstack/react-query'
import { cn } from 'cn'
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
import { AIButton } from '@/components/AIButton'
import { ContactsForm } from '@/components/Contacts'
import { hasContacts } from '@/contacts'
import { ErrorText } from '@/components/ErrorText'
import { Field } from '@/components/Field'
import { PageHead } from '@/components/PageHead'
import { PhotoPicker } from '@/components/PhotoPicker'
import type { Stage } from '@/components/Stage'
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
  const { contacts } = useSession().user!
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
      {!hasContacts(contacts) && (
        <section className="flex flex-col gap-2 rounded-xl bg-muted p-5">
          <h2 className="text-lg font-semibold">{t('contacts.title')}</h2>
          <ContactsForm contacts={contacts} intro={t('contacts.before')} />
        </section>
      )}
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
        writtenBefore={item.suggestion}
        save={(fields) => api.updateItem(id, fields)}
        pageAfter={() => `/items/${id}`}
      />
    </div>
  )
}

type Draft = Omit<ItemFields, 'photos' | 'suggestion_id'> & { photos: PhotoInfo[] }

const FROM_PHOTOS = ['title', 'description', 'category_id'] as const
const BETWEEN_TICKS = 250 // ms

function ItemForm({
  start,
  writtenBefore = null,
  isEdit = false,
  alwaysIn,
  save,
  pageAfter,
}: {
  start: Draft
  /** What the AI wrote when this item was added. */
  writtenBefore?: ItemSuggestion | null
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

  // The AI fills in what is still empty, once. What someone typed stays.
  const { photo_suggestions: canLook, photos_per_item: maxPhotos } = useSession()
  const language = useLanguage()
  const [written, setWritten] = useState(writtenBefore)
  const [ticked, setTicked] = useState<string[]>([])
  const isEmpty = (field: (typeof FROM_PHOTOS)[number], now = draft) => !now[field].trim()
  const look = useMutation({
    mutationFn: (photos: string[]) =>
      api.suggestItem({ photos, title: draft.title.trim() || null, language }),
    // The answer comes all at once, but one photo and one field at a time is easier to follow.
    onSuccess: async (seen, photos) => {
      const tick = (step: string) => {
        setTicked((before) => [...before, step])
        return new Promise((resolve) => setTimeout(resolve, BETWEEN_TICKS))
      }
      setWritten(seen)
      for (const photo of photos) await tick(photo)
      for (const field of FROM_PHOTOS.filter((field) => isEmpty(field))) {
        setDraft((now) => (isEmpty(field, now) ? { ...now, [field]: seen[field] } : now))
        await tick(field)
      }
    },
  })
  const photoStage = ({ id }: PhotoInfo): Stage => {
    if (ticked.includes(id)) return 'done'
    return look.isPending && look.variables.includes(id) ? 'working' : undefined
  }
  const fieldStage = (field: (typeof FROM_PHOTOS)[number]): Stage => {
    if (isEmpty(field)) return look.isPending ? 'working' : undefined
    return ticked.includes(field) && draft[field] === written?.[field] ? 'done' : undefined
  }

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
        suggestion_id: written?.id,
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
          max={maxPhotos}
          upload={upload}
          onRemove={(photo) => {
            change({ photos: draft.photos.filter((other) => other !== photo) })
            // The photos it had before are only deleted when it is saved without them.
            if (!start.photos.some(({ id }) => id === photo.id)) {
              api.deletePhoto(photo.id).catch(() => {})
            }
          }}
          stageOf={photoStage}
        >
          {(written ||
            look.isPending ||
            (canLook && draft.photos.length > 0 && FROM_PHOTOS.some((field) => isEmpty(field)))) && (
            <AIButton
              written={written}
              isLooking={look.isPending}
              disabled={upload.isPending}
              onFillIn={() => look.mutate(draft.photos.map(({ id }) => id))}
              onReported={() => setWritten(written && { ...written, reported: true })}
            />
          )}
        </PhotoPicker>
        <ErrorText error={look.error} />
        <div
          className={cn(
            'grid transition-[grid-template-rows,margin] duration-300 motion-reduce:transition-none',
            look.isSuccess ? 'grid-rows-[1fr]' : '-mt-3 grid-rows-[0fr]',
          )}
        >
          <p role="status" className="overflow-hidden text-sm">
            {look.isPending && <span className="sr-only">{t('itemForm.looking')}</span>}
            {look.isSuccess && t('itemForm.filledIn')}
          </p>
        </div>
      </div>
      <Field id="title" label={t('itemForm.title')} stage={fieldStage('title')}>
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
      <Field
        id="description"
        label={t('itemForm.description')}
        optional
        stage={fieldStage('description')}
      >
        <Textarea
          id="description"
          maxLength={2000}
          placeholder={t('itemForm.descriptionExample')}
          value={draft.description}
          onChange={(event) => change({ description: event.target.value })}
          onBlur={() => setNamed(draft)}
        />
      </Field>
      <Field
        id="category"
        label={t('itemForm.category')}
        hint={categoryHint}
        stage={fieldStage('category_id')}
      >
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
