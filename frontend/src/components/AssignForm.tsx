import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Send } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../api/client';
import { P, useAuth } from '../lib/auth';
import { errorMessage } from '../lib/errors';
import { Alert, Button, Field, Select, TextArea } from './ui';

/** Assign a published activity to a student (tutor: own group; admin: whole school). */
export function AssignForm({ allowNotes = true }: { allowNotes?: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { can } = useAuth();
  // Tutors may only assign to students of their own groups (the API enforces this too).
  const tuteesOnly = !can(P.assignmentsCreateAll);
  const [groupId, setGroupId] = useState('');
  const [studentId, setStudentId] = useState('');
  const [activityId, setActivityId] = useState('');
  const [notes, setNotes] = useState('');
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);

  const groups = useQuery({ queryKey: ['groups'], queryFn: async () => unwrap(await api.GET('/api/v1/groups')) });
  const students = useQuery({
    queryKey: ['students', '', groupId, tuteesOnly],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/students', {
          params: { query: { group_id: groupId || undefined, tutees_only: tuteesOnly, limit: 200 } },
        }),
      ),
  });
  const activities = useQuery({
    queryKey: ['activities', 'published'],
    queryFn: async () => unwrap(await api.GET('/api/v1/activities', { params: { query: { status: 'PUBLISHED' } } })),
  });

  const assign = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST('/api/v1/assignments', { body: { student_id: studentId, activity_id: activityId, notes } })),
    onSuccess: () => {
      setNotes('');
      setMessage({ kind: 'success', text: t('assign.done') });
      void queryClient.invalidateQueries({ queryKey: ['assignments'] });
    },
    onError: (error) => setMessage({ kind: 'error', text: errorMessage(t, error) }),
  });

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    setMessage(null);
    assign.mutate();
  };

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      {message && <Alert kind={message.kind}>{message.text}</Alert>}
      <Field label={t('common.group')}>
        {(id) => (
          <Select id={id} value={groupId} onChange={(e) => { setGroupId(e.target.value); setStudentId(''); }}>
            <option value="">{t('common.allGroups')}</option>
            {(groups.data ?? []).map((g) => (
              <option key={g.id} value={g.id}>{g.name} · {g.academic_year.name}</option>
            ))}
          </Select>
        )}
      </Field>
      <Field label={t('common.student')}>
        {(id) => (
          <Select id={id} required value={studentId} onChange={(e) => setStudentId(e.target.value)}>
            <option value="">{t('common.choose')}</option>
            {(students.data?.items ?? []).map((s) => (
              <option key={s.id} value={s.id}>{s.full_name}</option>
            ))}
          </Select>
        )}
      </Field>
      <Field label={t('assign.activity')}>
        {(id) => (
          <Select id={id} required value={activityId} onChange={(e) => setActivityId(e.target.value)}>
            <option value="">{t('common.choose')}</option>
            {(activities.data ?? []).map((a) => (
              <option key={a.id} value={a.id}>{a.title} · {a.ambit.name}</option>
            ))}
          </Select>
        )}
      </Field>
      {allowNotes && (
        <Field label={t('assign.notes')} hint={t('assign.notesWarning')}>
          {(id) => <TextArea id={id} rows={3} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />}
        </Field>
      )}
      <Button type="submit" busy={assign.isPending} disabled={!studentId || !activityId}>
        <Send className="h-4 w-4" aria-hidden />
        {t('assign.submit')}
      </Button>
    </form>
  );
}
