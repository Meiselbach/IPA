import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Archive, CalendarDays, Pencil, Plus, Send, Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { AssignForm } from '../../components/AssignForm';
import { StatusBadge } from '../../components/StatusBadge';
import { Alert, Button, Card, CardHeader, EmptyState, Field, Modal, PageHeader, Select, Spinner, Tabs, TextArea, TextInput } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';
import { formatTime, weekdayName } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';

type Activity = Schemas['ActivityOut'];
type Tab = 'activities' | 'assign' | 'followUp';

export function ActivitiesPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [tab, setTab] = useState<Tab>('activities');
  const tabs: { id: Tab; label: string }[] = [{ id: 'activities', label: t('activities.tabList') }];
  if (can(P.assignmentsCreateAll)) tabs.push({ id: 'assign', label: t('activities.tabAssign') });
  if (can(P.assignmentsViewAll)) tabs.push({ id: 'followUp', label: t('activities.tabFollowUp') });
  return (
    <div>
      <PageHeader title={can(P.activitiesManageAll) ? t('activities.title') : t('activities.myTitle')} subtitle={t('activities.subtitle')} />
      {tabs.length > 1 && <Tabs tabs={tabs} value={tab} onChange={setTab} />}
      {tab === 'activities' && <ActivityList />}
      {tab === 'assign' && (
        <Card className="max-w-2xl">
          <CardHeader title={t('assign.title')} subtitle={t('assign.subtitleAdmin')} />
          <div className="p-6"><AssignForm /></div>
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

function ActivityList() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState('');
  const [editing, setEditing] = useState<Activity | 'new' | null>(null);
  const [sessionsFor, setSessionsFor] = useState<Activity | null>(null);
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);
  const activities = useQuery({
    queryKey: ['activities', status],
    queryFn: async () => unwrap(await api.GET('/api/v1/activities', { params: { query: { status: status || undefined } } })),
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
  return (
    <Card>
      <CardHeader
        title={t('activities.tabList')}
        actions={
          <>
            <Select aria-label={t('users.status')} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{t('activities.allStatuses')}</option>
              {['DRAFT', 'PUBLISHED', 'ARCHIVED'].map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}
            </Select>
            <Button onClick={() => setEditing('new')}><Plus className="h-4 w-4" aria-hidden />{t('activities.new')}</Button>
          </>
        }
      />
      <div className="p-6">
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
        {activities.isPending ? <Spinner /> : (activities.data ?? []).length === 0 ? <EmptyState>{t('activities.empty')}</EmptyState> : (
          <ul className="divide-y divide-gray-100">
            {activities.data?.map((a) => (
              <li key={a.id} className="flex flex-col gap-3 py-4 lg:flex-row lg:items-center lg:justify-between">
                <div className="min-w-0">
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <StatusBadge status={a.status} />
                    <span className="text-[10px] font-black uppercase tracking-widest" style={{ color: a.ambit.color }}>{a.ambit.name}</span>
                  </div>
                  <p className="font-black">{a.title}</p>
                  <p className="text-xs text-gray-500">
                    {a.academic_year.name} · {a.space?.name ?? t('common.pendingSpace')} · {t('activities.counts', { assignments: a.assignment_count, sessions: a.session_count })} · {a.created_by.full_name}
                  </p>
                </div>
                {a.can_manage && (
                  <div className="flex flex-wrap gap-2">
                    {a.status !== 'ARCHIVED' && <Button variant="secondary" onClick={() => setEditing(a)}><Pencil className="h-4 w-4" aria-hidden />{t('common.edit')}</Button>}
                    {a.status === 'DRAFT' && (
                      <Button variant="success" busy={run.isPending} onClick={() => run.mutate({ action: async () => unwrap(await api.POST('/api/v1/activities/{activity_id}/publish', path(a))), success: t('activities.published') })}>
                        <Send className="h-4 w-4" aria-hidden />{t('activities.publish')}
                      </Button>
                    )}
                    {a.status !== 'DRAFT' && <Button variant="secondary" onClick={() => setSessionsFor(a)}><CalendarDays className="h-4 w-4" aria-hidden />{t('activities.sessions')}</Button>}
                    {a.status !== 'ARCHIVED' && (
                      <Button variant="secondary" busy={run.isPending} onClick={() => window.confirm(t('activities.confirmArchive', { title: a.title })) && run.mutate({ action: async () => unwrap(await api.POST('/api/v1/activities/{activity_id}/archive', path(a))), success: t('activities.archived') })}>
                        <Archive className="h-4 w-4" aria-hidden />{t('activities.archive')}
                      </Button>
                    )}
                    {a.assignment_count === 0 && (
                      <Button variant="danger" busy={run.isPending} onClick={() => window.confirm(t('activities.confirmDelete', { title: a.title })) && run.mutate({ action: async () => unwrap(await api.DELETE('/api/v1/activities/{activity_id}', path(a))), success: t('common.deleted') })}>
                        <Trash2 className="h-4 w-4" aria-hidden />
                      </Button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      {editing && <ActivityEditor activity={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
      {sessionsFor && <SessionsModal activity={sessionsFor} onClose={() => setSessionsFor(null)} />}
    </Card>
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
  const effectiveYear = yearId || years.find((y) => y.is_current)?.id || years[0]?.id || '';
  const effectiveAmbit = ambitId || ambits[0]?.id || '';
  const save = useMutation({
    mutationFn: async () => {
      const body = { title, description, ambit_id: effectiveAmbit, academic_year_id: effectiveYear, space_id: spaceId || null };
      if (activity) {
        return unwrap(await api.PATCH('/api/v1/activities/{activity_id}', { params: { path: { activity_id: activity.id } }, body }));
      }
      return unwrap(await api.POST('/api/v1/activities', { body }));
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
        <Field label={t('activities.titleField')}>{(id) => <TextInput id={id} required minLength={2} maxLength={160} value={title} onChange={(e) => setTitle(e.target.value)} />}</Field>
        <Field label={t('activities.ambit')}>
          {(id) => <Select id={id} value={effectiveAmbit} onChange={(e) => setAmbitId(e.target.value)}>{ambits.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select>}
        </Field>
        <Field label={t('history.academicYear')}>
          {(id) => <Select id={id} value={effectiveYear} onChange={(e) => setYearId(e.target.value)}>{years.map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}</Select>}
        </Field>
        <Field label={t('activities.space')} hint={t('activities.spaceHint')}>
          {(id) => (
            <Select id={id} value={spaceId} onChange={(e) => setSpaceId(e.target.value)}>
              <option value="">{t('common.pendingSpace')}</option>
              {spaces.filter((s) => s.is_available).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>
          )}
        </Field>
        <Field label={t('activities.description')}>{(id) => <TextArea id={id} rows={4} maxLength={4000} value={description} onChange={(e) => setDescription(e.target.value)} />}</Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>{t('common.cancel')}</Button>
          <Button type="submit" busy={save.isPending} disabled={title.trim().length < 2 || !effectiveAmbit || !effectiveYear}>{activity ? t('common.save') : t('activities.createDraft')}</Button>
        </div>
      </form>
    </Modal>
  );
}

function SessionsModal({ activity, onClose }: { activity: Activity; onClose: () => void }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { spaces } = useReferenceData();
  const [error, setError] = useState('');
  const sessions = useQuery({
    queryKey: ['activities', activity.id, 'sessions'],
    queryFn: async () => unwrap(await api.GET('/api/v1/activities/{activity_id}/sessions', { params: { path: { activity_id: activity.id } } })),
  });
  const patch = useMutation({
    mutationFn: async ({ id, body }: { id: string; body: Schemas['SessionPatch'] }) =>
      unwrap(await api.PATCH('/api/v1/sessions/{session_id}', { params: { path: { session_id: id } }, body })),
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['activities', activity.id, 'sessions'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  return (
    <Modal open wide title={`${t('activities.sessions')} · ${activity.title}`} onClose={onClose}>
      {error && <Alert>{error}</Alert>}
      {sessions.isPending ? <Spinner /> : (
        <table className="w-full text-left text-sm">
          <thead className="text-[10px] font-black uppercase tracking-widest text-gray-500">
            <tr><th className="p-2">{t('activities.day')}</th><th className="p-2">{t('activities.slot')}</th><th className="p-2">{t('activities.space')}</th><th className="p-2">{t('activities.enrolled')}</th><th className="p-2">{t('users.status')}</th></tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {sessions.data?.map((s) => (
              <tr key={s.id}>
                <td className="p-2 font-bold">{weekdayName(s.weekday, i18n.language)}</td>
                <td className="p-2">{formatTime(s.time_slot.start_time)}–{formatTime(s.time_slot.end_time)}</td>
                <td className="p-2">
                  <Select aria-label={t('activities.space')} value={s.space?.id ?? ''} onChange={(e) => e.target.value && patch.mutate({ id: s.id, body: { space_id: e.target.value } })}>
                    {!s.space && <option value="">{t('common.pendingSpace')}</option>}
                    {spaces.map((sp) => <option key={sp.id} value={sp.id}>{sp.name}</option>)}
                  </Select>
                </td>
                <td className="p-2">{s.enrolled_count}</td>
                <td className="p-2">
                  <Button variant="secondary" busy={patch.isPending} onClick={() => patch.mutate({ id: s.id, body: { status: s.status === 'OPEN' ? 'CANCELLED' : 'OPEN' } })}>
                    {s.status === 'OPEN' ? t('activities.cancelSession') : t('activities.reopenSession')}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Modal>
  );
}

function FollowUp() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [groupId, setGroupId] = useState('');
  const [error, setError] = useState('');
  const groups = useQuery({ queryKey: ['groups'], queryFn: async () => unwrap(await api.GET('/api/v1/groups')) });
  const assignments = useQuery({
    queryKey: ['assignments', 'group', groupId],
    queryFn: async () => unwrap(await api.GET('/api/v1/assignments', { params: { query: { group_id: groupId || undefined, limit: 200 } } })),
  });
  const close = useMutation({
    mutationFn: async ({ id, completed }: { id: string; completed: boolean }) =>
      unwrap(await api.POST(completed ? '/api/v1/assignments/{assignment_id}/complete' : '/api/v1/assignments/{assignment_id}/incomplete', { params: { path: { assignment_id: id } } })),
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
            {(groups.data ?? []).map((g) => <option key={g.id} value={g.id}>{g.name} · {g.academic_year.name}</option>)}
          </Select>
        }
      />
      <div className="overflow-x-auto p-6">
        {error && <Alert>{error}</Alert>}
        {assignments.isPending ? <Spinner /> : (assignments.data?.items ?? []).length === 0 ? <EmptyState>{t('activities.noAssignments')}</EmptyState> : (
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-[10px] font-black uppercase tracking-widest text-gray-500">
              <tr><th className="p-3">{t('common.student')}</th><th className="p-3">{t('assign.activity')}</th><th className="p-3">{t('activities.timetable')}</th><th className="p-3">{t('users.status')}</th><th className="p-3">{t('common.actions')}</th></tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {assignments.data?.items.map((a) => (
                <tr key={a.id}>
                  <td className="p-3"><p className="font-bold">{a.student.full_name}</p><p className="text-xs text-gray-500">{a.student.groups.join(', ')}</p></td>
                  <td className="p-3">{a.activity.title}</td>
                  <td className="p-3 text-xs">{a.placements.map((p) => `${weekdayName(p.weekday, i18n.language, 'short')} ${formatTime(p.time_slot.start_time)} ${p.space?.name ?? ''}`).join(' | ') || t('activities.noTimetable')}</td>
                  <td className="p-3"><StatusBadge status={a.status} /></td>
                  <td className="p-3">
                    {(a.status === 'ASSIGNED' || a.status === 'IN_PROGRESS') && (
                      <div className="flex gap-2">
                        <Button variant="success" busy={close.isPending} onClick={() => close.mutate({ id: a.id, completed: true })}>{t('assignment.complete')}</Button>
                        <Button variant="secondary" busy={close.isPending} onClick={() => close.mutate({ id: a.id, completed: false })}>{t('assignment.incomplete')}</Button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Card>
  );
}
