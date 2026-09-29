import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Search, Upload, UserPlus } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { StatusBadge } from '../../components/StatusBadge';
import { Alert, Badge, Button, Card, EmptyState, Field, Initials, Modal, PageHeader, Select, Spinner, TextArea, TextInput } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';
import { formatDateTime } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';

const PAGE = 50;

export function UsersPage() {
  const { t, i18n } = useTranslation();
  const { can } = useAuth();
  const [search, setSearch] = useState('');
  const [role, setRole] = useState('');
  const [status, setStatus] = useState('');
  const [offset, setOffset] = useState(0);
  const [inviting, setInviting] = useState(false);
  const [importing, setImporting] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);

  const roles = useQuery({ queryKey: ['roles'], queryFn: async () => unwrap(await api.GET('/api/v1/roles')) });
  const users = useQuery({
    queryKey: ['users', search, role, status, offset],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/users', {
          params: { query: { search: search || undefined, role: role || undefined, status: status || undefined, limit: PAGE, offset } },
        }),
      ),
  });
  const manage = can(P.usersManage);

  return (
    <div>
      <PageHeader
        title={t('users.title')}
        subtitle={t('users.subtitle')}
        actions={
          manage && (
            <>
              <Button variant="secondary" onClick={() => setImporting(true)}>
                <Upload className="h-4 w-4" aria-hidden />
                {t('users.import')}
              </Button>
              <Button onClick={() => setInviting(true)}>
                <UserPlus className="h-4 w-4" aria-hidden />
                {t('users.invite')}
              </Button>
            </>
          )
        }
      />
      <Card>
        <div className="grid gap-3 border-b border-gray-100 p-4 md:grid-cols-3">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-gray-400" aria-hidden />
            <TextInput aria-label={t('common.search')} className="pl-9" placeholder={t('users.searchPlaceholder')} value={search} onChange={(e) => { setSearch(e.target.value); setOffset(0); }} />
          </div>
          <Select aria-label={t('users.role')} value={role} onChange={(e) => { setRole(e.target.value); setOffset(0); }}>
            <option value="">{t('users.allRoles')}</option>
            {(roles.data ?? []).map((r) => <option key={r.id} value={r.code}>{r.name}</option>)}
          </Select>
          <Select aria-label={t('users.status')} value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
            <option value="">{t('users.allStatuses')}</option>
            {['INVITED', 'ACTIVE', 'DEACTIVATED'].map((s) => <option key={s} value={s}>{t(`status.user.${s}`)}</option>)}
          </Select>
        </div>
        {users.isPending ? (
          <Spinner />
        ) : (users.data?.items ?? []).length === 0 ? (
          <div className="p-6"><EmptyState>{t('users.empty')}</EmptyState></div>
        ) : (
          <>
          <ul className="divide-y divide-gray-100 md:hidden">
            {users.data?.items.map((u) => (
              <li key={u.id}>
                <button type="button" onClick={() => setEditing(u.id)} className="flex w-full items-center gap-3 p-4 text-left">
                  <Initials name={u.full_name} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-black">{u.full_name}</span>
                    <span className="block truncate text-xs text-gray-500">{u.email}</span>
                    <span className="mt-1 flex flex-wrap gap-1">
                      {u.roles.map((r) => <Badge key={r.id} tone="indigo">{roleName(roles.data, r.name)}</Badge>)}
                      {u.status !== 'ACTIVE' && <StatusBadge status={u.status} kind="user" />}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full text-left text-sm">
              <thead className="bg-gray-50 text-[10px] font-black uppercase tracking-widest text-gray-500">
                <tr>
                  <th className="p-4">{t('users.name')}</th>
                  <th className="p-4">{t('users.roles')}</th>
                  <th className="p-4">{t('users.groups')}</th>
                  <th className="p-4">{t('users.status')}</th>
                  <th className="p-4">{t('users.lastLogin')}</th>
                  <th className="p-4"><span className="sr-only">{t('common.actions')}</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {users.data?.items.map((u) => (
                  <tr key={u.id}>
                    <td className="p-4">
                      <div className="flex items-center gap-3">
                        <Initials name={u.full_name} />
                        <div>
                          <p className="font-black">{u.full_name}</p>
                          <p className="text-xs text-gray-500">{[u.email, u.idalu && `IDALU ${u.idalu}`].filter(Boolean).join(' · ')}</p>
                        </div>
                      </div>
                    </td>
                    <td className="p-4"><div className="flex flex-wrap gap-1">{u.roles.map((r) => <Badge key={r.id} tone="indigo">{roleName(roles.data, r.name)}</Badge>)}</div></td>
                    <td className="p-4 text-xs text-gray-600">{u.groups.map((g) => `${g.name} (${g.academic_year.name})`).join(', ') || '—'}</td>
                    <td className="p-4"><StatusBadge status={u.status} kind="user" /></td>
                    <td className="p-4 text-xs text-gray-500">{formatDateTime(u.last_login, i18n.language)}</td>
                    <td className="p-4 text-right">
                      <Button variant="ghost" onClick={() => setEditing(u.id)}>{manage ? t('common.edit') : t('common.view')}</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
        <div className="flex items-center justify-between border-t border-gray-100 p-4 text-sm">
          <span className="text-gray-500">{t('common.total', { count: users.data?.count ?? 0 })}</span>
          <div className="flex gap-2">
            <Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>{t('common.previous')}</Button>
            <Button variant="secondary" disabled={(users.data?.count ?? 0) <= offset + PAGE} onClick={() => setOffset(offset + PAGE)}>{t('common.next')}</Button>
          </div>
        </div>
      </Card>
      {inviting && <InviteModal roles={roles.data ?? []} onClose={() => setInviting(false)} />}
      {importing && <ImportModal onClose={() => setImporting(false)} />}
      {editing && <EditUserModal userId={editing} roles={roles.data ?? []} manage={manage} onClose={() => setEditing(null)} />}
    </div>
  );
}

function roleName(roles: Schemas['RoleOut'][] | undefined, code: string): string {
  return roles?.find((r) => r.code === code)?.name ?? code;
}

function useSpacesAndGroups() {
  const spaces = useQuery({ queryKey: ['spaces'], queryFn: async () => unwrap(await api.GET('/api/v1/spaces')) });
  const groups = useQuery({ queryKey: ['groups'], queryFn: async () => unwrap(await api.GET('/api/v1/groups')) });
  return { spaces: spaces.data ?? [], groups: groups.data ?? [] };
}

function RoleChecks({ roles, value, onChange }: { roles: Schemas['RoleOut'][]; value: string[]; onChange: (ids: string[]) => void }) {
  const { t } = useTranslation();
  return (
    <fieldset>
      <legend className="mb-2 text-xs font-bold uppercase tracking-wide text-gray-500">{t('users.roles')}</legend>
      <div className="flex flex-wrap gap-2">
        {roles.map((r) => (
          <label key={r.id} className="inline-flex items-center gap-2 rounded-xl bg-gray-50 px-3 py-2 text-sm font-bold">
            <input type="checkbox" checked={value.includes(r.id)} onChange={(e) => onChange(e.target.checked ? [...value, r.id] : value.filter((v) => v !== r.id))} />
            {r.name}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function SpaceChecks({ value, onChange }: { value: string[]; onChange: (ids: string[]) => void }) {
  const { t } = useTranslation();
  const { spaces } = useSpacesAndGroups();
  return (
    <fieldset>
      <legend className="mb-2 text-xs font-bold uppercase tracking-wide text-gray-500">{t('users.teacherSpaces')}</legend>
      <div className="grid max-h-48 grid-cols-2 gap-2 overflow-y-auto">
        {spaces.map((s) => (
          <label key={s.id} className="inline-flex items-center gap-2 rounded-xl bg-gray-50 px-3 py-2 text-sm font-semibold">
            <input type="checkbox" checked={value.includes(s.id)} onChange={(e) => onChange(e.target.checked ? [...value, s.id] : value.filter((v) => v !== s.id))} />
            {s.name}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function InviteModal({ roles, onClose }: { roles: Schemas['RoleOut'][]; onClose: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { groups } = useSpacesAndGroups();
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [roleIds, setRoleIds] = useState<string[]>([]);
  const [groupId, setGroupId] = useState('');
  const [idalu, setIdalu] = useState('');
  const [spaceIds, setSpaceIds] = useState<string[]>([]);
  const [error, setError] = useState('');
  const studentRole = roles.find((r) => r.code === 'STUDENT');
  const teacherRole = roles.find((r) => r.code === 'TEACHER');

  const invite = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/users', {
          body: { email, full_name: name, idalu, role_ids: roleIds, group_id: groupId || null, space_ids: spaceIds, send_invitation: true },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['users'] });
      onClose();
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    invite.mutate();
  };
  return (
    <Modal open title={t('users.invite')} onClose={onClose}>
      <form onSubmit={onSubmit} className="space-y-4">
        <Alert kind="info">{t('users.inviteExplanation')}</Alert>
        {error && <Alert>{error}</Alert>}
        <Field label={t('users.name')}>{(id) => <TextInput id={id} required minLength={2} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label={t('auth.email')}>{(id) => <TextInput id={id} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
        <RoleChecks roles={roles} value={roleIds} onChange={setRoleIds} />
        {studentRole && roleIds.includes(studentRole.id) && (
          <Field label="IDALU" hint={t('tutor.idaluHint')}>
            {(id) => <TextInput id={id} inputMode="numeric" maxLength={40} value={idalu} onChange={(e) => setIdalu(e.target.value)} />}
          </Field>
        )}
        {studentRole && roleIds.includes(studentRole.id) && (
          <Field label={t('common.group')}>
            {(id) => (
              <Select id={id} value={groupId} onChange={(e) => setGroupId(e.target.value)}>
                <option value="">{t('users.noGroup')}</option>
                {groups.map((g) => <option key={g.id} value={g.id}>{g.name} · {g.academic_year.name}</option>)}
              </Select>
            )}
          </Field>
        )}
        {teacherRole && roleIds.includes(teacherRole.id) && <SpaceChecks value={spaceIds} onChange={setSpaceIds} />}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button variant="secondary" onClick={onClose}>{t('common.cancel')}</Button>
          <Button type="submit" busy={invite.isPending} disabled={!email || name.length < 2 || roleIds.length === 0}>{t('users.sendInvitation')}</Button>
        </div>
      </form>
    </Modal>
  );
}

function EditUserModal({ userId, roles, manage, onClose }: { userId: string; roles: Schemas['RoleOut'][]; manage: boolean; onClose: () => void }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);
  const user = useQuery({
    queryKey: ['users', 'detail', userId],
    queryFn: async () => unwrap(await api.GET('/api/v1/users/{user_id}', { params: { path: { user_id: userId } } })),
  });
  const [draft, setDraft] = useState<{ name: string; email: string; idalu: string; roleIds: string[]; spaceIds: string[] } | null>(null);
  const data = user.data;
  const current = draft ?? (data ? { name: data.full_name, email: data.email, idalu: data.idalu, roleIds: data.roles.map((r) => r.id), spaceIds: data.spaces.map((s) => s.id) } : null);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['users'] });
  };
  const run = useMutation({
    mutationFn: async (action: () => Promise<unknown>) => action(),
    onSuccess: () => {
      setMessage({ kind: 'success', text: t('common.saved') });
      refresh();
    },
    onError: (err) => setMessage({ kind: 'error', text: errorMessage(t, err) }),
  });

  if (!data || !current) return <Modal open title={t('users.edit')} onClose={onClose}><Spinner /></Modal>;
  const path = { params: { path: { user_id: userId } } };
  const save = () =>
    run.mutate(async () => {
      unwrap(await api.PATCH('/api/v1/users/{user_id}', { ...path, body: { full_name: current.name, email: current.email, idalu: current.idalu } }));
      unwrap(await api.PUT('/api/v1/users/{user_id}/roles', { ...path, body: { role_ids: current.roleIds } }));
      unwrap(await api.PUT('/api/v1/users/{user_id}/spaces', { ...path, body: { space_ids: current.spaceIds } }));
      setDraft(null);
    });

  return (
    <Modal open wide title={data.full_name} onClose={onClose}>
      <div className="space-y-5">
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
        <div className="flex flex-wrap items-center gap-3 text-xs text-gray-500">
          <StatusBadge status={data.status} kind="user" />
          <span>{t('users.createdAt')}: {formatDateTime(data.created_at, i18n.language)}</span>
          <span>{t('users.activatedAt')}: {formatDateTime(data.activated_at, i18n.language)}</span>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <Field label={t('users.name')}>{(id) => <TextInput id={id} disabled={!manage} value={current.name} onChange={(e) => setDraft({ ...current, name: e.target.value })} />}</Field>
          <Field label={t('auth.email')}>{(id) => <TextInput id={id} type="email" disabled={!manage} value={current.email} onChange={(e) => setDraft({ ...current, email: e.target.value })} />}</Field>
          {data.roles.some((r) => r.name === 'STUDENT') && (
            <Field label="IDALU">{(id) => <TextInput id={id} inputMode="numeric" disabled={!manage} value={current.idalu} onChange={(e) => setDraft({ ...current, idalu: e.target.value })} />}</Field>
          )}
        </div>
        {manage && <RoleChecks roles={roles} value={current.roleIds} onChange={(ids) => setDraft({ ...current, roleIds: ids })} />}
        {manage && <SpaceChecks value={current.spaceIds} onChange={(ids) => setDraft({ ...current, spaceIds: ids })} />}
        {manage && (
          <div className="flex flex-wrap gap-2 border-t border-gray-100 pt-4">
            <Button busy={run.isPending} onClick={save} disabled={current.roleIds.length === 0}>{t('common.save')}</Button>
            {data.status === 'INVITED' && (
              <Button variant="secondary" busy={run.isPending} onClick={() => run.mutate(async () => unwrap(await api.POST('/api/v1/users/{user_id}/resend-invitation', path)))}>
                {t('users.resendInvitation')}
              </Button>
            )}
            {data.status === 'ACTIVE' && (
              <Button variant="secondary" busy={run.isPending} onClick={() => run.mutate(async () => unwrap(await api.POST('/api/v1/users/{user_id}/send-password-reset', path)))}>
                {t('users.sendReset')}
              </Button>
            )}
            {data.status !== 'DEACTIVATED' ? (
              <Button variant="danger" busy={run.isPending} onClick={() => window.confirm(t('users.confirmDeactivate', { name: data.full_name })) && run.mutate(async () => unwrap(await api.POST('/api/v1/users/{user_id}/deactivate', path)))}>
                {t('users.deactivate')}
              </Button>
            ) : (
              <Button variant="secondary" busy={run.isPending} onClick={() => run.mutate(async () => unwrap(await api.POST('/api/v1/users/{user_id}/reactivate', path)))}>
                {t('users.reactivate')}
              </Button>
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}

function ImportModal({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [csv, setCsv] = useState('');
  const [result, setResult] = useState<Schemas['ImportResultOut'] | null>(null);
  const [error, setError] = useState('');
  const run = useMutation({
    mutationFn: async (dryRun: boolean) => unwrap(await api.POST('/api/v1/users/import', { body: { csv, dry_run: dryRun, send_invitations: true } })),
    onSuccess: (data) => {
      setResult(data);
      setError('');
      if (!data.dry_run) void queryClient.invalidateQueries({ queryKey: ['users'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  const onFile = async (file: File | undefined) => {
    if (file) setCsv(await file.text());
  };
  const hasErrors = result?.rows.some((r) => r.errors.length > 0) ?? true;
  return (
    <Modal open wide title={t('users.import')} onClose={onClose}>
      <div className="space-y-4">
        <Alert kind="info">{t('users.importHelp')}</Alert>
        {error && <Alert>{error}</Alert>}
        <input type="file" accept=".csv,text/csv" aria-label={t('users.importFile')} onChange={(e) => void onFile(e.target.files?.[0])} />
        <TextArea aria-label={t('users.importText')} rows={6} value={csv} onChange={(e) => { setCsv(e.target.value); setResult(null); }} placeholder="correu;nom;rol;grup" />
        <div className="flex gap-2">
          <Button variant="secondary" busy={run.isPending} disabled={!csv} onClick={() => run.mutate(true)}>{t('users.preview')}</Button>
          <Button busy={run.isPending} disabled={!csv || !result || hasErrors || !result.dry_run} onClick={() => run.mutate(false)}>{t('users.importConfirm')}</Button>
        </div>
        {result && (
          <>
            {!result.dry_run && <Alert kind="success">{t('users.importDone', { count: result.created })}</Alert>}
            <table className="w-full text-left text-xs">
              <thead className="bg-gray-50 font-black uppercase text-gray-500">
                <tr><th className="p-2">#</th><th className="p-2">{t('auth.email')}</th><th className="p-2">{t('users.name')}</th><th className="p-2">{t('users.role')}</th><th className="p-2">{t('common.group')}</th><th className="p-2">{t('users.status')}</th></tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {result.rows.map((row) => (
                  <tr key={row.line} className={row.errors.length ? 'bg-red-50' : ''}>
                    <td className="p-2">{row.line}</td><td className="p-2">{row.email}</td><td className="p-2">{row.full_name}</td><td className="p-2">{row.role}</td><td className="p-2">{row.group}</td>
                    <td className="p-2">{row.errors.length ? row.errors.map((e) => t(`import.${e}`, { defaultValue: e })).join(', ') : t(`import.status.${row.status}`)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>
    </Modal>
  );
}
