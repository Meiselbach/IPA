import { useQuery } from '@tanstack/react-query';
import { Download } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../../api/client';
import { Alert, Button, Card, CardHeader, EmptyState, Initials, PageHeader, Select, Spinner } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';
import { errorMessage } from '../../lib/errors';

export function ReportsPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [groupId, setGroupId] = useState('');
  const [yearId, setYearId] = useState('');
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState('');
  const groups = useQuery({ queryKey: ['groups'], queryFn: async () => unwrap(await api.GET('/api/v1/groups')) });
  const years = useQuery({ queryKey: ['academic-years'], queryFn: async () => unwrap(await api.GET('/api/v1/academic-years')) });
  const without = useQuery({
    queryKey: ['reports', 'without', groupId],
    queryFn: async () => unwrap(await api.GET('/api/v1/reports/students-without-active-assignment', { params: { query: { group_id: groupId || undefined } } })),
  });

  const download = async () => {
    setDownloading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (yearId) params.set('academic_year_id', yearId);
      if (groupId) params.set('group_id', groupId);
      const response = await fetch(`/api/v1/reports/assignments.csv?${params.toString()}`, { credentials: 'same-origin' });
      if (!response.ok) throw new Error(String(response.status));
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `ipa-${new Date().toISOString().slice(0, 10)}.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="space-y-8">
      <PageHeader title={t('reports.title')} subtitle={t('reports.subtitle')} />
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap gap-3">
        <Select aria-label={t('history.academicYear')} value={yearId} onChange={(e) => setYearId(e.target.value)} className="max-w-xs">
          <option value="">{t('history.allYears')}</option>
          {(years.data ?? []).map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}
        </Select>
        <Select aria-label={t('common.group')} value={groupId} onChange={(e) => setGroupId(e.target.value)} className="max-w-xs">
          <option value="">{t('common.allGroups')}</option>
          {(groups.data ?? []).map((g) => <option key={g.id} value={g.id}>{g.name} · {g.academic_year.name}</option>)}
        </Select>
      </div>
      {can(P.reportsExport) && (
        <Card>
          <CardHeader
            title={t('reports.exportTitle')}
            subtitle={t('reports.exportSubtitle')}
            actions={<Button busy={downloading} onClick={() => void download()}><Download className="h-4 w-4" aria-hidden />{t('reports.exportButton')}</Button>}
          />
          <p className="p-6 text-xs text-gray-500">{t('reports.exportPrivacy')}</p>
        </Card>
      )}
      <Card>
        <CardHeader title={t('reports.withoutTitle', { count: without.data?.length ?? 0 })} subtitle={t('reports.withoutSubtitle')} />
        <div className="p-6">
          {without.isPending ? <Spinner /> : (without.data ?? []).length === 0 ? <EmptyState>{t('reports.allHaveAssignments')}</EmptyState> : (
            <ul className="divide-y divide-gray-100">
              {without.data?.map((s) => (
                <li key={s.id} className="flex items-center gap-3 py-2">
                  <Initials name={s.full_name} />
                  <span><span className="block text-sm font-bold">{s.full_name}</span><span className="text-xs text-gray-500">{s.groups.join(', ') || s.email}</span></span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>
    </div>
  );
}
