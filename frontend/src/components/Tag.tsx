import { cn } from 'cn'
import type { ReactNode } from 'react'

/** The yellow label on something that is lent out. It swings when its surroundings are hovered. */
export function Tag({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <span
      className={cn(
        'hop absolute -rotate-3 rounded-md bg-sun px-2 py-1 text-xs font-medium whitespace-nowrap text-[oklch(0.25_0.045_265)] motion-safe:group-hover:rotate-6',
        className,
      )}
    >
      {children}
    </span>
  )
}
