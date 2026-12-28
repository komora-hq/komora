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
import { type ReactNode, useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Tag } from './Tag'

/** The storage room itself: neighbours' things on shelves, with one of them lent out. */
export function Shelves() {
  const { t } = useTranslation()
  const room = useRef<HTMLDivElement>(null)
  useEffect(() => shakeNowAndThen(room.current!), [])
  return (
    <div
      ref={room}
      aria-hidden
      className="relative rounded-2xl border bg-card px-5 pt-2 pb-7 sm:px-8"
    >
      <Shelf>
        <Thing icon={GuitarIcon} />
        <Thing icon={BookOpenIcon} />
        <Thing icon={LampDeskIcon} />
      </Shelf>
      <Shelf>
        <Thing icon={ToolboxIcon} />
        <span className="group relative size-12 rounded-t-lg border-2 border-b-0 border-dashed border-input sm:size-14">
          <Tag className="-top-5 left-1/2 -translate-x-1/2">{t('picture.tag')}</Tag>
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

/** Every few seconds a random thing gives a little shake, as if asking to be touched. */
function shakeNowAndThen(room: HTMLElement) {
  const things = [...room.querySelectorAll('.hop')]
  const lessMotion = matchMedia('(prefers-reduced-motion: reduce)')
  let last: Element | undefined
  let timer = setTimeout(shake, 1000)

  function shake() {
    timer = setTimeout(shake, 1200 + Math.random() * 2400)
    if (document.hidden || lessMotion.matches || room.matches(':hover')) return
    const others = things.filter((thing) => thing !== last)
    last = others[Math.floor(Math.random() * others.length)]
    const { width, height } = last.getBoundingClientRect()
    const angle = 400 / Math.max(width, height) // Or else the top of the ladder would fly around.
    // Hovering changes "rotate" and not "transform", so the two can happen at once.
    last.animate(
      { transform: [0, -1, 1, -0.7, 0.7, -0.3, 0].map((part) => `rotate(${part * angle}deg)`) },
      { duration: 700, easing: 'ease-in-out' },
    )
  }
  return () => clearTimeout(timer)
}

/** Leaves room on the right for the ladder. Its height and line decide where the ladder goes. */
function Shelf({ children }: { children: ReactNode }) {
  return (
    <div className="flex h-22 items-end justify-around border-b-[5px] border-primary pr-19 sm:h-25 sm:pr-24">
      {children}
    </div>
  )
}

/** The place around it stays still, so that it cannot jump away from under the pointer. */
function Thing({ icon: Icon }: { icon: LucideIcon }) {
  return (
    <span className="group shrink-0">
      <Icon
        strokeWidth={1.4}
        className="hop size-12 group-hover:text-primary motion-safe:group-hover:-translate-y-2 motion-safe:group-hover:-rotate-6 sm:size-14"
      />
    </span>
  )
}

/**
 * Leans on the top shelf and stands on the bottom one, so it spans exactly three shelves: 100 units
 * each. Its rungs are on the shelf lines and halfway between them.
 */
function Ladder() {
  const left = (y: number) => 42 - ((y + 4) * 34) / 304
  const right = (y: number) => 80 - ((y + 4) * 16) / 304
  const rungs = [50, 100, 150, 200, 250]
  const rails = `M${left(-4)} -4 ${left(300)} 300M${right(-4)} -4 ${right(300)} 300`
  return (
    <svg
      viewBox="0 0 90 300"
      // From the middle of the top shelf's line to the middle of the bottom one's: see Shelf.
      className="hop absolute top-[93.5px] right-4 h-[264px] origin-bottom overflow-visible hover:text-primary motion-safe:hover:rotate-2 sm:top-[105.5px] sm:right-6 sm:h-[300px]"
      fill="none"
      stroke="currentColor"
      strokeWidth="6"
      strokeLinecap="round"
    >
      {/* The card's colour around the rails, so that the ladder stands in front of the shelves. */}
      <path d={rails} className="stroke-card" strokeWidth="16" />
      <path d={rails} />
      {rungs.map((y) => (
        <path key={y} d={`M${left(y)} ${y}H${right(y)}`} />
      ))}
    </svg>
  )
}
