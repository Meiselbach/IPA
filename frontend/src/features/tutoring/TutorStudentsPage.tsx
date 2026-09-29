import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FileText, MapPin, Pencil, Search } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { StatusBadge } from '../../components/StatusBadge';
import { StudentRecord } from '../../components/StudentRecord';
import { Alert, Badge, Button, Card, EmptyState, Field, Initials, Modal, PageHeader, Select, Spinner, TextInput } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';
import { errorMessage } from '../../lib/errors';

type Student = Schemas['StudentOut'];

/** Tutoring: every student of the school; tools for the tutor's own group. */
export function TutorStudentsPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('own');
  const [record, setRecord] = useState<Student | null>(null);
  const [rooms, setRooms] = useState<Student | null>(null);
  const [editing, setEditing] = useState<Student | null>(null);
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);

  const years = useQuery({ queryKey: ['academic-years'], queryFn: async () => unwrap(await api.GET('/api/v1/academic-years')) });
  const currentYear = years.data?.find((y) => y.is_current);
  const groups = useQuery({
    queryKey: ['groups', currentYear?.id],
    enabled: Boolean(currentYear),
    queryFn: async () => unwrap(await api.GET('/api/v1/groups', { params: { query: { academic_year_id: currentYear?.id } } })),
  });
  const students = useQuery({
    queryKey: ['students', 'tutoring', filter, search, currentYear?.id],
    enabled: Boolean(currentYear),
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/students', {
          params: {
            query: {
              limit: 200,
              search: search || undefined,
              academic_year_id: currentYear?.id,
              tutees_only: filter === 'own',
              group_id: filter !== 'own' && filter !== 'all' ? filter : undefined,
            },
          },
        }),
      ),
  });
  const items = useMemo(
    () => [...(students.data?.items ?? [])].sort((a, b) => Number(b.is_tutee) - Number(a.is_tutee)),
    [students.data],
  );

  return (
    <div>
      <PageHeader eyebrow={t('tutor.portal')} title={t('tutor.studentsTitle')} subtitle={t('tutor.studentsSubtitle')} />
      {message && <Alert kind={message.kind}>{message.text}</Alert>}
      <Card>
        <div className="grid gap-3 border-b border-gray-100 p-4 sm:p-5 md:grid-cols-[1fr_240px]">
          <label className="relative block">
            <span className="sr-only">{t('common.search')}</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" aria-hidden />
            <TextInput value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t('tutor.searchPlaceholder')} className="pl-9" />
          </label>
          <Select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label={t('tutor.filter')}>
            <option value="own">{t('tutor.myGroup')}</option>
            <option value="all">{t('tutor.allGroups')}</option>
            {(groups.data ?? []).map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
                {g.tutor ? ` · ${g.tutor.full_name}` : ''}
              </option>
            ))}
          </Select>
        </div>
        {students.isPending ? (
          <Spinner />
        ) : (
          <ul className="divide-y divide-gray-100">
            {items.map((s) => {
              const group = s.groups[0];
              return (
                <li key={s.id} className={`flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:px-5 ${s.is_tutee ? 'bg-indigo-50/40' : ''}`}>
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <Initials name={s.full_name} tone={s.is_tutee ? 'indigo' : 'gray'} />
                    <div className="min-w-0">
                      <p className="flex flex-wrap items-center gap-2 font-black text-gray-900">
                        <span className="truncate">{s.full_name}</span>
                        {s.is_tutee ? (
                          <Badge tone="indigo">{t('tutor.ownGroup')}</Badge>
                        ) : (
                          <Badge>{t('tutor.otherTutor')}</Badge>
                        )}
                        {s.status === 'DEACTIVATED' && <StatusBadge status={s.status} kind="user" />}
                      </p>
                      <p className="truncate text-xs font-semibold text-gray-500">
                        {[group?.name, group?.tutor?.full_name, s.idalu && `IDALU ${s.idalu}`].filter(Boolean).join(' · ') || '—'}
                      </p>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2 sm:flex">
                    {s.is_tutee && can(P.recordsGroup, P.recordsAll) && (
                      <Button variant="soft" size="sm" onClick={() => setRecord(s)}>
                        <FileText className="h-4 w-4" aria-hidden />
                        {t('tutor.record')}
                      </Button>
                    )}
                    {s.is_tutee && can(P.spaceAccessGroup, P.spaceAccessAll) && (
                      <Button variant="secondary" size="sm" onClick={() => setRooms(s)}>
                        <MapPin className="h-4 w-4" aria-hidden />
                        {t('tutor.assignRoom')}
                      </Button>
                    )}
                    {can(P.studentsEdit) && (
                      <Button variant="ghost" size="sm" onClick={() => setEditing(s)} aria-label={`${t('tutor.edit')}: ${s.full_name}`}>
                        <Pencil className="h-4 w-4" aria-hidden />
                        {t('tutor.edit')}
                      </Button>
                    )}
                  </div>
                </li>
              );
            })}
            {items.length === 0 && (
              <li className="p-4 sm:p-6">
                <EmptyState>{t('tutor.noStudents')}</EmptyState>
              </li>
            )}
          </ul>
        )}
      </Card>

      <Modal open={record !== null} onClose={() => setRecord(null)} wide title={record?.full_name ?? ''} subtitle={t('record.title')}>
        {record && <StudentRecord studentId={record.id} compact />}
      </Modal>
      <RoomsDialog student={rooms} onClose={() => setRooms(null)} onSaved={(text) => setMessage({ kind: 'success', text })} />
      <EditStudentDialog
        student={editing}
        groups={groups.data ?? []}
        onClose={() => setEditing(null)}
        onSaved={(text) => setMessage({ kind: 'success', text })}
      />
    </div>
  );
}

function RoomsDialog({ student, onClose, onSaved }: { student: Student | null; onClose: () => void; onSaved: (text: string) => void }) {
  const { t } = useTranslation();
  const access = useQuery({
    queryKey: ['space-access', student?.id],
    enabled: Boolean(student),
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/space-access/{student_id}', { params: { path: { student_id: student?.id ?? '' } } })),
  });
  return (
    <Modal open={student !== null} onClose={onClose} title={t('tutor.assignRoom')} subtitle={student?.full_name}>
      {!student || access.isPending ? (
        <Spinner />
      ) : access.isError ? (
        <Alert>{errorMessage(t, access.error)}</Alert>
      ) : (
        <RoomsForm key={student.id} student={student} initial={access.data.spaces.map((s) => s.id)} onClose={onClose} onSaved={onSaved} />
      )}
    </Modal>
  );
}

function RoomsForm({
  student,
  initial,
  onClose,
  onSaved,
}: {
  student: Student;
  initial: string[];
  onClose: () => void;
  onSaved: (text: string) => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<string[]>(initial);
  const [error, setError] = useState('');
  const spaces = useQuery({ queryKey: ['spaces'], queryFn: async () => unwrap(await api.GET('/api/v1/spaces')) });
  const save = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.PUT('/api/v1/space-access/{student_id}', {
          params: { path: { student_id: student.id } },
          body: { space_ids: selected },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['space-access'] });
      onSaved(t('tutor.roomsSaved', { name: student.full_name }));
      onClose();
    },
    onError: (e) => setError(errorMessage(t, e)),
  });
  const rooms = (spaces.data ?? []).filter((s) => s.is_available);
  return (
    <div className="space-y-4">
      {error && <Alert>{error}</Alert>}
      <p className="text-sm text-gray-600">{t('tutor.assignRoomHint')}</p>
      <fieldset className="grid gap-2 sm:grid-cols-2">
        <legend className="sr-only">{t('tutor.assignRoom')}</legend>
        {rooms.map((space) => (
          <label
            key={space.id}
            className={`flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border px-3 py-2 text-sm font-bold ${
              selected.includes(space.id) ? 'border-indigo-300 bg-indigo-50 text-indigo-900' : 'border-gray-200'
            }`}
          >
            <input
              type="checkbox"
              className="h-5 w-5 accent-indigo-600"
              checked={selected.includes(space.id)}
              onChange={(e) => setSelected(e.target.checked ? [...selected, space.id] : selected.filter((id) => id !== space.id))}
            />
            <span className="min-w-0">
              <span className="block truncate">{space.name}</span>
              <span className="block text-xs font-semibold text-gray-500">{t('tutor.places', { count: space.capacity })}</span>
            </span>
          </label>
        ))}
      </fieldset>
      {selected.length === 0 && <p className="text-xs font-semibold text-gray-500">{t('tutor.noRestriction')}</p>}
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button variant="secondary" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button busy={save.isPending} onClick={() => save.mutate()}>
          {t('common.save')}
        </Button>
      </div>
    </div>
  );
}

function EditStudentDialog({
  student,
  groups,
  onClose,
  onSaved,
}: {
  student: Student | null;
  groups: Schemas['GroupOut'][];
  onClose: () => void;
  onSaved: (text: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <Modal open={student !== null} onClose={onClose} title={t('tutor.editStudent')} subtitle={student?.full_name}>
      {student && <EditStudentForm key={student.id} student={student} groups={groups} onClose={onClose} onSaved={onSaved} />}
    </Modal>
  );
}

function EditStudentForm({
  student,
  groups,
  onClose,
  onSaved,
}: {
  student: Student;
  groups: Schemas['GroupOut'][];
  onClose: () => void;
  onSaved: (text: string) => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    full_name: student.full_name,
    idalu: student.idalu,
    active: student.status !== 'DEACTIVATED',
    group: student.groups[0]?.id ?? '',
  });
  const [error, setError] = useState('');
  const save = useMutation({
    mutationFn: async () => {
      unwrap(
        await api.PATCH('/api/v1/students/{student_id}', {
          params: { path: { student_id: student.id } },
          body: { full_name: form.full_name, idalu: form.idalu, active: form.active },
        }),
      );
      if (form.group && form.group !== (student.groups[0]?.id ?? '')) {
        unwrap(
          await api.POST('/api/v1/groups/{group_id}/students', {
            params: { path: { group_id: form.group } },
            body: { student_ids: [student.id] },
          }),
        );
      }
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['students'] });
      onSaved(t('tutor.studentSaved'));
      onClose();
    },
    onError: (e) => setError(errorMessage(t, e)),
  });
  return (
    <div className="space-y-4">
      {error && <Alert>{error}</Alert>}
      <Field label={t('users.fullName')}>
        {(id) => <TextInput id={id} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />}
      </Field>
      <Field label="IDALU" hint={t('tutor.idaluHint')}>
        {(id) => <TextInput id={id} value={form.idalu} inputMode="numeric" onChange={(e) => setForm({ ...form, idalu: e.target.value })} />}
      </Field>
      <Field label={t('users.group')}>
        {(id) => (
          <Select id={id} value={form.group} onChange={(e) => setForm({ ...form, group: e.target.value })}>
            <option value="">—</option>
            {groups.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <label className="flex min-h-11 items-center gap-3 rounded-xl border border-gray-200 px-3 text-sm font-bold">
        <input type="checkbox" className="h-5 w-5 accent-indigo-600" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} />
        {t('tutor.activeStudent')}
      </label>
      {!form.active && <Alert kind="info">{t('tutor.withdrawHint')}</Alert>}
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button variant="secondary" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button busy={save.isPending} onClick={() => save.mutate()}>
          {t('common.save')}
        </Button>
      </div>
    </div>
  );
}
