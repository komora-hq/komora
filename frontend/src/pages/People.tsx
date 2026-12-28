import { useMutation, useSuspenseQueries, useSuspenseQuery } from '@tanstack/react-query'
import { CrownIcon, EllipsisIcon, ShieldIcon, UserIcon, UserMinusIcon } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { api } from '@/api/client'
import { communityQuery, leaderboardQuery, membersQuery, useSession } from '@/api/queries'
import type { CommunityInfo, Member, Role } from '@/api/schema'
import { ConfirmButton, ConfirmDialog } from '@/components/ConfirmButton'
import { ErrorText } from '@/components/ErrorText'
import { Invites } from '@/components/Invites'
import { PersonIcon } from '@/components/PersonIcon'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatDate, useLanguage } from '@/i18n'

const RANK: Record<Role, number> = { member: 1, admin: 2, owner: 3 }

export function People() {
  const { t } = useTranslation()
  const language = useLanguage()
  const slug = useParams().slug!
  const { user } = useSession()
  const [{ data: community }, { data: members }] = useSuspenseQueries({
    queries: [communityQuery(slug), membersQuery(slug)],
  })
  const canManage = community.role !== 'member'
  return (
    <div className="flex max-w-2xl flex-col gap-12">
      {canManage && <Invites slug={slug} />}
      <Leaderboard slug={slug} />
      <section aria-labelledby="people" className="flex flex-col gap-3">
        <h2 id="people" className="text-xl font-semibold">
          {t('community.people', { count: community.member_count })}
        </h2>
        <ul className="divide-y">
          {members.map((member) => (
            <li key={member.id} className="flex items-center gap-3 py-3">
              <PersonIcon name={member.name} />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate font-medium">
                  {member.name}
                  {member.id === user?.id && (
                    <span className="font-normal text-muted-foreground"> ({t('community.you')})</span>
                  )}
                </span>
                <span className="text-sm text-muted-foreground">
                  {t('community.since', {
                    date: formatDate(member.joined_at, language, {
                      day: 'numeric',
                      month: 'long',
                      year: 'numeric',
                    }),
                  })}
                </span>
              </span>
              {member.role !== 'member' && (
                <Badge variant="secondary">{t(`roles.${member.role}`)}</Badge>
              )}
              {member.id !== user?.id && RANK[community.role] > RANK[member.role] && (
                <MemberMenu slug={slug} myRole={community.role} member={member} />
              )}
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="this-community" className="flex flex-col gap-6">
        <h2 id="this-community" className="text-xl font-semibold">
          {t('members.thisCommunity')}
        </h2>
        {canManage && <RenameForm community={community} />}
        <Leave community={community} />
      </section>
    </div>
  )
}

/** Who lends the most here. Only shown once someone has lent something. */
function Leaderboard({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const { data: board } = useSuspenseQuery(leaderboardQuery(slug))
  if (!board.places.length && !board.mine) return null
  return (
    <section aria-labelledby="leaderboard" className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id="leaderboard" className="text-xl font-semibold">
          {t('leaderboard.title')}
        </h2>
        <p className="text-muted-foreground">{t('leaderboard.intro')}</p>
      </div>
      <ol className="flex flex-col gap-2">
        {board.places.map((place, index) => (
          <li key={place.id} className="flex items-center gap-3">
            <span className="w-6 text-right font-semibold text-muted-foreground tabular-nums">
              {index + 1}
            </span>
            <PersonIcon name={place.name} />
            <span className="min-w-0 flex-1 truncate font-medium">{place.name}</span>
            <span className="text-muted-foreground">
              {t('leaderboard.lent', { count: place.lent })}
            </span>
          </li>
        ))}
      </ol>
      {!board.shown && (
        <p className="text-sm text-muted-foreground">
          {t('leaderboard.hidden', { count: board.mine })}{' '}
          <Link to="/settings" className="underline underline-offset-4">
            {t('leaderboard.settings')}
          </Link>
        </p>
      )}
    </section>
  )
}

/** What an owner or admin can do with someone below them. */
function MemberMenu({ slug, myRole, member }: { slug: string; myRole: Role; member: Member }) {
  const { t } = useTranslation()
  const [asking, setAsking] = useState<'owner' | 'remove' | null>(null)
  const changeRole = useMutation({
    mutationFn: (role: Role) => api.changeRole(slug, member.id, role),
  })
  const handOver = useMutation({ mutationFn: () => api.changeRole(slug, member.id, 'owner') })
  const remove = useMutation({ mutationFn: () => api.removeMember(slug, member.id) })
  const close = (open: boolean) => !open && setAsking(null)
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger render={<Button variant="ghost" size="icon" />}>
          <EllipsisIcon />
          <span className="sr-only">{t('members.menu', { name: member.name })}</span>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-60">
          {member.role === 'member' ? (
            <DropdownMenuItem onClick={() => changeRole.mutate('admin')}>
              <ShieldIcon />
              {t('members.makeAdmin')}
            </DropdownMenuItem>
          ) : (
            <DropdownMenuItem onClick={() => changeRole.mutate('member')}>
              <UserIcon />
              {t('members.makeMember')}
            </DropdownMenuItem>
          )}
          {myRole === 'owner' && (
            <DropdownMenuItem onClick={() => setAsking('owner')}>
              <CrownIcon />
              {t('members.makeOwner')}
            </DropdownMenuItem>
          )}
          <DropdownMenuSeparator />
          <DropdownMenuItem variant="destructive" onClick={() => setAsking('remove')}>
            <UserMinusIcon />
            {t('members.remove')}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <ErrorText error={changeRole.error} />
      <ConfirmDialog
        open={asking === 'owner'}
        onOpenChange={close}
        label={t('members.makeOwner')}
        title={t('members.handOverTitle', { name: member.name })}
        text={t('members.handOverText', { name: member.name })}
        action={handOver}
      />
      <ConfirmDialog
        open={asking === 'remove'}
        onOpenChange={close}
        label={t('members.remove')}
        title={t('members.removeTitle', { name: member.name })}
        text={t('members.removeText')}
        action={remove}
      />
    </>
  )
}

function RenameForm({ community }: { community: CommunityInfo }) {
  const { t } = useTranslation()
  const [name, setName] = useState(community.name)
  const rename = useMutation({ mutationFn: () => api.renameCommunity(community.slug, name) })
  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        rename.mutate()
      }}
    >
      <Label htmlFor="community-name">{t('members.name')}</Label>
      <div className="flex flex-wrap gap-3">
        <Input
          id="community-name"
          className="max-w-sm"
          required
          maxLength={80}
          autoComplete="off"
          value={name}
          onChange={(event) => setName(event.target.value.trimStart())}
        />
        <Button
          type="submit"
          variant="outline"
          disabled={rename.isPending || name.trim() === community.name}
        >
          {t('members.rename')}
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">{t('members.addressStays')}</p>
      <ErrorText error={rename.error} />
    </form>
  )
}

function Leave({ community }: { community: CommunityInfo }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const leave = useMutation({
    mutationFn: () => api.leaveCommunity(community.slug),
    onSuccess: () => navigate('/communities'),
  })
  const alone = community.member_count === 1
  if (community.role === 'owner' && !alone) {
    return <p className="text-muted-foreground">{t('members.ownerStays')}</p>
  }
  return (
    <div className="flex flex-col items-start gap-2">
      <ConfirmButton
        variant="outline"
        label={t('members.leave')}
        title={t('members.leaveTitle', { name: community.name })}
        text={t(alone ? 'members.leaveLastText' : 'members.leaveText')}
        action={leave}
      />
    </div>
  )
}
