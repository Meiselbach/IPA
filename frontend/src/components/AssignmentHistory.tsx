import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { MapPin } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../api/client';
import { formatDate, formatTime, weekdayName } from '../lib/dates';
import { errorMessage } from '../lib/errors';
import { ASSIGNMENT_STATUSES, StatusBadge } from './StatusBadge';
import { Alert, Button, EmptyState, Select, Spinner } from './ui';

type Assignment = Schemas['AssignmentOut'];

export interface HistoryActions {
  canClose?: boolean;
  canStart?: boolean;
}

/** Student IPA record grouped by status, with academic-year and term filters. */
export function AssignmentHistory({
  studentId,
  actions = {},
  showStudent = false,
}: {
  studentId?: string;
  actions?: HistoryActions;
  showStudent?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [yearId, setYearId] = useState('');
  const [termId, setTermId] = useState('');
  const [error, setError] = useState('');

  const years = useQuery({
    queryKey: ['academic-years'],
    queryFn: async () => unwrap(await api.GET('/api/v1/academic-years')),
  });
  const terms = useQuery({
    queryKey: ['terms', yearId],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/academic-years/{year_id}/terms', { params: { path: { year_id: yearId } } })),
    enabled: Boolean(yearId),
  });
  const assignments = useQuery({
    queryKey: ['assignments', { studentId, yearId, termId }],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/assignments', {
          params: {
            query: {
              student_id: studentId,
              academic_year_id: yearId || undefined,
              term_id: termId || undefined,
              limit: 200,
            },
          },
        }),
      ),
  });

  const action = useMutation({
    mutationFn: async ({ id, kind }: { id: string; kind: 'complete' | 'incomplete' | 'start' }) => {
      const path = {
        complete: '/api/v1/assignments/{assignment_id}/complete',
        incomplete: '/api/v1/assignments/{assignment_id}/incomplete',
        start: '/api/v1/assignments/{assignment_id}/start',
      } as const;
      return unwrap(await api.POST(path[kind], { params: { path: { assignment_id: id } } }));
    },
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['assignments'] });
      void queryClient.invalidateQueries({ queryKey: ['schedule'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });

  const items = assignments.data?.items ?? [];
  const grouped = ASSIGNMENT_STATUSES.map((status) => ({ status, items: items.filter((a) => a.status === status) }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-3">
        <Select
          aria-label={t('history.academicYear')}
          value={yearId}
          onChange={(e) => {
            setYearId(e.target.value);
            setTermId('');
          }}
          className="max-w-xs"
        >
          <option value="">{t('history.allYears')}</option>
          {(years.data ?? []).map((y) => (
            <option key={y.id} value={y.id}>
              {y.name}
            </option>
          ))}
        </Select>
        <Select aria-label={t('history.term')} value={termId} onChange={(e) => setTermId(e.target.value)} disabled={!yearId} className="max-w-xs">
          <option value="">{t('history.allTerms')}</option>
          {(terms.data ?? []).map((term) => (
            <option key={term.id} value={term.id}>
              {term.name}
            </option>
          ))}
        </Select>
      </div>
      {error && <Alert>{error}</Alert>}
      {assignments.isPending ? (
        <Spinner />
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {grouped.map((group) => (
            <div key={group.status} className="rounded-2xl bg-gray-50 p-4">
              <p className="text-[10px] font-black uppercase tracking-widest text-gray-400">{t(`status.${group.status}`)}</p>
              <p className="mt-1 text-2xl font-black">{group.items.length}</p>
            </div>
          ))}
        </div>
      )}
      {grouped.map((group) => (
        <section key={group.status} aria-labelledby={`h-${group.status}`}>
          <h3 id={`h-${group.status}`} className="mb-3 text-lg font-black">
            {t(`statusPlural.${group.status}`)}
          </h3>
          {group.items.length === 0 ? (
            <EmptyState>{t('history.emptyStatus')}</EmptyState>
          ) : (
            <ul className="divide-y divide-gray-100 overflow-hidden rounded-2xl border border-gray-100 bg-white">
              {group.items.map((a) => (
                <AssignmentRow
                  key={a.id}
                  assignment={a}
                  showStudent={showStudent}
                  locale={i18n.language}
                  actions={actions}
                  busy={action.isPending}
                  onAction={(kind) => action.mutate({ id: a.id, kind })}
                />
              ))}
            </ul>
          )}
        </section>
      ))}
    </div>
  );
}

function AssignmentRow({
  assignment: a,
  showStudent,
  locale,
  actions,
  busy,
  onAction,
}: {
  assignment: Assignment;
  showStudent: boolean;
  locale: string;
  actions: HistoryActions;
  busy: boolean;
  onAction: (kind: 'complete' | 'incomplete' | 'start') => void;
}) {
  const { t } = useTranslation();
  const open = a.status === 'ASSIGNED' || a.status === 'IN_PROGRESS';
  return (
    <li className="p-5">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          {showStudent && <p className="text-xs font-bold text-gray-500">{a.student.full_name} · {a.student.groups.join(', ')}</p>}
          <p className="font-black text-gray-900">{a.activity.title}</p>
          <p className="mt-1 text-[10px] font-black uppercase tracking-widest" style={{ color: a.activity.ambit.color }}>
            {a.activity.ambit.name}
          </p>
          {a.placements.length > 0 && (
            <p className="mt-2 flex flex-wrap items-center gap-2 text-xs font-semibold text-gray-500">
              <MapPin className="h-3.5 w-3.5" aria-hidden />
              {a.placements
                .map((p) => `${weekdayName(p.weekday, locale, 'short')} ${formatTime(p.time_slot.start_time)} · ${p.space?.name ?? a.activity.space?.name ?? ''}`)
                .join(' | ')}
            </p>
          )}
          {a.notes && <p className="mt-2 rounded-xl bg-amber-50 p-2 text-xs text-amber-900">{a.notes}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={a.status} />
          {actions.canStart && a.status === 'ASSIGNED' && (
            <Button variant="secondary" busy={busy} onClick={() => onAction('start')}>
              {t('assignment.start')}
            </Button>
          )}
          {actions.canClose && open && (
            <>
              <Button variant="success" busy={busy} onClick={() => onAction('complete')}>
                {t('assignment.complete')}
              </Button>
              <Button variant="secondary" busy={busy} onClick={() => onAction('incomplete')}>
                {t('assignment.incomplete')}
              </Button>
            </>
          )}
        </div>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3 xl:grid-cols-6">
        {[
          [t('history.assignedAt'), formatDate(a.assigned_at, locale)],
          [t('history.startedAt'), formatDate(a.started_at, locale)],
          [t('history.closedAt'), formatDate(a.closed_at, locale)],
          [t('history.classesDone'), String(a.class_count)],
          [t('history.planned'), String(a.planned_count)],
          [t('history.assignedBy'), a.assigned_by.full_name],
        ].map(([label, value]) => (
          <div key={label} className="rounded-xl bg-gray-50 p-2">
            <dt className="text-[10px] font-black uppercase tracking-widest text-gray-400">{label}</dt>
            <dd className="mt-1 font-bold text-gray-900">{value}</dd>
          </div>
        ))}
      </dl>
    </li>
  );
}
