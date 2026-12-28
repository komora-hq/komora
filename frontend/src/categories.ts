import { useSuspenseQuery } from '@tanstack/react-query'
import {
  ArmchairIcon,
  BabyIcon,
  BikeIcon,
  BookOpenIcon,
  BriefcaseBusinessIcon,
  BrushCleaningIcon,
  CarIcon,
  CookingPotIcon,
  DicesIcon,
  DrillIcon,
  GraduationCapIcon,
  GuitarIcon,
  HeartPulseIcon,
  LightbulbIcon,
  type LucideIcon,
  PackageIcon,
  PartyPopperIcon,
  PawPrintIcon,
  PlugZapIcon,
  ProjectorIcon,
  ShovelIcon,
  SmartphoneIcon,
  TentIcon,
  ThumbsUpIcon,
  TruckIcon,
  UsersIcon,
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
  moving: TruckIcon,
  children: BabyIcon,
  games: DicesIcon,
  books: BookOpenIcon,
  music: GuitarIcon,
  party: PartyPopperIcon,
  health: HeartPulseIcon,
  pets: PawPrintIcon,
  skills: LightbulbIcon,
  digital: SmartphoneIcon,
  lessons: GraduationCapIcon,
  recommendations: ThumbsUpIcon,
  together: UsersIcon,
  advice: BriefcaseBusinessIcon,
}

export const categoryIcon = (id: string) => ICONS[id] ?? PackageIcon

/** All categories in the order the server gives them, named in this person's language. */
export function useCategories() {
  const language = useLanguage()
  const { data } = useSuspenseQuery(categoriesQuery)
  return data.map(({ id, names, kind }) => ({ id, name: names[language] ?? names.en, kind }))
}
