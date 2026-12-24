import { cn } from 'cn'
import { CheckIcon, LoaderCircleIcon } from 'lucide-react'

/** How far the AI is with something: nothing is shown before it starts, or after it fails. */
export type Stage = 'working' | 'done' | undefined

/** Turns while the AI is working. */
export function Wheel({ className }: { className?: string }) {
  return (
    <LoaderCircleIcon
      aria-hidden
      className={cn('size-5 animate-spin text-primary motion-reduce:animate-pulse', className)}
    />
  )
}

/** Shows that the AI is done with something. */
export function Tick({ label, className }: { label: string; className?: string }) {
  return (
    <span
      role="img"
      aria-label={label}
      className={cn(
        'grid size-5 animate-in place-items-center rounded-full bg-success text-success-foreground zoom-in-50 motion-reduce:animate-none',
        className,
      )}
    >
      <CheckIcon className="size-3.5 stroke-3" />
    </span>
  )
}
