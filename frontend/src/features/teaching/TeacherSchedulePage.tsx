import { useMutation } from '@tanstack/react-query';
import { Archive, Check, CheckCircle2, Clock, Lock, Trash2, Users } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../../api/client';
import { StatusBadge } from '../../components/StatusBadge';
import { Alert, Badge, Button, EmptyState, Modal, PageHeader, Select, Spinner } from '../../components/ui';
import { currentMonday, WeekSwitcher } from '../../components/WeekSwitcher';
import { formatDate, formatTime, weekdayName } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';
import { byDate, useRefreshTimetable, useRoster, useWeekCalendar, type Occurrence, type RosterEntry } from '../../lib/timetable';
import { isoWeekday } from '../student/StudentSchedulePage';

/** Weekly board of room slots; `readOnly` hides attendance (tutors, or other teachers' slots). */
export function WeekBoard({
  occurrences,
  days,
  onOpen,
  extra,
}: {
  occurrences: Map<string, Occurrence[]>;
  days: string[];
  onOpen: (occurrence: Occurrence) => void;
  extra?: (occurrence: Occurrence) => ReactNode;
}) {
  const { t, i18n } = useTranslation();
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
      {days.map((date) => {
        const items = occurrences.get(date) ?? [];
        return (
          <section key={date} className="rounded-2xl border border-gray-200/70 bg-white p-3 sm:rounded-3xl sm:p-4">
            <h2 className="mb-3 flex items-baseline justify-between px-1">
              <span className="text-sm font-black uppercase tracking-wide text-gray-900">{weekdayName(isoWeekday(date), i18n.language)}</span>
              <span className="text-xs font-bold text-gray-400">{formatDate(date, i18n.language)}</span>
            </h2>
            <div className="space-y-2">
              {items.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  onClick={() => onOpen(o)}
                  disabled={!o.can_open_roster}
                  className={`w-full rounded-2xl border p-3 text-left transition ${
                    o.is_closed
                      ? 'border-red-100 bg-red-50/60'
                      : o.can_open_roster
                        ? 'border-gray-200 bg-gray-50/60 hover:border-indigo-300 hover:bg-indigo-50/60'
                        : 'border-dashed border-gray-200 bg-white opacity-70'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="flex min-w-0 items-center gap-2 font-black text-gray-900">
                      <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: o.space.ambit?.color ?? '#9ca3af' }} aria-hidden />
                      <span className="truncate">{o.space.name}</span>
                    </p>
                    {o.is_closed ? (
                      <Badge tone="red">
                        <Lock className="h-3 w-3" aria-hidden />
                        {t('timetable.closed')}
                      </Badge>
                    ) : o.is_substitution ? (
                      <Badge tone="amber">{t('timetable.substitute')}</Badge>
                    ) : null}
                  </div>
                  <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-semibold text-gray-500">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" aria-hidden />
                      {formatTime(o.time_slot.start_time)}–{formatTime(o.time_slot.end_time)}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <Users className="h-3 w-3" aria-hidden />
                      {o.occupancy}/{o.capacity}
                    </span>
                    {o.attended_count > 0 && (
                      <span className="inline-flex items-center gap-1 text-emerald-700">
                        <CheckCircle2 className="h-3 w-3" aria-hidden />
                        {o.attended_count}
                      </span>
                    )}
                  </p>
                  {o.is_substitution && <p className="mt-1 truncate text-xs text-gray-500">{o.teacher.full_name}</p>}
                  {extra?.(o)}
                </button>
              ))}
              {items.length === 0 && <p className="px-1 py-3 text-xs font-semibold text-gray-400">{t('timetable.noSlotsDay')}</p>}
            </div>
          </section>
        );
      })}
    </div>
  );
}

export function TeacherSchedulePage() {
  const { t } = useTranslation();
  const [week, setWeek] = useState(currentMonday);
  const [open, setOpen] = useState<Occurrence | null>(null);
  // Tutors who also teach see only their own slots here (the school-wide view is in Tutoria).
  const calendar = useWeekCalendar(week, { mine: true });
  const days = byDate(calendar.data);
  return (
    <div>
      <PageHeader
        eyebrow={t('teacher.portal')}
        title={t('teacher.scheduleTitle')}
        subtitle={t('teacher.scheduleSubtitle')}
        actions={<WeekSwitcher value={week} onChange={setWeek} />}
      />
      {calendar.isPending ? (
        <Spinner />
      ) : calendar.isError ? (
        <Alert>{errorMessage(t, calendar.error)}</Alert>
      ) : (
        <WeekBoard occurrences={days} days={[...days.keys()]} onOpen={setOpen} />
      )}
      <RosterDialog occurrence={open} onClose={() => setOpen(null)} />
    </div>
  );
}

export function RosterDialog({ occurrence, onClose }: { occurrence: Occurrence | null; onClose: () => void }) {
  const { t, i18n } = useTranslation();
  const refresh = useRefreshTimetable();
  const roster = useRoster(occurrence?.slot_id ?? null, occurrence?.date ?? null);
  const [choice, setChoice] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);
  const onError = (error: unknown) => setMessage({ kind: 'error', text: errorMessage(t, error) });
  const onDone = (text: string) => () => {
    setMessage({ kind: 'success', text });
    refresh();
  };

  const attendance = useMutation({
    mutationFn: async ({ entry, present }: { entry: RosterEntry; present: boolean }) => {
      const value = choice[entry.booking_id] ?? '';
      const [kind, id] = value.split(':');
      return unwrap(
        await api.PUT('/api/v1/bookings/{booking_id}/attendance', {
          params: { path: { booking_id: entry.booking_id } },
          body: {
            present,
            assignment_id: kind === 'assignment' ? id : null,
            activity_id: kind === 'activity' ? id : null,
          },
        }),
      );
    },
    onSuccess: (_, { present }) => onDone(present ? t('teacher.attendanceSaved') : t('teacher.attendanceRemoved'))(),
    onError,
  });
  const close = useMutation({
    mutationFn: async ({ assignmentId, completed }: { assignmentId: string; completed: boolean }) =>
      completed
        ? unwrap(await api.POST('/api/v1/assignments/{assignment_id}/complete', { params: { path: { assignment_id: assignmentId } } }))
        : unwrap(await api.POST('/api/v1/assignments/{assignment_id}/incomplete', { params: { path: { assignment_id: assignmentId } } })),
    onSuccess: (_, { completed }) => onDone(completed ? t('teacher.proposalFinished') : t('teacher.proposalClosed'))(),
    onError,
  });
  const remove = useMutation({
    mutationFn: async (bookingId: string) =>
      unwrap(await api.DELETE('/api/v1/bookings/{booking_id}', { params: { path: { booking_id: bookingId } } })),
    onSuccess: onDone(t('teacher.bookingRemoved')),
    onError,
  });
  const busy = attendance.isPending || close.isPending || remove.isPending;
  const data = roster.data;

  return (
    <Modal
      open={occurrence !== null}
      onClose={() => {
        setMessage(null);
        setChoice({});
        onClose();
      }}
      wide
      title={occurrence ? `${occurrence.space.name} · ${weekdayName(isoWeekday(occurrence.date), i18n.language)}` : ''}
      subtitle={
        occurrence
          ? `${formatDate(occurrence.date, i18n.language)} · ${formatTime(occurrence.time_slot.start_time)}–${formatTime(occurrence.time_slot.end_time)} · ${occurrence.teacher.full_name}`
          : undefined
      }
    >
      {message && <Alert kind={message.kind}>{message.text}</Alert>}
      {roster.isPending ? (
        <Spinner />
      ) : roster.isError ? (
        <Alert>{errorMessage(t, roster.error)}</Alert>
      ) : (
        <>
          {data?.is_future && <Alert kind="info">{t('teacher.futureRoster')}</Alert>}
          <p className="mb-3 flex items-center gap-2 text-sm font-bold text-gray-500">
            <Users className="h-4 w-4" aria-hidden />
            {t('teacher.studentsBooked', { count: data?.entries.length ?? 0 })}
          </p>
          <ul className="space-y-3">
            {data?.entries.map((entry) => {
              const assigned = entry.options.filter((o) => o.assignment_id);
              const available = entry.options.filter((o) => !o.assignment_id);
              const selected = choice[entry.booking_id] ?? '';
              return (
                <li key={entry.booking_id} className={`rounded-2xl border p-3 sm:p-4 ${entry.attended ? 'border-emerald-200 bg-emerald-50/50' : 'border-gray-200 bg-white'}`}>
                  <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
                    <div className="min-w-0 flex-1">
                      <p className="flex flex-wrap items-center gap-2 font-black text-gray-900">
                        {entry.student.full_name}
                        {entry.is_own_group && <Badge tone="indigo">{t('tutor.ownGroup')}</Badge>}
                      </p>
                      <p className="text-xs font-semibold text-gray-500">
                        {[entry.student.groups.join(', '), entry.student.idalu && `IDALU ${entry.student.idalu}`].filter(Boolean).join(' · ') || '—'}
                      </p>
                      {entry.proposal ? (
                        <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm font-bold text-gray-700">
                          {entry.proposal.title}
                          {entry.proposal.is_a_la_carta && <Badge tone="brand">{t('activities.aLaCarta')}</Badge>}
                          <StatusBadge status={entry.proposal.status} />
                        </p>
                      ) : (
                        <p className="mt-1.5 text-sm font-semibold text-amber-700">{t('booking.pendingProposal')}</p>
                      )}
                    </div>
                    {!entry.proposal && entry.can_mark && (
                      <Select
                        aria-label={t('teacher.chooseProposal', { name: entry.student.full_name })}
                        value={selected}
                        onChange={(e) => setChoice({ ...choice, [entry.booking_id]: e.target.value })}
                        className="lg:max-w-xs"
                      >
                        <option value="">{t('teacher.chooseProposalPlaceholder')}</option>
                        {assigned.length > 0 && (
                          <optgroup label={t('teacher.studentProposals')}>
                            {assigned.map((o) => (
                              <option key={o.activity_id} value={`assignment:${o.assignment_id}`}>
                                {o.title} · {o.ambit}
                              </option>
                            ))}
                          </optgroup>
                        )}
                        {available.length > 0 && (
                          <optgroup label={t('teacher.roomProposals')}>
                            {available.map((o) => (
                              <option key={o.activity_id} value={`activity:${o.activity_id}`}>
                                {o.title} · {o.ambit}
                              </option>
                            ))}
                          </optgroup>
                        )}
                      </Select>
                    )}
                    <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap lg:justify-end">
                      {entry.can_mark && (
                        <Button
                          variant={entry.attended ? 'success' : 'secondary'}
                          disabled={busy || (!entry.proposal && !selected)}
                          onClick={() => attendance.mutate({ entry, present: !entry.attended })}
                          aria-pressed={entry.attended}
                          aria-label={`${entry.attended ? t('teacher.present') : t('teacher.markPresent')}: ${entry.student.full_name}`}
                          className="col-span-2 sm:col-span-1"
                        >
                          <Check className="h-4 w-4" aria-hidden />
                          {entry.attended ? t('teacher.present') : t('teacher.markPresent')}
                        </Button>
                      )}
                      {entry.can_close && entry.proposal && (
                        <>
                          <Button
                            variant="soft"
                            size="sm"
                            disabled={busy}
                            onClick={() => window.confirm(t('teacher.confirmFinish')) && close.mutate({ assignmentId: entry.proposal!.assignment_id, completed: true })}
                          >
                            <CheckCircle2 className="h-4 w-4" aria-hidden />
                            {t('teacher.finish')}
                          </Button>
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={busy}
                            onClick={() => window.confirm(t('teacher.confirmClose')) && close.mutate({ assignmentId: entry.proposal!.assignment_id, completed: false })}
                          >
                            <Archive className="h-4 w-4" aria-hidden />
                            {t('teacher.close')}
                          </Button>
                        </>
                      )}
                      {entry.can_remove && (
                        <Button
                          variant="ghost"
                          size="sm"
                          className="!text-red-700"
                          disabled={busy}
                          onClick={() => window.confirm(t('teacher.confirmRemove')) && remove.mutate(entry.booking_id)}
                        >
                          <Trash2 className="h-4 w-4" aria-hidden />
                          {t('teacher.remove')}
                        </Button>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
          {data && data.entries.length === 0 && <EmptyState>{t('teacher.noBookings')}</EmptyState>}
        </>
      )}
    </Modal>
  );
}
