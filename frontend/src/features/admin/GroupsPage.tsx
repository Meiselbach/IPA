import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowUpRight, Plus, Star, Trash2, UserMinus } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Initials, Modal, PageHeader, Select, Spinner, TextInput } from '../../components/ui';
import { formatDate } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';

export function GroupsPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [selectedYear, setYearId] = useState('');
  const [groupId, setGroupId] = useState<string | null>(null);
  const [creatingYear, setCreatingYear] = useState(false);
  const [promoting, setPromoting] = useState(false);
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
        eyebrow={t('nav.section.admin')}
        title={t('groups.title')}
        subtitle={t('groups.subtitle')}
        actions={<Button variant="secondary" onClick={() => setCreatingYear(true)}><Plus className="h-4 w-4" aria-hidden />{t('groups.newYear')}</Button>}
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
          <div className="flex flex-wrap items-center gap-3 p-4 text-sm sm:p-6">
            <span className="font-bold">{formatDate(year.start_date, i18n.language)} – {formatDate(year.end_date, i18n.language)}</span>
            {year.is_current ? (
              <>
                <Badge tone="green">{t('groups.current')}</Badge>
                <Button variant="brand" onClick={() => setPromoting(true)}>
                  <ArrowUpRight className="h-4 w-4" aria-hidden />
                  {t('promotion.open')}
                </Button>
              </>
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
        <div className="grid gap-6 xl:grid-cols-12">
          <Card className="xl:col-span-5">
            <CardHeader title={t('groups.groups')} />
            <div className="space-y-4 p-4 sm:p-6">
              <NewGroupForm yearId={yearId} onCreate={(name, level, tutorId) => run.mutate(async () => unwrap(await api.POST('/api/v1/groups', { body: { name, level, academic_year_id: yearId, tutor_id: tutorId || null } })))} />
              {groups.isPending ? <Spinner /> : (groups.data ?? []).length === 0 ? <EmptyState>{t('groups.noGroups')}</EmptyState> : (
                <ul className="space-y-2">
                  {groups.data?.map((g) => (
                    <li key={g.id}>
                      <button type="button" onClick={() => setGroupId(g.id)} aria-pressed={groupId === g.id} className={`flex w-full items-center justify-between rounded-2xl border p-3 text-left ${groupId === g.id ? 'border-indigo-600 bg-indigo-50' : 'border-gray-100'}`}>
                        <span>
                          <span className="block font-black">{g.name}{g.level && <span className="ml-2 text-xs font-bold text-[var(--color-brand)]">{g.level}</span>}</span>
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
      {promoting && year && <PromotionModal year={year} groups={groups.data ?? []} onClose={() => setPromoting(false)} onDone={() => { void queryClient.invalidateQueries({ queryKey: ['academic-years'] }); void queryClient.invalidateQueries({ queryKey: ['groups'] }); setYearId(''); }} />}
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

export const LEVELS = ['1r ESO', '2n ESO', '3r ESO', '4t ESO'];

function NewGroupForm({ yearId, onCreate }: { yearId: string; onCreate: (name: string, level: string, tutorId: string) => void }) {
  const { t } = useTranslation();
  const tutors = useTutors();
  const [name, setName] = useState('');
  const [level, setLevel] = useState(LEVELS[0] ?? '');
  const [tutorId, setTutorId] = useState('');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onCreate(name, level, tutorId);
    setName('');
  };
  return (
    <form onSubmit={submit} className="grid gap-2 sm:grid-cols-2" key={yearId}>
      <TextInput aria-label={t('groups.groupName')} placeholder={t('groups.groupName')} value={name} onChange={(e) => setName(e.target.value)} />
      <Select aria-label={t('groups.level')} value={level} onChange={(e) => setLevel(e.target.value)}>
        {LEVELS.map((l) => <option key={l} value={l}>{l}</option>)}
        <option value="">{t('groups.noLevel')}</option>
      </Select>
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
      <div className="space-y-5 p-4 sm:p-6">
        {error && <Alert>{error}</Alert>}
        <Field label={t('groups.level')}>
          {(id) => (
            <Select id={id} value={g.level} onChange={(e) => run.mutate(async () => unwrap(await api.PATCH('/api/v1/groups/{group_id}', { ...path, body: { level: e.target.value, clear_tutor: false } })))}>
              {LEVELS.map((l) => <option key={l} value={l}>{l}</option>)}
              {!LEVELS.includes(g.level) && <option value={g.level}>{g.level || t('groups.noLevel')}</option>}
            </Select>
          )}
        </Field>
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
                <span className="flex items-center gap-3"><Initials name={s.full_name} /><span><span className="block text-sm font-bold">{s.full_name}</span><span className="text-xs text-gray-500">{[s.email, s.idalu && `IDALU ${s.idalu}`].filter(Boolean).join(' · ')}</span></span></span>
                <Button variant="ghost" aria-label={t('groups.removeStudent', { name: s.full_name })} busy={run.isPending} onClick={() => window.confirm(t('groups.confirmRemoveStudent', { name: s.full_name })) && run.mutate(async () => unwrap(await api.DELETE('/api/v1/groups/{group_id}/students/{student_id}', { params: { path: { group_id: g.id, student_id: s.id } } })))}>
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
    <div className="space-y-4 border-t border-gray-100 p-4 sm:p-6">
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
      <form onSubmit={submit} className="grid grid-cols-2 gap-2 md:grid-cols-5">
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

function nextYearDefaults(year: Schemas['AcademicYearOut']) {
  const startYear = Number(year.end_date.slice(0, 4));
  return { name: `${startYear}-${startYear + 1}`, start: `${startYear}-09-01`, end: `${startYear + 1}-06-30` };
}

function PromotionModal({
  year,
  groups,
  onClose,
  onDone,
}: {
  year: Schemas['AcademicYearOut'];
  groups: Schemas['GroupOut'][];
  onClose: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const tutors = useTutors();
  const defaults = nextYearDefaults(year);
  const [name, setName] = useState(defaults.name);
  const [start, setStart] = useState(defaults.start);
  const [end, setEnd] = useState(defaults.end);
  const [excluded, setExcluded] = useState<string[]>([]);
  const [tutorByGroup, setTutorByGroup] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [result, setResult] = useState<Schemas['PromotionOut'] | null>(null);
  const details = useQuery({
    queryKey: ['groups', 'promotion', year.id],
    queryFn: async () =>
      Promise.all(groups.map(async (g) => unwrap(await api.GET('/api/v1/groups/{group_id}', { params: { path: { group_id: g.id } } })))),
  });
  const promote = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/academic-years/{year_id}/promote', {
          params: { path: { year_id: year.id } },
          body: {
            name,
            start_date: start,
            end_date: end,
            excluded_student_ids: excluded,
            tutor_by_group: Object.fromEntries(Object.entries(tutorByGroup).filter(([, v]) => v)),
          },
        }),
      ),
    onSuccess: (data) => {
      setResult(data);
      onDone();
    },
    onError: (e) => setError(errorMessage(t, e)),
  });
  return (
    <Modal
      open
      wide
      onClose={onClose}
      title={t('promotion.title', { year: year.name })}
      subtitle={t('promotion.subtitle')}
      footer={
        result ? (
          <Button onClick={onClose}>{t('common.close')}</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>{t('common.cancel')}</Button>
            <Button
              variant="brand"
              busy={promote.isPending}
              disabled={!name || !start || !end}
              onClick={() => window.confirm(t('promotion.confirm', { year: year.name, next: name })) && promote.mutate()}
            >
              <ArrowUpRight className="h-4 w-4" aria-hidden />
              {excluded.length ? t('promotion.submitWithExceptions', { count: excluded.length }) : t('promotion.submit')}
            </Button>
          </>
        )
      }
    >
      {error && <Alert>{error}</Alert>}
      {result ? (
        <Alert kind="success">
          {t('promotion.done', {
            promoted: result.promoted_students,
            finished: result.finished_students,
            withdrawn: result.withdrawn_students,
            year: result.academic_year.name,
          })}
        </Alert>
      ) : (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label={t('groups.yearName')}>{(id) => <TextInput id={id} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
            <Field label={t('groups.startDate')}>{(id) => <TextInput id={id} type="date" value={start} onChange={(e) => setStart(e.target.value)} />}</Field>
            <Field label={t('groups.endDate')}>{(id) => <TextInput id={id} type="date" value={end} onChange={(e) => setEnd(e.target.value)} />}</Field>
          </div>
          <Alert kind="info">{t('promotion.explain')}</Alert>
          {details.isPending ? (
            <Spinner />
          ) : (
            (details.data ?? []).map((g) => (
              <section key={g.id} className="rounded-2xl border border-gray-200 p-4">
                <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="font-black text-gray-900">
                    {g.name} <span className="text-xs font-bold text-[var(--color-brand)]">{g.level}</span>
                    {g.level.startsWith('4') && <Badge tone="gray">{t('promotion.finishes')}</Badge>}
                  </p>
                  {!g.level.startsWith('4') && (
                    <Select aria-label={t('promotion.nextTutor', { group: g.name })} value={tutorByGroup[g.id] ?? ''} onChange={(e) => setTutorByGroup({ ...tutorByGroup, [g.id]: e.target.value })} className="sm:max-w-xs">
                      <option value="">{t('promotion.sameTutor', { name: g.tutor?.full_name ?? '—' })}</option>
                      {(tutors.data?.items ?? []).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
                    </Select>
                  )}
                </div>
                <ul className="grid gap-1 sm:grid-cols-2">
                  {g.students.map((s) => (
                    <li key={s.id}>
                      <label className={`flex min-h-11 items-center gap-3 rounded-xl px-2 text-sm ${excluded.includes(s.id) ? 'bg-red-50 text-red-800' : ''}`}>
                        <input
                          type="checkbox"
                          className="h-5 w-5 accent-indigo-600"
                          checked={!excluded.includes(s.id)}
                          onChange={(e) => setExcluded(e.target.checked ? excluded.filter((id) => id !== s.id) : [...excluded, s.id])}
                        />
                        <span className="min-w-0">
                          <span className="block truncate font-bold">{s.full_name}</span>
                          {excluded.includes(s.id) && <span className="text-[11px] font-black uppercase">{t('promotion.willWithdraw')}</span>}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              </section>
            ))
          )}
        </div>
      )}
    </Modal>
  );
}
