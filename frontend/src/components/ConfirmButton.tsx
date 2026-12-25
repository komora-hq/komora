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
  className,
  ...rest
}: Omit<ConfirmProps, 'open' | 'onOpenChange'> & {
  className?: string
} & VariantProps<typeof buttonVariants>) {
  const [open, setOpen] = useState(false)
  const { title, text, keep, action, confirm, ...look } = rest
  return (
    <ConfirmDialog
      {...{ label, title, text, keep, action, confirm, open }}
      onOpenChange={setOpen}
      trigger={
        <AlertDialogTrigger render={<Button className={className} {...look} />}>
          {label}
        </AlertDialogTrigger>
      }
    />
  )
}

type ConfirmProps = {
  label: string
  title: string
  text: string
  /** The way out, for when "Cancel" could be misunderstood. */
  keep?: string
  /** What the button in the dialog says, when it is not the same as the label. */
  confirm?: string
  action: UseMutationResult<unknown, Error, void>
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** The question itself, for when something else, such as a menu, opens it. */
export function ConfirmDialog({
  label,
  title,
  text,
  keep,
  confirm,
  action,
  open,
  onOpenChange,
  trigger,
}: ConfirmProps & { trigger?: React.ReactNode }) {
  const { t } = useTranslation()
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      {trigger}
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
            onClick={() => action.mutate(undefined, { onSuccess: () => onOpenChange(false) })}
          >
            {confirm ?? label}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
