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
  // It stays one and the same button, so that people who use a keyboard keep their place.
  return (
    <>
      <Button
        variant="outline"
        className={cn(
          // As wide as its longest text, or it would jump between lines on small phones.
          'min-w-46 aria-disabled:pointer-events-none',
          !written && 'aria-disabled:opacity-50', // The thanks should stay easy to read.
        )}
        disabled={written ? written.reported : isLooking || disabled}
        focusableWhenDisabled
        onClick={written ? () => setIsReporting(true) : onFillIn}
      >
        {!written ? (
          <SparklesIcon data-icon="inline-start" />
        ) : written.reported ? (
          <CheckIcon data-icon="inline-start" className="text-success" />
        ) : (
          <FlagIcon data-icon="inline-start" />
        )}
        {!written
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
