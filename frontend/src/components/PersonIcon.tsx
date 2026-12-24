import { Avatar, AvatarFallback } from './ui/avatar'

export function PersonIcon({ name }: { name: string }) {
  const words = name.split(/\s+/).filter(Boolean)
  const initials = [words[0], words.length > 1 ? words.at(-1) : undefined]
    .map((word) => (word ? [...word][0] : ''))
    .join('')
  return (
    <Avatar aria-hidden className="size-10 after:hidden">
      <AvatarFallback className="bg-primary/12 font-medium text-primary uppercase">
        {initials}
      </AvatarFallback>
    </Avatar>
  )
}
