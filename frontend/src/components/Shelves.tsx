import {
  BikeIcon,
  BookOpenIcon,
  CookingPotIcon,
  DicesIcon,
  DrillIcon,
  GuitarIcon,
  LampDeskIcon,
  type LucideIcon,
  ProjectorIcon,
  SproutIcon,
  TentIcon,
  ToolboxIcon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

/** The storage room itself: neighbours' things on shelves, with one of them lent out. */
export function Shelves() {
  const { t } = useTranslation()
  return (
    <div aria-hidden className="relative rounded-2xl border bg-card px-5 pt-2 pb-7 sm:px-8">
      <Shelf>
        <Thing icon={GuitarIcon} />
        <Thing icon={BookOpenIcon} />
        <Thing icon={LampDeskIcon} />
      </Shelf>
      <Shelf>
        <Thing icon={ToolboxIcon} />
        <span className="relative size-12 rounded-t-lg border-2 border-b-0 border-dashed border-input sm:size-14">
          <span className="absolute -top-5 left-1/2 -translate-x-1/2 -rotate-3 rounded-md bg-sun px-2 py-1 text-xs font-medium whitespace-nowrap text-[oklch(0.25_0.045_265)]">
            {t('picture.tag')}
          </span>
        </span>
        <Thing icon={DrillIcon} />
      </Shelf>
      <Shelf>
        <Thing icon={TentIcon} />
        <Thing icon={DicesIcon} />
        <Thing icon={CookingPotIcon} />
      </Shelf>
      <Shelf>
        <Thing icon={ProjectorIcon} />
        <Thing icon={SproutIcon} />
        <Thing icon={BikeIcon} />
      </Shelf>
      <Ladder />
    </div>
  )
}

/** Leaves room on the right for the ladder. */
function Shelf({ children }: { children: ReactNode }) {
  return (
    <div className="flex h-22 items-end justify-around border-b-[5px] border-primary pr-19 sm:h-25 sm:pr-24">
      {children}
    </div>
  )
}

function Thing({ icon: Icon }: { icon: LucideIcon }) {
  return <Icon strokeWidth={1.4} className="size-12 shrink-0 sm:size-14" />
}

function Ladder() {
  const rails = 'M42 6 8 277M80 6 64 277'
  const rungs = [44, 86, 128, 170, 212, 254]
  return (
    <svg
      viewBox="0 0 90 283"
      className="absolute right-4 bottom-0 h-3/4 sm:right-6"
      fill="none"
      stroke="currentColor"
      strokeWidth="6"
      strokeLinecap="round"
    >
      <path d={rails} className="stroke-card" strokeWidth="16" />
      <path d={rails} />
      {rungs.map((y) => (
        <path key={y} d={`M${42 - ((y - 6) * 34) / 271} ${y}H${80 - ((y - 6) * 16) / 271}`} />
      ))}
    </svg>
  )
}
