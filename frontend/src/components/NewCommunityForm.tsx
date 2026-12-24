import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { api } from '@/api/client'
import { queryClient, communityQuery, communitiesQuery } from '@/api/queries'
import { ErrorText } from './ErrorText'
import { Button } from './ui/button'
import { Input } from './ui/input'
import { Label } from './ui/label'

export function NewCommunityForm() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const create = useMutation({
    mutationFn: api.createCommunity,
    onSuccess: async (community) => {
      queryClient.setQueryData(communityQuery(community.slug).queryKey, community)
      void queryClient.invalidateQueries({ queryKey: communitiesQuery.queryKey, exact: true })
      await navigate(`/c/${community.slug}`)
    },
  })
  return (
    <form
      className="flex max-w-sm flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault()
        create.mutate(name)
      }}
    >
      <div className="flex flex-col gap-2">
        <Label htmlFor="community-name">{t('newCommunity.name')}</Label>
        <Input
          id="community-name"
          required
          maxLength={80}
          autoComplete="off"
          placeholder={t('newCommunity.example')}
          value={name}
          onChange={(event) => setName(event.target.value.trimStart())}
        />
      </div>
      <ErrorText error={create.error} />
      <Button type="submit" className="self-start" disabled={create.isPending}>
        {t('newCommunity.create')}
      </Button>
    </form>
  )
}
