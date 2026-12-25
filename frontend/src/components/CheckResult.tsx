import { CircleAlertIcon, CircleCheckIcon } from 'lucide-react'

/** What went wrong when an admin checked a setting, in the words of the program that failed. */
export function Problem({ text }: { text: string }) {
  return (
    <p role="alert" className="flex gap-2 text-sm break-words text-destructive">
      <CircleAlertIcon className="size-5 shrink-0" aria-hidden />
      <span className="min-w-0">{text}</span>
    </p>
  )
}

/** The setting works. */
export function Fine({ text }: { text: string }) {
  return (
    <p role="status" className="flex gap-2 text-sm">
      <CircleCheckIcon className="size-5 shrink-0 text-primary" aria-hidden />
      {text}
    </p>
  )
}
