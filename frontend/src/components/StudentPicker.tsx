import { useQuery } from '@tanstack/react-query';
import { Search } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../api/client';
import { EmptyState, Initials, Select, Spinner, TextInput } from './ui';

/** Students the caller may see (scope enforced by the API). */
export function StudentPicker({
  selectedId,
  onSelect,
  withGroupFilter = false,
}: {
  selectedId: string | null;
  onSelect: (id: string | null, name: string, isTutee: boolean) => void;
  withGroupFilter?: boolean;
}) {
  const { t } = useTranslation();
  const [search, setSearch] = useState('');
  const [debounced, setDebounced] = useState('');
  const [groupId, setGroupId] = useState('');

  useEffect(() => {
    const handle = window.setTimeout(() => setDebounced(search.trim()), 250);
    return () => window.clearTimeout(handle);
  }, [search]);

  const groups = useQuery({
    queryKey: ['groups'],
    queryFn: async () => unwrap(await api.GET('/api/v1/groups')),
    enabled: withGroupFilter,
  });
  const students = useQuery({
    queryKey: ['students', debounced, groupId],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/students', {
          params: { query: { search: debounced || undefined, group_id: groupId || undefined, limit: 200 } },
        }),
      ),
  });

  const items = useMemo(() => students.data?.items ?? [], [students.data]);
  const first = items[0];
  useEffect(() => {
    // Preselect the first student so the history panel is never empty on arrival.
    if (!selectedId && first) onSelect(first.id, first.full_name, first.is_tutee);
  }, [first, selectedId, onSelect]);

  return (
    <div className="space-y-4">
      {withGroupFilter && (
        <Select aria-label={t('common.group')} value={groupId} onChange={(e) => setGroupId(e.target.value)}>
          <option value="">{t('common.allGroups')}</option>
          {(groups.data ?? []).map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
            </option>
          ))}
        </Select>
      )}
      <div className="relative">
        <Search className="absolute left-3 top-2.5 h-4 w-4 text-gray-400" aria-hidden />
        <TextInput aria-label={t('common.search')} placeholder={t('common.searchStudents')} className="pl-9" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>
      {students.isPending ? (
        <Spinner />
      ) : items.length === 0 ? (
        <EmptyState>{t('common.noStudents')}</EmptyState>
      ) : (
        <ul className="max-h-[60vh] space-y-2 overflow-y-auto">
          {items.map((s) => (
            <li key={s.id}>
              <button
                type="button"
                onClick={() => onSelect(s.id, s.full_name, s.is_tutee)}
                aria-pressed={selectedId === s.id}
                className={`flex w-full items-center gap-3 rounded-2xl border p-3 text-left ${
                  selectedId === s.id ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-gray-100 bg-gray-50 hover:bg-white'
                }`}
              >
                <Initials name={s.full_name} />
                <span className="min-w-0">
                  <span className="block truncate text-sm font-black">
                    {s.full_name}
                    {s.is_tutee && (
                      <span className={`ml-2 rounded-full px-2 py-0.5 text-[10px] font-black uppercase ${selectedId === s.id ? 'bg-white/20' : 'bg-emerald-100 text-emerald-700'}`}>
                        {t('tutoring.myTutee')}
                      </span>
                    )}
                  </span>
                  <span className={`block truncate text-xs ${selectedId === s.id ? 'text-indigo-100' : 'text-gray-500'}`}>
                    {s.groups.map((g) => g.name).join(', ') || s.email}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
