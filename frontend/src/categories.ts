import { useSuspenseQuery } from '@tanstack/react-query'
import {
  ArmchairIcon,
  BabyIcon,
  BikeIcon,
  BookOpenIcon,
  BrushCleaningIcon,
  CarIcon,
  CookingPotIcon,
  DicesIcon,
  DrillIcon,
  GuitarIcon,
  HeartPulseIcon,
  type LucideIcon,
  PackageIcon,
  PartyPopperIcon,
  PawPrintIcon,
  PlugZapIcon,
  ProjectorIcon,
  ShovelIcon,
  TentIcon,
} from 'lucide-react'
import { categoriesQuery } from './api/queries'
import { useLanguage } from './i18n'

const ICONS: Record<string, LucideIcon> = {
  tools: DrillIcon,
  garden: ShovelIcon,
  kitchen: CookingPotIcon,
  cleaning: BrushCleaningIcon,
  home: ArmchairIcon,
  power: PlugZapIcon,
  electronics: ProjectorIcon,
  outdoors: TentIcon,
  sport: BikeIcon,
  vehicles: CarIcon,
  children: BabyIcon,
  games: DicesIcon,
  books: BookOpenIcon,
  music: GuitarIcon,
  party: PartyPopperIcon,
  health: HeartPulseIcon,
  pets: PawPrintIcon,
}

export const categoryIcon = (id: string) => ICONS[id] ?? PackageIcon

/** All categories in the order the server gives them, named in this person's language. */
export function useCategories() {
  const language = useLanguage()
  const { data } = useSuspenseQuery(categoriesQuery)
  return data.map(({ id, names }) => ({ id, name: names[language] ?? names.en }))
}
