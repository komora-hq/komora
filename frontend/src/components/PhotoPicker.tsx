import type { UseMutationResult } from '@tanstack/react-query'
import { cn } from 'cn'
import { ImagePlusIcon, XIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { photoUrl } from '@/api/client'
import type { PhotoInfo } from '@/api/schema'
import { ErrorText } from './ErrorText'
import { Button, buttonVariants } from './ui/button'

const MAX_PHOTOS = 6

/** The photos of a thing. They are uploaded as soon as they are chosen. */
export function PhotoPicker({
  photos,
  upload,
  onRemove,
  children,
}: {
  photos: PhotoInfo[]
  upload: UseMutationResult<void, Error, File[]>
  onRemove: (photo: PhotoInfo) => void
  /** What else can be done with the photos, next to the button that adds them. */
  children?: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <div role="group" aria-labelledby="photos" className="flex flex-col gap-3">
      <p id="photos" className="text-sm font-medium">
        {t('itemForm.photos')}
      </p>
      {photos.length > 0 && (
        <ul className="flex flex-wrap gap-3">
          {photos.map((photo, index) => (
            <li key={photo.id} className="relative">
              <img
                src={photoUrl(photo, 'small')}
                alt=""
                className="size-24 rounded-lg bg-muted object-cover"
              />
              <Button
                variant="secondary"
                size="icon-sm"
                className="absolute -top-2 -right-2 rounded-full border shadow-sm"
                aria-label={t('itemForm.removePhoto', { number: index + 1 })}
                onClick={() => onRemove(photo)}
              >
                <XIcon />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-3 empty:hidden">
        {photos.length < MAX_PHOTOS && (
          <div>
            <input
              id="add-photos"
              type="file"
              multiple
              accept="image/*,.heic,.heif"
              disabled={upload.isPending}
              aria-describedby="photos-hint"
              className="peer sr-only"
              onChange={(event) => {
                const files = [...(event.target.files ?? [])].slice(0, MAX_PHOTOS - photos.length)
                event.target.value = '' // So that the same file can be chosen again.
                if (files.length) upload.mutate(files)
              }}
            />
            <label
              htmlFor="add-photos"
              className={cn(
                buttonVariants({ variant: 'outline' }),
                'cursor-pointer peer-focus-visible:border-ring peer-focus-visible:ring-3 peer-focus-visible:ring-ring/50 peer-disabled:cursor-default peer-disabled:opacity-50',
              )}
            >
              <ImagePlusIcon data-icon="inline-start" />
              {upload.isPending ? t('itemForm.uploading') : t('itemForm.addPhotos')}
            </label>
          </div>
        )}
        {children}
      </div>
      <ErrorText error={upload.error} />
      <p id="photos-hint" className="text-sm text-muted-foreground">
        {t('itemForm.photosHint', { max: MAX_PHOTOS })}
      </p>
    </div>
  )
}
