import { useMutation, useQuery } from '@tanstack/react-query';
import { CalendarCheck, CheckCircle2, Clock, Lock, MapPin, UserRound } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Modal, OccupancyBar, PageHeader, Select, Spinner } from '../../components/ui';
import { currentMonday, WeekSwitcher } from '../../components/WeekSwitcher';
import { formatDate, formatTime, parseIsoDate, weekdayName } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';
import { byDate, useRefreshTimetable, useWeekCalendar, type Occurrence } from '../../lib/timetable';

type Assignment = Schemas['AssignmentOut'];

/** Proposals the student may attach to a booking in this room. */
function compatibleProposals(assignments: Assignment[], occurrence: Occurrence): Assignment[] {
  return assignments.filter((a) =>
    a.activity.is_a_la_carta
      ? a.activity.ambit.id === occurrence.space.ambit?.id
      : a.activity.space?.id === occurrence.space.id,
  );
}

/** 0 = Monday … 6 = Sunday, like the API. */
export function isoWeekday(date: string): number {
  return (parseIsoDate(date).getDay() + 6) % 7;
}

export function StudentSchedulePage() {
  const { t, i18n } = useTranslation();
  const refresh = useRefreshTimetable();
  const [week, setWeek] = useState(currentMonday);
  const [openDate, setOpenDate] = useState<string | null>(null);
  const [choice, setChoice] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);

  const calendar = useWeekCalendar(week);
  const proposals = useQuery({
    queryKey: ['assignments', 'mine', 'open'],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/assignments', { params: { query: { status: 'IN_PROGRESS', limit: 200 } } })),
  });
  const open = proposals.data?.items ?? [];

  const onError = (error: unknown) => setMessage({ kind: 'error', text: errorMessage(t, error) });
  const book = useMutation({
    mutationFn: async ({ occurrence, assignmentId }: { occurrence: Occurrence; assignmentId?: string }) =>
      unwrap(
        await api.POST('/api/v1/bookings', {
          body: { slot_id: occurrence.slot_id, date: occurrence.date, assignment_id: assignmentId || null },
        }),
      ),
    onSuccess: (_, { occurrence }) => {
      setMessage({ kind: 'success', text: t('booking.created', { date: formatDate(occurrence.date, i18n.language) }) });
      setOpenDate(null);
      refresh();
    },
    onError,
  });
  const setProposal = useMutation({
    mutationFn: async ({ bookingId, assignmentId }: { bookingId: string; assignmentId: string | null }) =>
      unwrap(
        await api.PATCH('/api/v1/bookings/{booking_id}', {
          params: { path: { booking_id: bookingId } },
          body: { assignment_id: assignmentId },
        }),
      ),
    onSuccess: () => {
      setMessage({ kind: 'success', text: t('booking.proposalSaved') });
      refresh();
    },
    onError,
  });
  const cancel = useMutation({
    mutationFn: async (bookingId: string) =>
      unwrap(await api.DELETE('/api/v1/bookings/{booking_id}', { params: { path: { booking_id: bookingId } } })),
    onSuccess: () => {
      setMessage({ kind: 'success', text: t('booking.cancelled') });
      setOpenDate(null);
      refresh();
    },
    onError,
  });

  const days = byDate(calendar.data);
  const selected = openDate ? (days.get(openDate) ?? []) : [];
  const busy = book.isPending || setProposal.isPending || cancel.isPending;
  const today = calendar.data?.today ?? '';

  return (
    <div>
      <PageHeader
        eyebrow={t('student.portal')}
        title={t('student.scheduleTitle')}
        subtitle={t('booking.intro')}
        actions={<WeekSwitcher value={week} onChange={setWeek} />}
      />
      {message && <Alert kind={message.kind}>{message.text}</Alert>}
      {calendar.isPending ? (
        <Spinner />
      ) : calendar.isError ? (
        <Alert>{errorMessage(t, calendar.error)}</Alert>
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">
          {[...days.entries()].map(([date, occurrences]) => {
            const mine = occurrences.find((o) => o.my_booking);
            const available = occurrences.filter((o) => o.can_book).length;
            const past = date < today;
            const slot = occurrences[0]?.time_slot ?? calendar.data?.time_slots[0];
            return (
              <button
                key={date}
                type="button"
                onClick={() => {
                  setMessage(null);
                  setOpenDate(date);
                }}
                className={`flex min-h-40 flex-col rounded-2xl border p-4 text-left transition hover:-translate-y-0.5 hover:shadow-md sm:rounded-3xl sm:p-5 ${
                  mine
                    ? 'border-[var(--color-brand)] bg-[color-mix(in_srgb,var(--color-brand)_8%,white)]'
                    : past
                      ? 'border-gray-200 bg-gray-50'
                      : 'border-gray-200 bg-white'
                } ${date === today ? 'ring-2 ring-indigo-200' : ''}`}
              >
                <span className="text-[11px] font-black uppercase tracking-[0.16em] text-indigo-600">
                  {weekdayName(isoWeekday(date), i18n.language)}
                </span>
                <span className={`mt-1 text-2xl font-black ${past ? 'text-gray-400' : 'text-gray-900'}`}>
                  {new Intl.DateTimeFormat(i18n.language, { day: '2-digit', month: '2-digit' }).format(parseIsoDate(date))}
                </span>
                {slot && (
                  <span className="mt-3 inline-flex w-fit items-center gap-1 rounded-lg bg-[var(--color-sidebar)] px-2 py-1 text-[11px] font-black text-white">
                    <Clock className="h-3 w-3" aria-hidden />
                    {formatTime(slot.start_time)}–{formatTime(slot.end_time)}
                  </span>
                )}
                <span className="mt-auto pt-3 text-xs font-bold text-gray-600">
                  {mine ? (
                    <span className="flex items-start gap-1 text-[color-mix(in_srgb,var(--color-brand)_75%,black)]">
                      {mine.my_booking?.attended ? (
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                      ) : (
                        <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                      )}
                      <span className="min-w-0">
                        <span className="block truncate">{mine.space.name}</span>
                        <span className="block truncate font-semibold text-gray-500">
                          {mine.my_booking?.proposal?.title ?? t('booking.pendingProposal')}
                        </span>
                      </span>
                    </span>
                  ) : past ? (
                    <span className="text-gray-400">{t('booking.pastDay')}</span>
                  ) : (
                    t('booking.roomsAvailable', { count: available })
                  )}
                </span>
              </button>
            );
          })}
          {days.size === 0 && (
            <div className="col-span-full">
              <EmptyState>{t('booking.noDays')}</EmptyState>
            </div>
          )}
        </div>
      )}

      <Card className="mt-6">
        <CardHeader title={t('student.openProposals')} subtitle={t('student.openProposalsHint')} />
        <div className="divide-y divide-gray-100">
          {open.map((a) => (
            <div key={a.id} className="flex items-center justify-between gap-3 p-4 sm:px-6">
              <div className="min-w-0">
                <p className="truncate font-black text-gray-900">{a.activity.title}</p>
                <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs font-semibold text-gray-500">
                  <span className="h-2 w-2 rounded-full" style={{ background: a.activity.ambit.color }} aria-hidden />
                  {a.activity.ambit.name}
                  {a.activity.space && <span>· {a.activity.space.name}</span>}
                  {a.activity.is_a_la_carta && <Badge tone="brand">{t('activities.aLaCarta')}</Badge>}
                </p>
              </div>
              <span className="shrink-0 text-right text-xs font-bold text-gray-500">
                {t('record.sessionsHours', { count: a.class_count, hours: (a.minutes / 60).toFixed(1) })}
              </span>
            </div>
          ))}
          {!proposals.isPending && open.length === 0 && (
            <div className="p-4 sm:p-6">
              <EmptyState>{t('student.noOpenProposals')}</EmptyState>
            </div>
          )}
        </div>
      </Card>

      <Modal
        open={openDate !== null}
        onClose={() => setOpenDate(null)}
        wide
        title={openDate ? `${weekdayName(isoWeekday(openDate), i18n.language)} · ${formatDate(openDate, i18n.language)}` : ''}
        subtitle={
          selected[0] ? `${formatTime(selected[0].time_slot.start_time)}–${formatTime(selected[0].time_slot.end_time)}` : undefined
        }
      >
        {selected.length === 0 ? (
          <EmptyState>{t('booking.noRoomsThisDay')}</EmptyState>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {selected.map((occurrence) => {
              const booking = occurrence.my_booking;
              const options = compatibleProposals(open, occurrence);
              const full = occurrence.occupancy >= occurrence.capacity;
              const key = occurrence.id;
              const current = booking?.proposal?.assignment_id ?? '';
              const chosen = choice[key] ?? current;
              return (
                <article
                  key={key}
                  className={`rounded-2xl border bg-white p-4 ${
                    booking ? 'border-[var(--color-brand)] ring-2 ring-[color-mix(in_srgb,var(--color-brand)_20%,white)]' : 'border-gray-200'
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="flex items-center gap-2 font-black text-gray-900">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: occurrence.space.ambit?.color ?? '#9ca3af' }} aria-hidden />
                        <span className="truncate">{occurrence.space.name}</span>
                      </p>
                      <p className="mt-1 flex flex-wrap items-center gap-1 text-xs font-semibold text-gray-500">
                        <UserRound className="h-3.5 w-3.5" aria-hidden />
                        {occurrence.teacher.full_name}
                        {occurrence.is_substitution && <Badge tone="amber">{t('timetable.substitute')}</Badge>}
                      </p>
                    </div>
                    {occurrence.is_closed ? (
                      <Badge tone="red">
                        <Lock className="h-3 w-3" aria-hidden />
                        {t('timetable.closed')}
                      </Badge>
                    ) : full ? (
                      <Badge tone="red">{t('timetable.full')}</Badge>
                    ) : (
                      <Badge tone="green">{t('timetable.available')}</Badge>
                    )}
                  </div>
                  {occurrence.is_closed && occurrence.closure_reason && (
                    <p className="mt-2 text-xs font-semibold text-red-700">{occurrence.closure_reason}</p>
                  )}
                  <div className="mt-4">
                    <OccupancyBar
                      occupancy={occurrence.occupancy}
                      capacity={occurrence.capacity}
                      label={t('timetable.places', { occupancy: occurrence.occupancy, capacity: occurrence.capacity })}
                    />
                  </div>
                  <div className="mt-4 space-y-2">
                    {booking?.attended ? (
                      <p className="flex items-center gap-2 rounded-xl bg-emerald-50 px-3 py-2 text-xs font-black text-emerald-700">
                        <CalendarCheck className="h-4 w-4 shrink-0" aria-hidden />
                        {t('booking.attended')} · {booking.proposal?.title}
                      </p>
                    ) : booking ? (
                      <>
                        <Select
                          aria-label={t('booking.proposal')}
                          value={chosen}
                          onChange={(e) => setChoice({ ...choice, [key]: e.target.value })}
                          disabled={occurrence.is_past}
                        >
                          <option value="">{t('booking.pendingProposal')}</option>
                          {options.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.activity.title}
                            </option>
                          ))}
                        </Select>
                        {!occurrence.is_past && (
                          <div className="grid grid-cols-2 gap-2">
                            <Button
                              variant="soft"
                              busy={setProposal.isPending}
                              disabled={busy || chosen === current}
                              onClick={() => setProposal.mutate({ bookingId: booking.id, assignmentId: chosen || null })}
                            >
                              {t('booking.saveProposal')}
                            </Button>
                            <Button
                              variant="secondary"
                              className="!text-red-700"
                              disabled={busy}
                              onClick={() => window.confirm(t('booking.confirmCancel')) && cancel.mutate(booking.id)}
                            >
                              {t('booking.cancel')}
                            </Button>
                          </div>
                        )}
                      </>
                    ) : (
                      <>
                        <Select
                          aria-label={t('booking.proposal')}
                          value={choice[key] ?? ''}
                          onChange={(e) => setChoice({ ...choice, [key]: e.target.value })}
                          disabled={!occurrence.can_book}
                        >
                          <option value="">{t('booking.pendingProposal')}</option>
                          {options.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.activity.title}
                            </option>
                          ))}
                        </Select>
                        <Button
                          variant="brand"
                          className="w-full"
                          busy={book.isPending}
                          disabled={busy || !occurrence.can_book}
                          onClick={() => book.mutate({ occurrence, assignmentId: choice[key] })}
                        >
                          {occurrence.is_past ? t('booking.pastDay') : t('booking.bookHere')}
                        </Button>
                      </>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </Modal>
    </div>
  );
}
