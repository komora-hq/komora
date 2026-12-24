import type { UseMutationResult } from '@tanstack/react-query'
import type { VariantProps } from 'class-variance-authority'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorText } from './ErrorText'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from './ui/alert-dialog'
import { Button, type buttonVariants } from './ui/button'

/** A button that asks once more before it does something that cannot be undone. */
export function ConfirmButton({
  label,
  title,
  text,
  keep,
  action,
  className,
  ...look
}: {
  label: string
  title: string
  text: string
  /** The way out, for when "Cancel" could be misunderstood. */
  keep?: string
  action: UseMutationResult<unknown, Error, void>
  className?: string
} & VariantProps<typeof buttonVariants>) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  return (
    <AlertDialog open={open} onOpenChange={setOpen}>
      <AlertDialogTrigger render={<Button className={className} {...look} />}>
        {label}
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{title}</AlertDialogTitle>
          <AlertDialogDescription>{text}</AlertDialogDescription>
        </AlertDialogHeader>
        <ErrorText error={action.error} />
        <AlertDialogFooter>
          <AlertDialogCancel>{keep ?? t('common.cancel')}</AlertDialogCancel>
          <AlertDialogAction
            variant="destructive"
            disabled={action.isPending}
            onClick={() => action.mutate(undefined, { onSuccess: () => setOpen(false) })}
          >
            {label}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
