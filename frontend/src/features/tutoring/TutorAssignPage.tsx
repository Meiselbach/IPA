import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Play } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../../api/client';
import { AssignForm } from '../../components/AssignForm';
import { Alert, Button, Card, CardHeader, EmptyState, PageHeader, Spinner } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';
import { errorMessage } from '../../lib/errors';

export function TutorAssignPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  return (
    <div>
      <PageHeader title={t('tutoring.assignTitle')} subtitle={t('tutoring.assignSubtitle')} />
      <div className="grid gap-8 xl:grid-cols-2">
        {can(P.assignmentsCreateGroup, P.assignmentsCreateAll) && (
          <Card>
            <CardHeader title={t('assign.title')} subtitle={t('assign.subtitle')} />
            <div className="p-6">
              <AssignForm />
            </div>
          </Card>
        )}
        {can(P.assignmentsStartGroup, P.assignmentsStartAll) && <StartAssigned />}
      </div>
    </div>
  );
}

function StartAssigned() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [error, setError] = useState('');
  const { can } = useAuth();
  const tutees = useQuery({
    queryKey: ['students', 'tutees'],
    queryFn: async () => unwrap(await api.GET('/api/v1/students', { params: { query: { tutees_only: true, limit: 200 } } })),
    enabled: !can(P.assignmentsStartAll),
  });
  const assigned = useQuery({
    queryKey: ['assignments', 'assigned'],
    queryFn: async () => unwrap(await api.GET('/api/v1/assignments', { params: { query: { status: 'ASSIGNED', limit: 200 } } })),
  });
  const start = useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.POST('/api/v1/assignments/{assignment_id}/start', { params: { path: { assignment_id: id } } })),
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['assignments'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  const tuteeIds = new Set((tutees.data?.items ?? []).map((s) => s.id));
  const items = (assigned.data?.items ?? []).filter((a) => can(P.assignmentsStartAll) || tuteeIds.has(a.student.id));
  return (
    <Card>
      <CardHeader title={t('tutoring.startTitle')} subtitle={t('tutoring.startSubtitle')} />
      <div className="p-6">
        {error && <Alert>{error}</Alert>}
        {assigned.isPending ? (
          <Spinner />
        ) : items.length === 0 ? (
          <EmptyState>{t('tutoring.nothingToStart')}</EmptyState>
        ) : (
          <ul className="divide-y divide-gray-100">
            {items.map((a) => (
              <li key={a.id} className="flex items-center justify-between gap-3 py-3">
                <div>
                  <p className="text-sm font-black">{a.student.full_name}</p>
                  <p className="text-xs text-gray-500">{a.activity.title}</p>
                </div>
                <Button variant="secondary" busy={start.isPending} onClick={() => start.mutate(a.id)}>
                  <Play className="h-4 w-4" aria-hidden />
                  {t('assignment.start')}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}
