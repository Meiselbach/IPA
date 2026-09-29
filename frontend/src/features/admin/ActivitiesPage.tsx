import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Pencil, Play, Plus, Send, Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { AssignForm } from '../../components/AssignForm';
import { ACTIVITY_STATUSES, StatusBadge } from '../../components/StatusBadge';
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Modal, PageHeader, Select, Spinner, Tabs, TextArea, TextInput } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';
import { errorMessage } from '../../lib/errors';

type Activity = Schemas['ActivityOut'];
type Tab = 'activities' | 'assign' | 'followUp';

export function ActivitiesPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [tab, setTab] = useState<Tab>('activities');
  const tabs: { id: Tab; label: string }[] = [{ id: 'activities', label: t('activities.tabList') }];
  if (can(P.assignmentsCreateAll)) tabs.push({ id: 'assign', label: t('activities.tabAssign') });
  if (can(P.assignmentsViewAll) && can(P.assignmentsCloseAll)) tabs.push({ id: 'followUp', label: t('activities.tabFollowUp') });
  return (
    <div>
      <PageHeader
        eyebrow={can(P.activitiesManageAll) ? t('nav.section.admin') : t('teacher.portal')}
        title={can(P.activitiesManageAll) ? t('activities.title') : t('activities.myTitle')}
        subtitle={t('activities.subtitle')}
      />
      {tabs.length > 1 && <Tabs tabs={tabs} value={tab} onChange={setTab} />}
      {tab === 'activities' && <ActivityList />}
      {tab === 'assign' && (
        <Card className="max-w-2xl">
          <CardHeader title={t('assign.title')} subtitle={t('assign.subtitleAdmin')} />
          <div className="p-4 sm:p-6">
            <AssignForm />
          </div>
        </Card>
      )}
      {tab === 'followUp' && <FollowUp />}
    </div>
  );
}

function useReferenceData() {
  const years = useQuery({ queryKey: ['academic-years'], queryFn: async () => unwrap(await api.GET('/api/v1/academic-years')) });
  const ambits = useQuery({ queryKey: ['ambits'], queryFn: async () => unwrap(await api.GET('/api/v1/school/ambits')) });
  const spaces = useQuery({ queryKey: ['spaces'], queryFn: async () => unwrap(await api.GET('/api/v1/spaces')) });
  return { years: years.data ?? [], ambits: (ambits.data ?? []).filter((a) => a.is_active), spaces: spaces.data ?? [] };
}

const NEXT: Record<string, { status: 'PROPOSED' | 'IN_PROGRESS' | 'COMPLETED'; label: string; icon: typeof Send } | undefined> = {
  DRAFT: { status: 'PROPOSED', label: 'activities.present', icon: Send },
  PROPOSED: { status: 'IN_PROGRESS', label: 'activities.start', icon: Play },
  IN_PROGRESS: { status: 'COMPLETED', label: 'activities.finish', icon: CheckCircle2 },
};

function ActivityList() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const { years } = useReferenceData();
  const [status, setStatus] = useState('');
  const [yearId, setYearId] = useState('');
  const [editing, setEditing] = useState<Activity | 'new' | null>(null);
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);
  const year = yearId || years.find((y) => y.is_current)?.id || '';
  const activities = useQuery({
    queryKey: ['activities', status, year],
    enabled: Boolean(year),
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/activities', {
          params: { query: { status: status || undefined, academic_year_id: year, mine: !can(P.activitiesManageAll) } },
        }),
      ),
  });
  const run = useMutation({
    mutationFn: async ({ action, success }: { action: () => Promise<unknown>; success: string }) => {
      await action();
      return success;
    },
    onSuccess: (success) => {
      setMessage({ kind: 'success', text: success });
      void queryClient.invalidateQueries({ queryKey: ['activities'] });
    },
    onError: (err) => setMessage({ kind: 'error', text: errorMessage(t, err) }),
  });
  const path = (a: Activity) => ({ params: { path: { activity_id: a.id } } });
  const items = activities.data ?? [];
  const regular = items.filter((a) => !a.is_a_la_carta);
  const aLaCarta = items.filter((a) => a.is_a_la_carta);

  const row = (a: Activity) => {
    const next = NEXT[a.status];
    const allowed = next && a.can_manage && !a.is_a_la_carta && (next.status !== 'IN_PROGRESS' || a.can_start);
    return (
      <li key={a.id} className="flex flex-col gap-3 p-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <StatusBadge status={a.status} kind="activity" />
            {a.is_a_la_carta && <Badge tone="brand">{t('activities.aLaCarta')}</Badge>}
            <span className="flex items-center gap-1.5 text-[10px] font-black uppercase tracking-widest" style={{ color: a.ambit.color }}>
              {a.ambit.name}
            </span>
          </div>
          <p className="font-black text-gray-900">{a.title}</p>
          <p className="text-xs text-gray-500">
            {a.is_a_la_carta ? t('activities.aLaCartaHint') : (a.space?.name ?? t('common.pendingSpace'))} ·{' '}
            {t('activities.assignedCount', { count: a.assignment_count })}
            {!a.is_a_la_carta && ` · ${a.created_by.full_name}`}
          </p>
        </div>
        {a.can_manage && (
          <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
            {allowed && next && (
              <Button
                variant={next.status === 'COMPLETED' ? 'secondary' : 'brand'}
                size="sm"
                busy={run.isPending}
                onClick={() =>
                  (next.status !== 'COMPLETED' || window.confirm(t('activities.confirmFinish', { title: a.title }))) &&
                  run.mutate({
                    action: async () =>
                      unwrap(await api.POST('/api/v1/activities/{activity_id}/status', { ...path(a), body: { status: next.status } })),
                    success: t(`activities.moved.${next.status}`),
                  })
                }
              >
                <next.icon className="h-4 w-4" aria-hidden />
                {t(next.label)}
              </Button>
            )}
            {a.status === 'PROPOSED' && !a.can_start && !a.is_a_la_carta && (
              <p className="col-span-2 self-center text-xs font-semibold text-gray-500">{t('activities.teacherStarts')}</p>
            )}
            {a.status !== 'COMPLETED' && (
              <Button variant="secondary" size="sm" onClick={() => setEditing(a)}>
                <Pencil className="h-4 w-4" aria-hidden />
                {t('common.edit')}
              </Button>
            )}
            {a.assignment_count === 0 && !a.is_a_la_carta && (
              <Button
                variant="ghost"
                size="sm"
                className="!text-red-700"
                busy={run.isPending}
                aria-label={`${t('common.delete')}: ${a.title}`}
                onClick={() =>
                  window.confirm(t('activities.confirmDelete', { title: a.title })) &&
                  run.mutate({ action: async () => unwrap(await api.DELETE('/api/v1/activities/{activity_id}', path(a))), success: t('common.deleted') })
                }
              >
                <Trash2 className="h-4 w-4" aria-hidden />
              </Button>
            )}
          </div>
        )}
      </li>
    );
  };

  return (
    <>
      {message && <Alert kind={message.kind}>{message.text}</Alert>}
      <Card>
        <CardHeader
          title={t('activities.tabList')}
          actions={
            <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto">
              <Select aria-label={t('history.academicYear')} value={year} onChange={(e) => setYearId(e.target.value)}>
                {years.map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name}
                  </option>
                ))}
              </Select>
              <Select aria-label={t('users.status')} value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="">{t('activities.allStatuses')}</option>
                {ACTIVITY_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {t(`status.activity.${s}`)}
                  </option>
                ))}
              </Select>
              <Button className="col-span-2" onClick={() => setEditing('new')}>
                <Plus className="h-4 w-4" aria-hidden />
                {t('activities.new')}
              </Button>
            </div>
          }
        />
        {activities.isPending ? (
          <Spinner />
        ) : regular.length === 0 ? (
          <div className="p-4 sm:p-6">
            <EmptyState>{t('activities.empty')}</EmptyState>
          </div>
        ) : (
          <ul className="divide-y divide-gray-100">{regular.map(row)}</ul>
        )}
      </Card>
      {aLaCarta.length > 0 && (
        <Card className="mt-6">
          <CardHeader title={t('activities.aLaCartaTitle')} subtitle={t('activities.aLaCartaSubtitle')} />
          <ul className="divide-y divide-gray-100">{aLaCarta.map(row)}</ul>
        </Card>
      )}
      {editing && <ActivityEditor activity={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function ActivityEditor({ activity, onClose }: { activity: Activity | null; onClose: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { years, ambits, spaces } = useReferenceData();
  const [title, setTitle] = useState(activity?.title ?? '');
  const [description, setDescription] = useState(activity?.description ?? '');
  const [ambitId, setAmbitId] = useState(activity?.ambit.id ?? '');
  const [yearId, setYearId] = useState(activity?.academic_year.id ?? '');
  const [spaceId, setSpaceId] = useState(activity?.space?.id ?? '');
  const [error, setError] = useState('');
  const fixed = activity?.is_a_la_carta ?? false;
  const effectiveYear = yearId || years.find((y) => y.is_current)?.id || years[0]?.id || '';
  const effectiveAmbit = ambitId || ambits[0]?.id || '';
  const save = useMutation({
    mutationFn: async () => {
      const body = fixed
        ? { description }
        : { title, description, ambit_id: effectiveAmbit, academic_year_id: effectiveYear, space_id: spaceId || null };
      if (activity) {
        return unwrap(await api.PATCH('/api/v1/activities/{activity_id}', { params: { path: { activity_id: activity.id } }, body }));
      }
      return unwrap(
        await api.POST('/api/v1/activities', {
          body: { title, description, ambit_id: effectiveAmbit, academic_year_id: effectiveYear, space_id: spaceId || null },
        }),
      );
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['activities'] });
      onClose();
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <Modal open title={activity ? t('activities.edit') : t('activities.new')} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert>{error}</Alert>}
        {fixed && <Alert kind="info">{t('activities.aLaCartaFixed')}</Alert>}
        <Field label={t('activities.titleField')}>
          {(id) => (
            <TextInput id={id} required minLength={2} maxLength={160} value={title} disabled={fixed} onChange={(e) => setTitle(e.target.value)} />
          )}
        </Field>
        <Field label={t('activities.ambit')}>
          {(id) => (
            <Select id={id} value={effectiveAmbit} disabled={fixed} onChange={(e) => setAmbitId(e.target.value)}>
              {ambits.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label={t('history.academicYear')}>
          {(id) => (
            <Select id={id} value={effectiveYear} disabled={fixed} onChange={(e) => setYearId(e.target.value)}>
              {years.map((y) => (
                <option key={y.id} value={y.id}>
                  {y.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
        {!fixed && (
          <Field label={t('activities.space')} hint={t('activities.spaceHint')}>
            {(id) => (
              <Select id={id} value={spaceId} onChange={(e) => setSpaceId(e.target.value)}>
                <option value="">{t('common.pendingSpace')}</option>
                {spaces
                  .filter((s) => s.is_available)
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
              </Select>
            )}
          </Field>
        )}
        <Field label={t('activities.description')}>
          {(id) => <TextArea id={id} rows={4} maxLength={4000} value={description} onChange={(e) => setDescription(e.target.value)} />}
        </Field>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" busy={save.isPending} disabled={title.trim().length < 2 || !effectiveAmbit || !effectiveYear}>
            {activity ? t('common.save') : t('activities.createDraft')}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function FollowUp() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [groupId, setGroupId] = useState('');
  const [error, setError] = useState('');
  const groups = useQuery({ queryKey: ['groups'], queryFn: async () => unwrap(await api.GET('/api/v1/groups')) });
  const assignments = useQuery({
    queryKey: ['assignments', 'group', groupId],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/assignments', {
          params: { query: { group_id: groupId || undefined, status: 'IN_PROGRESS', limit: 200 } },
        }),
      ),
  });
  const close = useMutation({
    mutationFn: async ({ id, completed }: { id: string; completed: boolean }) =>
      unwrap(
        await api.POST(completed ? '/api/v1/assignments/{assignment_id}/complete' : '/api/v1/assignments/{assignment_id}/incomplete', {
          params: { path: { assignment_id: id } },
        }),
      ),
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['assignments'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  return (
    <Card>
      <CardHeader
        title={t('activities.tabFollowUp')}
        subtitle={t('activities.followUpSubtitle')}
        actions={
          <Select aria-label={t('common.group')} value={groupId} onChange={(e) => setGroupId(e.target.value)}>
            <option value="">{t('common.allGroups')}</option>
            {(groups.data ?? []).map((g) => (
              <option key={g.id} value={g.id}>
                {g.name} · {g.academic_year.name}
              </option>
            ))}
          </Select>
        }
      />
      {error && (
        <div className="px-4 pt-4 sm:px-6">
          <Alert>{error}</Alert>
        </div>
      )}
      {assignments.isPending ? (
        <Spinner />
      ) : (assignments.data?.items ?? []).length === 0 ? (
        <div className="p-4 sm:p-6">
          <EmptyState>{t('activities.noAssignments')}</EmptyState>
        </div>
      ) : (
        <ul className="divide-y divide-gray-100">
          {assignments.data?.items.map((a) => (
            <li key={a.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:px-6">
              <div className="min-w-0 flex-1">
                <p className="font-black text-gray-900">{a.student.full_name}</p>
                <p className="text-xs text-gray-500">{a.student.groups.join(', ')}</p>
                <p className="mt-1 text-sm font-semibold text-gray-700">
                  {a.activity.title} · {t('record.sessionsHours', { count: a.class_count, hours: (a.minutes / 60).toFixed(1) })}
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2 sm:flex">
                <Button variant="soft" size="sm" busy={close.isPending} onClick={() => close.mutate({ id: a.id, completed: true })}>
                  {t('teacher.finish')}
                </Button>
                <Button variant="secondary" size="sm" busy={close.isPending} onClick={() => close.mutate({ id: a.id, completed: false })}>
                  {t('teacher.close')}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
