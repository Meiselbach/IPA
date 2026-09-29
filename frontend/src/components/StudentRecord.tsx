import { Download, FileSpreadsheet, FileText } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { formatDate } from '../lib/dates';
import { errorMessage } from '../lib/errors';
import { exportUrl, useStudentRecord } from '../lib/timetable';
import { StatusBadge } from './StatusBadge';
import { Alert, Badge, Card, CardHeader, EmptyState, Spinner, StatCard } from './ui';

/** A student's IPA record: hours per àmbit, proposals per course level, attended sessions. */
export function StudentRecord({ studentId, compact = false }: { studentId: string; compact?: boolean }) {
  const { t, i18n } = useTranslation();
  const record = useStudentRecord(studentId);

  if (record.isPending) return <Spinner />;
  if (record.isError) return <Alert>{errorMessage(t, record.error)}</Alert>;
  const data = record.data;
  const total = data.summary.total_minutes || 1;

  const download = (format: 'pdf' | 'xlsx' | 'csv', label: string, Icon: typeof Download, primary = false) => (
    <a
      href={exportUrl(studentId, format)}
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 text-sm font-bold sm:min-h-10 ${
        primary ? 'bg-indigo-600 text-white hover:bg-indigo-700' : 'border border-gray-200 bg-white text-gray-800 hover:bg-gray-50'
      }`}
    >
      <Icon className="h-4 w-4" aria-hidden />
      {label}
    </a>
  );

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard dark label={t('record.totalHours')} value={`${data.summary.total_hours.toFixed(1)} h`} />
        <StatCard label={t('record.sessions')} value={data.summary.attended_sessions} />
        <StatCard label={t('record.proposals')} value={data.summary.proposals} />
        <StatCard
          label={t('record.currentGroup')}
          value={<span className="text-lg sm:text-xl">{data.student.group ?? '—'}</span>}
          hint={[data.student.idalu && `IDALU ${data.student.idalu}`, data.student.tutor].filter(Boolean).join(' · ')}
        />
      </div>
      <div className="grid grid-cols-1 gap-2 sm:flex sm:flex-wrap">
        {download('pdf', t('record.downloadPdf'), FileText, true)}
        {download('xlsx', t('record.downloadXlsx'), FileSpreadsheet)}
        {download('csv', t('record.downloadCsv'), Download)}
      </div>

      <Card>
        <CardHeader title={t('record.byAmbit')} />
        <div className="space-y-4 p-4 sm:p-6">
          {data.summary.by_ambit.map((item) => {
            const percent = Math.round((item.minutes / total) * 100);
            return (
              <div key={item.ambit}>
                <div className="mb-1.5 flex items-center justify-between gap-3 text-sm">
                  <span className="flex min-w-0 items-center gap-2 font-black text-gray-900">
                    <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: item.color }} aria-hidden />
                    <span className="truncate">{item.ambit}</span>
                  </span>
                  <span className="shrink-0 font-black text-gray-700">
                    {item.hours.toFixed(1)} h · {percent}%
                  </span>
                </div>
                <div className="h-2.5 overflow-hidden rounded-full bg-gray-100">
                  <div className="h-full rounded-full" style={{ width: `${percent}%`, background: item.color }} />
                </div>
              </div>
            );
          })}
          {data.summary.by_ambit.length === 0 && <EmptyState>{t('record.noHours')}</EmptyState>}
        </div>
      </Card>

      <Card>
        <CardHeader title={t('record.byCourse')} subtitle={t('record.byCourseHint')} />
        <div className="divide-y divide-gray-100">
          {data.by_course.map((course) => (
            <section key={course.course} className="p-4 sm:p-6">
              <h3 className="text-sm font-black uppercase tracking-wide text-[var(--color-brand)]">{course.course}</h3>
              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                {course.proposals.map((p) => (
                  <article key={p.id} className="rounded-2xl border border-gray-200 bg-gray-50/60 p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="font-black text-gray-900">{p.title}</p>
                        <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs font-semibold text-gray-500">
                          <span className="h-2 w-2 rounded-full" style={{ background: p.ambit_color }} aria-hidden />
                          {p.ambit} · {p.space}
                          {p.is_a_la_carta && <Badge tone="brand">{t('activities.aLaCarta')}</Badge>}
                        </p>
                      </div>
                      <StatusBadge status={p.status} kind="assignment" />
                    </div>
                    <p className="mt-3 text-xs font-bold text-gray-500">
                      {t('record.dates', {
                        start: formatDate(p.started_at ?? p.assigned_at, i18n.language),
                        end: p.closed_at ? formatDate(p.closed_at, i18n.language) : t('record.ongoing'),
                      })}
                    </p>
                    <p className="mt-1 text-sm font-black text-gray-900">
                      {t('record.sessionsHours', { count: p.sessions, hours: p.hours.toFixed(1) })}
                    </p>
                    {!compact && p.notes && <p className="mt-2 rounded-xl bg-white p-2 text-xs text-gray-600">{p.notes}</p>}
                  </article>
                ))}
              </div>
            </section>
          ))}
          {data.by_course.length === 0 && (
            <div className="p-4 sm:p-6">
              <EmptyState>{t('record.noProposals')}</EmptyState>
            </div>
          )}
        </div>
      </Card>

      <Card>
        <CardHeader title={t('record.sessionsDone')} />
        <ul className="divide-y divide-gray-100">
          {data.records.slice(0, compact ? 10 : undefined).map((r) => (
            <li key={r.id} className="flex items-center gap-3 p-4 sm:px-6">
              <span className="w-20 shrink-0 text-xs font-black text-gray-500 sm:w-28">{formatDate(r.date, i18n.language)}</span>
              <div className="min-w-0 flex-1">
                <p className="truncate font-bold text-gray-900">{r.activity}</p>
                <p className="truncate text-xs font-semibold text-gray-500">
                  {r.ambit} · {r.teacher || '—'} · {r.space}
                </p>
              </div>
              <span className="shrink-0 text-sm font-black text-indigo-600">{r.hours.toFixed(1)} h</span>
            </li>
          ))}
          {data.records.length === 0 && (
            <li className="p-4 sm:p-6">
              <EmptyState>{t('record.noSessions')}</EmptyState>
            </li>
          )}
        </ul>
      </Card>
    </div>
  );
}
