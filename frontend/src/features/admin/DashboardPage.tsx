import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../../api/client';
import { Alert, Card, CardHeader, EmptyState, PageHeader, Spinner, StatCard } from '../../components/ui';
import { errorMessage } from '../../lib/errors';

export function DashboardPage() {
  const { t } = useTranslation();
  const dashboard = useQuery({
    queryKey: ['reports', 'dashboard'],
    queryFn: async () => unwrap(await api.GET('/api/v1/reports/dashboard')),
  });
  const without = useQuery({
    queryKey: ['reports', 'without'],
    queryFn: async () => unwrap(await api.GET('/api/v1/reports/students-without-active-assignment')),
  });
  if (dashboard.isPending) return <Spinner />;
  if (dashboard.isError) return <Alert>{errorMessage(t, dashboard.error)}</Alert>;
  const d = dashboard.data;
  const breakdown = (rows: { status: string; count: number }[], total: number, kind: 'assignment' | 'activity') => (
    <ul className="space-y-4 p-4 sm:p-6">
      {rows.map((row) => (
        <li key={row.status}>
          <div className="mb-1 flex justify-between text-sm font-bold">
            <span>{t(`statusPlural.${kind}.${row.status}`)}</span>
            <span>{row.count}</span>
          </div>
          <div className="h-2 rounded-full bg-gray-100">
            <div className="h-2 rounded-full bg-[var(--color-brand)]" style={{ width: `${total ? (row.count / total) * 100 : 0}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
  return (
    <div className="space-y-6 sm:space-y-8">
      <PageHeader eyebrow={t('nav.section.admin')} title={t('dashboard.title')} subtitle={t('dashboard.subtitle')} />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <StatCard dark label={t('dashboard.students')} value={d.students} hint={t('dashboard.activeUsers', { count: d.active_users })} />
        <StatCard label={t('dashboard.upcomingBookings')} value={d.upcoming_bookings} />
        <StatCard label={t('dashboard.attendedSessions')} value={d.attended_sessions} />
        <StatCard label={t('dashboard.activities')} value={d.activities} hint={t('dashboard.spaces', { count: d.spaces })} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={t('dashboard.assignmentsByStatus')} />
          {breakdown(d.assignments_by_status, d.assignments, 'assignment')}
        </Card>
        <Card>
          <CardHeader title={t('dashboard.activitiesByStatus')} />
          {breakdown(d.activities_by_status, d.activities, 'activity')}
        </Card>
      </div>
      <Card>
        <CardHeader title={t('dashboard.withoutProposal')} subtitle={t('dashboard.withoutProposalHint', { count: without.data?.length ?? 0 })} />
        <ul className="grid gap-px bg-gray-100 sm:grid-cols-2 xl:grid-cols-3">
          {(without.data ?? []).map((s) => (
            <li key={s.id} className="bg-white p-4">
              <p className="font-bold text-gray-900">{s.full_name}</p>
              <p className="text-xs text-gray-500">{s.groups.join(', ') || '—'}</p>
            </li>
          ))}
        </ul>
        {without.data?.length === 0 && (
          <div className="p-4 sm:p-6">
            <EmptyState>{t('dashboard.everyoneHasProposal')}</EmptyState>
          </div>
        )}
      </Card>
    </div>
  );
}
