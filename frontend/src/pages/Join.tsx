import { useMutation, useSuspenseQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'
import { api } from '@/api/client'
import { inviteQuery, queryClient, useSession, communitiesQuery } from '@/api/queries'
import { ButtonLink } from '@/components/ButtonLink'
import { ErrorText } from '@/components/ErrorText'
import { SignInButtons } from '@/components/SignInButtons'
import { Button } from '@/components/ui/button'

export function Join() {
  const { t } = useTranslation()
  const token = useParams().token!
  const { user } = useSession()
  const { data: invite } = useSuspenseQuery(inviteQuery(token))
  return (
    <div className="flex max-w-2xl flex-col gap-8">
      <title>{`${invite.community_name} · ${t('name')}`}</title>
      <div className="flex flex-col gap-2">
        <h1 className="flex flex-col gap-1">
          <span className="text-lg text-muted-foreground">{t('join.invited')}</span>
          <span className="text-4xl font-semibold tracking-tight text-balance break-words sm:text-5xl">
            {invite.community_name}
          </span>
        </h1>
        <p className="text-lg text-muted-foreground">
          {t('community.people', { count: invite.member_count })}
        </p>
      </div>
      {!user ? (
        <div className="flex flex-col gap-4">
          <p>{t('join.signInFirst')}</p>
          <SignInButtons />
        </div>
      ) : invite.already_member_of ? (
        <div className="flex flex-col items-start gap-4">
          <p>{t('join.already')}</p>
          <ButtonLink to={`/c/${invite.already_member_of}`} size="lg">
            {t('join.open')}
          </ButtonLink>
        </div>
      ) : (
        <JoinButton token={token} name={user.name} />
      )}
    </div>
  )
}

function JoinButton({ token, name }: { token: string; name: string }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const join = useMutation({
    mutationFn: () => api.acceptInvite(token),
    onSuccess: async ({ slug }) => {
      void queryClient.invalidateQueries({ queryKey: communitiesQuery.queryKey })
      await navigate(`/c/${slug}`, { replace: true })
      queryClient.removeQueries({ queryKey: inviteQuery(token).queryKey })
    },
  })
  return (
    <div className="flex flex-col items-start gap-4">
      <Button size="lg" disabled={join.isPending} onClick={() => join.mutate()}>
        {t('join.join')}
      </Button>
      <ErrorText error={join.error} />
      <p className="text-sm text-muted-foreground">{t('join.signedInAs', { name })}</p>
    </div>
  )
}
