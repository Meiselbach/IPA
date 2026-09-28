import { useQuery } from '@tanstack/react-query';
import { BookOpen, FileText, MapPin, Users } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../../api/client';
import { Alert, Card, CardHeader, PageHeader, Spinner } from '../../components/ui';
import { errorMessage } from '../../lib/errors';

export function DashboardPage() {
  const { t } = useTranslation();
  const dashboard = useQuery({
    queryKey: ['reports', 'dashboard'],
    queryFn: async () => unwrap(await api.GET('/api/v1/reports/dashboard')),
  });
  if (dashboard.isPending) return <Spinner />;
  if (dashboard.isError) return <Alert>{errorMessage(t, dashboard.error)}</Alert>;
  const d = dashboard.data;
  const cards = [
    { label: t('dashboard.activeUsers'), value: d.active_users, icon: Users },
    { label: t('dashboard.assignments'), value: d.assignments, icon: FileText },
    { label: t('dashboard.activities'), value: d.activities, icon: BookOpen },
    { label: t('dashboard.spaces'), value: d.spaces, icon: MapPin },
  ];
  const breakdown = (rows: { status: string; count: number }[], total: number) => (
    <ul className="space-y-4 p-6">
      {rows.map((row) => (
        <li key={row.status}>
          <div className="mb-1 flex justify-between text-sm font-bold">
            <span>{t(`statusPlural.${row.status}`)}</span>
            <span>{row.count}</span>
          </div>
          <div className="h-2 rounded-full bg-gray-100">
            <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${total ? (row.count / total) * 100 : 0}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
  return (
    <div className="space-y-8">
      <PageHeader title={t('dashboard.title')} subtitle={t('dashboard.subtitle', { students: d.students, placements: d.active_placements })} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => (
          <Card key={card.label} className="flex items-center justify-between p-6">
            <div>
              <p className="text-xs font-black uppercase tracking-widest text-gray-400">{card.label}</p>
              <p className="mt-1 text-3xl font-black">{card.value}</p>
            </div>
            <card.icon className="h-8 w-8 text-indigo-500" aria-hidden />
          </Card>
        ))}
      </div>
      <div className="grid gap-8 lg:grid-cols-2">
        <Card>
          <CardHeader title={t('dashboard.assignmentsByStatus')} />
          {breakdown(d.assignments_by_status, d.assignments)}
        </Card>
        <Card>
          <CardHeader title={t('dashboard.activitiesByStatus')} />
          {breakdown(d.activities_by_status, d.activities)}
        </Card>
      </div>
    </div>
  );
}
