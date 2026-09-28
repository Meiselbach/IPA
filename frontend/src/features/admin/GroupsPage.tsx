import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Star, Trash2, UserMinus } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../../api/client';
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Initials, Modal, PageHeader, Select, Spinner, TextInput } from '../../components/ui';
import { formatDate } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';

export function GroupsPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [selectedYear, setYearId] = useState('');
  const [groupId, setGroupId] = useState<string | null>(null);
  const [creatingYear, setCreatingYear] = useState(false);
  const [error, setError] = useState('');

  const years = useQuery({ queryKey: ['academic-years'], queryFn: async () => unwrap(await api.GET('/api/v1/academic-years')) });
  // Default to the current academic year until the user picks another one.
  const yearId = selectedYear || ((years.data ?? []).find((y) => y.is_current) ?? years.data?.[0])?.id || '';

  const groups = useQuery({
    queryKey: ['groups', yearId],
    queryFn: async () => unwrap(await api.GET('/api/v1/groups', { params: { query: { academic_year_id: yearId } } })),
    enabled: Boolean(yearId),
  });
  const run = useMutation({
    mutationFn: async (action: () => Promise<unknown>) => action(),
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['academic-years'] });
      void queryClient.invalidateQueries({ queryKey: ['groups'] });
      void queryClient.invalidateQueries({ queryKey: ['terms'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  const year = years.data?.find((y) => y.id === yearId);

  return (
    <div className="space-y-8">
      <PageHeader
        title={t('groups.title')}
        subtitle={t('groups.subtitle')}
        actions={<Button onClick={() => setCreatingYear(true)}><Plus className="h-4 w-4" aria-hidden />{t('groups.newYear')}</Button>}
      />
      {error && <Alert>{error}</Alert>}
      <Card>
        <CardHeader
          title={t('groups.academicYears')}
          actions={
            <Select aria-label={t('history.academicYear')} value={yearId} onChange={(e) => { setYearId(e.target.value); setGroupId(null); }}>
              {(years.data ?? []).map((y) => <option key={y.id} value={y.id}>{y.name}{y.is_current ? ` · ${t('groups.current')}` : ''}</option>)}
            </Select>
          }
        />
        {year && (
          <div className="flex flex-wrap items-center gap-3 p-6 text-sm">
            <span className="font-bold">{formatDate(year.start_date, i18n.language)} – {formatDate(year.end_date, i18n.language)}</span>
            {year.is_current ? (
              <Badge tone="green">{t('groups.current')}</Badge>
            ) : (
              <Button variant="secondary" busy={run.isPending} onClick={() => run.mutate(async () => unwrap(await api.POST('/api/v1/academic-years/{year_id}/make-current', { params: { path: { year_id: year.id } } })))}>
                <Star className="h-4 w-4" aria-hidden />
                {t('groups.makeCurrent')}
              </Button>
            )}
          </div>
        )}
        {year && <Terms yearId={year.id} />}
      </Card>
      {yearId && (
        <div className="grid gap-8 xl:grid-cols-12">
          <Card className="xl:col-span-5">
            <CardHeader title={t('groups.groups')} />
            <div className="space-y-4 p-6">
              <NewGroupForm yearId={yearId} onCreate={(name, tutorId) => run.mutate(async () => unwrap(await api.POST('/api/v1/groups', { body: { name, academic_year_id: yearId, tutor_id: tutorId || null } })))} />
              {groups.isPending ? <Spinner /> : (groups.data ?? []).length === 0 ? <EmptyState>{t('groups.noGroups')}</EmptyState> : (
                <ul className="space-y-2">
                  {groups.data?.map((g) => (
                    <li key={g.id}>
                      <button type="button" onClick={() => setGroupId(g.id)} aria-pressed={groupId === g.id} className={`flex w-full items-center justify-between rounded-2xl border p-3 text-left ${groupId === g.id ? 'border-indigo-600 bg-indigo-50' : 'border-gray-100'}`}>
                        <span>
                          <span className="block font-black">{g.name}</span>
                          <span className="text-xs text-gray-500">{t('groups.tutor')}: {g.tutor?.full_name ?? '—'}</span>
                        </span>
                        <Badge>{t('groups.studentCount', { count: g.student_count })}</Badge>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </Card>
          <Card className="xl:col-span-7">{groupId ? <GroupDetail groupId={groupId} onDeleted={() => setGroupId(null)} /> : <div className="p-6"><EmptyState>{t('groups.selectGroup')}</EmptyState></div>}</Card>
        </div>
      )}
      {creatingYear && <NewYearModal onClose={() => setCreatingYear(false)} onCreate={(body) => run.mutate(async () => { unwrap(await api.POST('/api/v1/academic-years', { body })); setCreatingYear(false); })} />}
    </div>
  );
}

function useTutors() {
  return useQuery({
    queryKey: ['users', 'tutors'],
    queryFn: async () => unwrap(await api.GET('/api/v1/users', { params: { query: { role: 'TUTOR', limit: 200 } } })),
  });
}

function NewGroupForm({ yearId, onCreate }: { yearId: string; onCreate: (name: string, tutorId: string) => void }) {
  const { t } = useTranslation();
  const tutors = useTutors();
  const [name, setName] = useState('');
  const [tutorId, setTutorId] = useState('');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onCreate(name, tutorId);
    setName('');
  };
  return (
    <form onSubmit={submit} className="grid gap-2 md:grid-cols-[1fr_1fr_auto]" key={yearId}>
      <TextInput aria-label={t('groups.groupName')} placeholder={t('groups.groupName')} value={name} onChange={(e) => setName(e.target.value)} />
      <Select aria-label={t('groups.tutor')} value={tutorId} onChange={(e) => setTutorId(e.target.value)}>
        <option value="">{t('groups.noTutor')}</option>
        {(tutors.data?.items ?? []).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
      </Select>
      <Button type="submit" disabled={!name.trim()}>{t('common.add')}</Button>
    </form>
  );
}

function GroupDetail({ groupId, onDeleted }: { groupId: string; onDeleted: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const tutors = useTutors();
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const group = useQuery({
    queryKey: ['groups', 'detail', groupId],
    queryFn: async () => unwrap(await api.GET('/api/v1/groups/{group_id}', { params: { path: { group_id: groupId } } })),
  });
  const candidates = useQuery({
    queryKey: ['students', 'candidates', search],
    queryFn: async () => unwrap(await api.GET('/api/v1/students', { params: { query: { search: search || undefined, limit: 20 } } })),
    enabled: search.trim().length >= 2,
  });
  const run = useMutation({
    mutationFn: async (action: () => Promise<unknown>) => action(),
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['groups'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  if (group.isPending) return <Spinner />;
  if (group.isError) return <div className="p-6"><Alert>{errorMessage(t, group.error)}</Alert></div>;
  const g = group.data;
  const path = { params: { path: { group_id: g.id } } };
  const members = new Set(g.students.map((s) => s.id));
  return (
    <>
      <CardHeader
        title={g.name}
        subtitle={g.academic_year.name}
        actions={
          <Button variant="danger" busy={run.isPending} onClick={() => window.confirm(t('groups.confirmDelete', { name: g.name })) && run.mutate(async () => { unwrap(await api.DELETE('/api/v1/groups/{group_id}', path)); onDeleted(); })}>
            <Trash2 className="h-4 w-4" aria-hidden />
            {t('common.delete')}
          </Button>
        }
      />
      <div className="space-y-5 p-6">
        {error && <Alert>{error}</Alert>}
        <Field label={t('groups.tutor')}>
          {(id) => (
            <Select id={id} value={g.tutor?.id ?? ''} onChange={(e) => run.mutate(async () => unwrap(await api.PATCH('/api/v1/groups/{group_id}', { ...path, body: e.target.value ? { tutor_id: e.target.value, clear_tutor: false } : { clear_tutor: true } })))}>
              <option value="">{t('groups.noTutor')}</option>
              {(tutors.data?.items ?? []).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
            </Select>
          )}
        </Field>
        <Field label={t('groups.addStudents')} hint={t('groups.addStudentsHint')}>
          {(id) => <TextInput id={id} value={search} onChange={(e) => setSearch(e.target.value)} />}
        </Field>
        {search.trim().length >= 2 && (
          <ul className="space-y-1">
            {(candidates.data?.items ?? []).filter((s) => !members.has(s.id)).map((s) => (
              <li key={s.id} className="flex items-center justify-between rounded-xl bg-gray-50 p-2 text-sm">
                <span>{s.full_name} <span className="text-xs text-gray-500">{s.groups.map((x) => x.name).join(', ')}</span></span>
                <Button variant="secondary" busy={run.isPending} onClick={() => run.mutate(async () => unwrap(await api.POST('/api/v1/groups/{group_id}/students', { ...path, body: { student_ids: [s.id] } })))}>
                  {t('common.add')}
                </Button>
              </li>
            ))}
          </ul>
        )}
        <h3 className="font-black">{t('groups.members', { count: g.students.length })}</h3>
        {g.students.length === 0 ? <EmptyState>{t('groups.noMembers')}</EmptyState> : (
          <ul className="divide-y divide-gray-100">
            {g.students.map((s) => (
              <li key={s.id} className="flex items-center justify-between py-2">
                <span className="flex items-center gap-3"><Initials name={s.full_name} /><span><span className="block text-sm font-bold">{s.full_name}</span><span className="text-xs text-gray-500">{s.email}</span></span></span>
                <Button variant="ghost" aria-label={t('groups.removeStudent', { name: s.full_name })} busy={run.isPending} onClick={() => run.mutate(async () => unwrap(await api.DELETE('/api/v1/groups/{group_id}/students/{student_id}', { params: { path: { group_id: g.id, student_id: s.id } } })))}>
                  <UserMinus className="h-4 w-4" aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}

function Terms({ yearId }: { yearId: string }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ name: '', ordinal: 1, start: '', end: '' });
  const [error, setError] = useState('');
  const terms = useQuery({
    queryKey: ['terms', yearId],
    queryFn: async () => unwrap(await api.GET('/api/v1/academic-years/{year_id}/terms', { params: { path: { year_id: yearId } } })),
  });
  const run = useMutation({
    mutationFn: async (action: () => Promise<unknown>) => action(),
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['terms'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run.mutate(async () => {
      unwrap(await api.POST('/api/v1/academic-years/{year_id}/terms', { params: { path: { year_id: yearId } }, body: { name: form.name, ordinal: form.ordinal, start_date: form.start, end_date: form.end } }));
      setForm({ name: '', ordinal: form.ordinal + 1, start: '', end: '' });
    });
  };
  return (
    <div className="space-y-4 border-t border-gray-100 p-6">
      <h3 className="font-black">{t('groups.terms')}</h3>
      {error && <Alert>{error}</Alert>}
      <ul className="flex flex-wrap gap-2">
        {(terms.data ?? []).map((term) => (
          <li key={term.id} className="flex items-center gap-2 rounded-xl bg-gray-50 px-3 py-2 text-sm">
            <span className="font-bold">{term.name}</span>
            <span className="text-xs text-gray-500">{formatDate(term.start_date, i18n.language)} – {formatDate(term.end_date, i18n.language)}</span>
            <button type="button" aria-label={t('common.delete')} className="text-red-500" onClick={() => run.mutate(async () => unwrap(await api.DELETE('/api/v1/terms/{term_id}', { params: { path: { term_id: term.id } } })))}>
              <Trash2 className="h-3.5 w-3.5" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="grid gap-2 md:grid-cols-5">
        <TextInput aria-label={t('groups.termName')} placeholder={t('groups.termName')} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <TextInput aria-label={t('groups.termOrdinal')} type="number" min={1} max={12} value={form.ordinal} onChange={(e) => setForm({ ...form, ordinal: Number(e.target.value) })} />
        <TextInput aria-label={t('groups.startDate')} type="date" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} />
        <TextInput aria-label={t('groups.endDate')} type="date" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} />
        <Button type="submit" disabled={!form.name || !form.start || !form.end}>{t('groups.addTerm')}</Button>
      </form>
    </div>
  );
}

function NewYearModal({ onClose, onCreate }: { onClose: () => void; onCreate: (body: { name: string; start_date: string; end_date: string; is_current: boolean }) => void }) {
  const { t } = useTranslation();
  const [name, setName] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [current, setCurrent] = useState(false);
  return (
    <Modal open title={t('groups.newYear')} onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); onCreate({ name, start_date: start, end_date: end, is_current: current }); }}>
        <Field label={t('groups.yearName')}>{(id) => <TextInput id={id} placeholder="2026-2027" value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('groups.startDate')}>{(id) => <TextInput id={id} type="date" value={start} onChange={(e) => setStart(e.target.value)} />}</Field>
          <Field label={t('groups.endDate')}>{(id) => <TextInput id={id} type="date" value={end} onChange={(e) => setEnd(e.target.value)} />}</Field>
        </div>
        <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" checked={current} onChange={(e) => setCurrent(e.target.checked)} />{t('groups.markCurrent')}</label>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>{t('common.cancel')}</Button>
          <Button type="submit" disabled={!name || !start || !end}>{t('common.create')}</Button>
        </div>
      </form>
    </Modal>
  );
}
