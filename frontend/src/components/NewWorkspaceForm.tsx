import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { api } from '@/api/client'
import { queryClient, workspaceQuery, workspacesQuery } from '@/api/queries'
import { ErrorText } from './ErrorText'
import { Button } from './ui/button'
import { Input } from './ui/input'
import { Label } from './ui/label'

export function NewWorkspaceForm() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const create = useMutation({
    mutationFn: api.createWorkspace,
    onSuccess: async (workspace) => {
      queryClient.setQueryData(workspaceQuery(workspace.slug).queryKey, workspace)
      void queryClient.invalidateQueries({ queryKey: workspacesQuery.queryKey, exact: true })
      await navigate(`/w/${workspace.slug}`)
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
        <Label htmlFor="workspace-name">{t('newWorkspace.name')}</Label>
        <Input
          id="workspace-name"
          required
          maxLength={80}
          autoComplete="off"
          placeholder={t('newWorkspace.example')}
          value={name}
          onChange={(event) => setName(event.target.value.trimStart())}
        />
      </div>
      <ErrorText error={create.error} />
      <Button type="submit" className="self-start" disabled={create.isPending}>
        {t('newWorkspace.create')}
      </Button>
    </form>
  )
}
