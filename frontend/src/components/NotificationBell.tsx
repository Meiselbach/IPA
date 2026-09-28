import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../api/client';
import { formatDateTime } from '../lib/dates';

export function NotificationBell() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);

  const unread = useQuery({
    queryKey: ['notifications', 'unread'],
    queryFn: async () => unwrap(await api.GET('/api/v1/notifications/unread-count')),
    refetchInterval: 60_000,
  });
  const list = useQuery({
    queryKey: ['notifications', 'list'],
    queryFn: async () => unwrap(await api.GET('/api/v1/notifications', { params: { query: { limit: 20 } } })),
    enabled: open,
  });
  const markAll = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/v1/notifications/read-all')),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  });

  const count = unread.data?.unread ?? 0;
  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="relative rounded-xl p-2 text-gray-600 hover:bg-gray-100"
        aria-label={t('notifications.title', { count })}
        aria-expanded={open}
      >
        <Bell className="h-5 w-5" aria-hidden />
        {count > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-black text-white">
            {count}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-80 overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-gray-100 p-3">
            <p className="text-sm font-black">{t('notifications.heading')}</p>
            <button type="button" className="text-xs font-bold text-indigo-600" onClick={() => markAll.mutate()} disabled={count === 0}>
              {t('notifications.markAllRead')}
            </button>
          </div>
          <ul className="max-h-96 overflow-y-auto">
            {(list.data?.items ?? []).length === 0 && <li className="p-4 text-sm text-gray-500">{t('notifications.empty')}</li>}
            {(list.data?.items ?? []).map((item) => (
              <li key={item.id} className={`border-b border-gray-50 p-3 text-sm ${item.read_at ? 'text-gray-500' : 'font-semibold text-gray-900'}`}>
                <p>{t(`notifications.types.${item.type}`, { ...(item.params as Record<string, string>), defaultValue: item.type })}</p>
                <p className="mt-1 text-xs text-gray-400">{formatDateTime(item.created_at, i18n.language)}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
