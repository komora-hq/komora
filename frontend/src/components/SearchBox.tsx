import { SearchIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Input } from './ui/input'

/** Searches a moment after someone stops typing. */
export function SearchBox({
  value,
  onSearch,
}: {
  value: string
  onSearch: (text: string) => void
}) {
  const { t } = useTranslation()
  const [typed, setTyped] = useState(value)
  const sent = useRef(value)

  useEffect(() => {
    if (value === sent.current) return
    sent.current = value // It changed some other way, such as by going back to all things.
    setTyped(value)
  }, [value])

  useEffect(() => {
    if (typed === sent.current) return
    const timer = setTimeout(() => {
      sent.current = typed
      onSearch(typed)
    }, 250)
    return () => clearTimeout(timer)
  }, [typed, onSearch])

  return (
    <search className="relative">
      <SearchIcon
        aria-hidden
        className="pointer-events-none absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-muted-foreground"
      />
      <Input
        type="search"
        enterKeyHint="search"
        autoComplete="off"
        maxLength={100}
        aria-label={t('things.search')}
        placeholder={t('things.example')}
        className="h-12 pl-11 md:text-base"
        value={typed}
        onChange={(event) => setTyped(event.target.value)}
      />
    </search>
  )
}
