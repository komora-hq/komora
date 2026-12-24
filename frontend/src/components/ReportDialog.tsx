import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '@/api/client'
import type { ItemSuggestion, MistakeReport } from '@/api/schema'
import { useCategories } from '@/categories'
import { ErrorText } from './ErrorText'
import { Field } from './Field'
import { Button } from './ui/button'
import { Checkbox } from './ui/checkbox'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from './ui/dialog'
import { Label } from './ui/label'
import { Textarea } from './ui/textarea'

/** Asks someone what the AI got wrong about their photos. */
export function ReportDialog({
  suggestion,
  open,
  onOpenChange,
  onSent,
}: {
  suggestion: ItemSuggestion
  open: boolean
  onOpenChange: (open: boolean) => void
  onSent?: () => void
}) {
  const { t } = useTranslation()
  const category = useCategories().find(({ id }) => id === suggestion.category_id)
  const [wrong, setWrong] = useState<MistakeReport['wrong']>([])
  const [comment, setComment] = useState('')
  const send = useMutation({
    mutationFn: () => api.reportMistakes(suggestion.id, { wrong, comment }),
    onSuccess: () => {
      onSent?.()
      onOpenChange(false)
    },
  })
  const parts = [
    { part: 'title', label: t('itemForm.title'), text: suggestion.title },
    { part: 'description', label: t('itemForm.description'), text: suggestion.description },
    { part: 'category_id', label: t('itemForm.category'), text: category?.name },
  ] as const
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form
          className="grid gap-5"
          onSubmit={(event) => {
            event.preventDefault()
            event.stopPropagation() // React would send the form that this window was opened from too.
            send.mutate()
          }}
        >
          <DialogHeader>
            <DialogTitle>{t('report.title')}</DialogTitle>
            <DialogDescription>{t('report.who')}</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-4">
            {parts.map(
              ({ part, label, text }) =>
                text && (
                  <Label key={part} className="items-start gap-3">
                    <Checkbox
                      checked={wrong.includes(part)}
                      onCheckedChange={(isOn) =>
                        setWrong(isOn ? [...wrong, part] : wrong.filter((other) => other !== part))
                      }
                    />
                    <span className="flex min-w-0 flex-col gap-1 pt-0.5">
                      {label}
                      <span className="line-clamp-3 leading-snug font-normal wrap-anywhere text-muted-foreground">
                        {text}
                      </span>
                    </span>
                  </Label>
                ),
            )}
          </div>
          <Field id="report-comment" label={t('report.comment')} optional>
            <Textarea
              id="report-comment"
              maxLength={2000}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
            />
          </Field>
          <ErrorText error={send.error} />
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>{t('common.cancel')}</DialogClose>
            <Button
              type="submit"
              disabled={send.isPending || (!wrong.length && !comment.trim())}
            >
              {t('report.send')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
