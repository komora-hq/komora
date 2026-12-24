import { cn } from 'cn'
import { CheckIcon, FlagIcon, SparklesIcon } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { ItemSuggestion } from '@/api/schema'
import { ReportDialog } from './ReportDialog'
import { Button } from './ui/button'

/** Fills in the form once. After that, it is for reporting what the AI got wrong. */
export function AIButton({
  written,
  isLooking,
  disabled,
  onFillIn,
  onReported,
}: {
  written: ItemSuggestion | null
  isLooking: boolean
  disabled: boolean
  onFillIn: () => void
  onReported: () => void
}) {
  const { t } = useTranslation()
  const [isReporting, setIsReporting] = useState(false)
  const isDone = !!written && !isLooking
  // It stays one and the same button, so that people who use a keyboard keep their place.
  return (
    <>
      <Button
        variant="outline"
        className={cn(
          // As wide as its longest text, or it would jump between lines on small phones.
          'relative min-w-46 aria-disabled:pointer-events-none',
          // The light stays bright while the AI is looking, and the thanks stay easy to read.
          isLooking ? 'text-muted-foreground' : !written && 'aria-disabled:opacity-50',
        )}
        disabled={isLooking || (written ? written.reported : disabled)}
        focusableWhenDisabled
        onClick={isDone ? () => setIsReporting(true) : onFillIn}
      >
        <span
          aria-hidden
          className={cn(
            'pointer-events-none absolute inset-0 transition-[opacity,display] transition-discrete duration-700',
            isDone && 'hidden opacity-0',
          )}
        >
          <span
            className={cn(
              'absolute -inset-px blur-[6px] transition-opacity duration-700',
              !isLooking && 'opacity-60',
            )}
          >
            <span className="running-light p-[5px]" />
          </span>
          <span className="running-light p-0.5" />
        </span>
        {!isDone ? (
          <SparklesIcon data-icon="inline-start" />
        ) : written.reported ? (
          <CheckIcon data-icon="inline-start" className="text-success" />
        ) : (
          <FlagIcon data-icon="inline-start" />
        )}
        {!isDone
          ? t(isLooking ? 'itemForm.looking' : 'itemForm.fillIn')
          : t(written.reported ? 'report.sent' : 'report.open')}
      </Button>
      {written && (
        <ReportDialog
          suggestion={written}
          open={isReporting}
          onOpenChange={setIsReporting}
          onSent={onReported}
        />
      )}
    </>
  )
}
