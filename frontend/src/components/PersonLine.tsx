import type { ReactNode } from 'react'
import { PersonIcon } from './PersonIcon'

/** A person, with a few words about what they have to do with this page. */
export function PersonLine({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="flex items-center gap-3">
      <PersonIcon name={name} />
      <p className="flex min-w-0 flex-col">
        <span className="truncate font-medium">{name}</span>
        <span className="text-sm text-muted-foreground">{children}</span>
      </p>
    </div>
  )
}
