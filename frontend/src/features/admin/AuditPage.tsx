import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../../api/client';
import { Badge, Button, Card, EmptyState, PageHeader, Spinner, TextInput } from '../../components/ui';
import { formatDateTime } from '../../lib/dates';

const PAGE = 50;

export function AuditPage() {
  const { t, i18n } = useTranslation();
  const [action, setAction] = useState('');
  const [offset, setOffset] = useState(0);
  const events = useQuery({
    queryKey: ['audit', action, offset],
    queryFn: async () => unwrap(await api.GET('/api/v1/audit-events', { params: { query: { action: action || undefined, limit: PAGE, offset } } })),
  });
  return (
    <div>
      <PageHeader title={t('audit.title')} subtitle={t('audit.subtitle')} />
      <Card>
        <div className="border-b border-gray-100 p-4">
          <TextInput aria-label={t('audit.filter')} placeholder={t('audit.filterPlaceholder')} value={action} onChange={(e) => { setAction(e.target.value.trim()); setOffset(0); }} className="max-w-sm" />
        </div>
        {events.isPending ? <Spinner /> : (events.data?.items ?? []).length === 0 ? <div className="p-6"><EmptyState>{t('audit.empty')}</EmptyState></div> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-gray-50 font-black uppercase tracking-widest text-gray-500">
                <tr><th className="p-3">{t('audit.when')}</th><th className="p-3">{t('audit.action')}</th><th className="p-3">{t('audit.actor')}</th><th className="p-3">{t('audit.target')}</th><th className="p-3">{t('audit.details')}</th></tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {events.data?.items.map((e) => (
                  <tr key={e.id}>
                    <td className="whitespace-nowrap p-3">{formatDateTime(e.created_at, i18n.language)}</td>
                    <td className="p-3"><span className="font-mono">{e.action}</span> {e.outcome !== 'success' && <Badge tone="red">{e.outcome}</Badge>}</td>
                    <td className="p-3">{e.actor_name ?? '—'}</td>
                    <td className="p-3 font-mono">{e.target_type} {e.target_id.slice(0, 8)}</td>
                    <td className="max-w-xs truncate p-3 font-mono text-gray-500" title={JSON.stringify(e.metadata)}>{JSON.stringify(e.metadata)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex justify-end gap-2 border-t border-gray-100 p-4">
          <Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>{t('common.previous')}</Button>
          <Button variant="secondary" disabled={(events.data?.count ?? 0) <= offset + PAGE} onClick={() => setOffset(offset + PAGE)}>{t('common.next')}</Button>
        </div>
      </Card>
    </div>
  );
}
