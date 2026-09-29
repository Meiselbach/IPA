import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarX2, ClipboardList, Lock, Plus, Trash2, UserRoundCog, Wand2 } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Modal, PageHeader, Select, Spinner, Tabs, TextInput } from '../../components/ui';
import { currentMonday, WeekSwitcher } from '../../components/WeekSwitcher';
import { addDays, formatDate, formatTime, parseIsoDate, toIsoDate, weekdayName } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';
import { byDate, useRefreshTimetable, useWeekCalendar, type Occurrence } from '../../lib/timetable';
import { RosterDialog, WeekBoard } from '../teaching/TeacherSchedulePage';

type Slot = Schemas['WeeklySlotOut'];
type Tab = 'week' | 'template';

function useTeachers() {
  return useQuery({
    queryKey: ['users', 'teachers'],
    queryFn: async () => unwrap(await api.GET('/api/v1/users', { params: { query: { role: 'TEACHER', status: 'ACTIVE', limit: 200 } } })),
  });
}

export function TimetablePage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<Tab>('week');
  return (
    <div>
      <PageHeader eyebrow={t('nav.section.admin')} title={t('timetable.title')} subtitle={t('timetable.subtitle')} />
      <Tabs
        tabs={[
          { id: 'week', label: t('timetable.tabWeek') },
          { id: 'template', label: t('timetable.tabTemplate') },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === 'week' ? <WeekView /> : <TemplateView />}
    </div>
  );
}

// ------------------------------------------------------------------ this week: substitutions, closures

function WeekView() {
  const { t, i18n } = useTranslation();
  const [week, setWeek] = useState(currentMonday);
  const [open, setOpen] = useState<Occurrence | null>(null);
  const [roster, setRoster] = useState<Occurrence | null>(null);
  const calendar = useWeekCalendar(week);
  const days = byDate(calendar.data);
  const end = toIsoDate(addDays(parseIsoDate(week), 6));
  const queryClient = useQueryClient();
  const refresh = useRefreshTimetable();
  const closures = useQuery({
    queryKey: ['calendar', 'closures', week],
    queryFn: async () => unwrap(await api.GET('/api/v1/timetable/closures', { params: { query: { start: week, end } } })),
  });
  const overrides = useQuery({
    queryKey: ['calendar', 'overrides', week],
    queryFn: async () => unwrap(await api.GET('/api/v1/timetable/overrides', { params: { query: { start: week, end } } })),
  });
  const [error, setError] = useState('');
  const undo = useMutation({
    mutationFn: async ({ kind, id }: { kind: 'closure' | 'override'; id: string }) =>
      kind === 'closure'
        ? unwrap(await api.DELETE('/api/v1/timetable/closures/{closure_id}', { params: { path: { closure_id: id } } }))
        : unwrap(await api.DELETE('/api/v1/timetable/overrides/{override_id}', { params: { path: { override_id: id } } })),
    onSuccess: () => {
      setError('');
      refresh();
      void queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
    onError: (e) => setError(errorMessage(t, e)),
  });

  const changes = [
    ...(closures.data ?? []).map((c) => ({
      id: c.id,
      kind: 'closure' as const,
      date: c.date,
      text: `${c.space.name} · ${t('timetable.closedRoom')}`,
      reason: c.reason,
    })),
    ...(overrides.data ?? []).map((o) => ({
      id: o.id,
      kind: 'override' as const,
      date: o.date,
      text: `${o.space.name} · ${o.is_cancelled ? t('timetable.cancelledSlot') : t('timetable.substitutedBy', { name: o.substitute?.full_name ?? '' })}`,
      reason: o.reason,
    })),
  ].sort((a, b) => a.date.localeCompare(b.date));

  return (
    <>
      <div className="mb-5">
        <WeekSwitcher value={week} onChange={setWeek} />
      </div>
      {calendar.isPending ? (
        <Spinner />
      ) : calendar.isError ? (
        <Alert>{errorMessage(t, calendar.error)}</Alert>
      ) : (calendar.data?.occurrences.length ?? 0) === 0 ? (
        <EmptyState>{t('timetable.emptyWeek')}</EmptyState>
      ) : (
        <WeekBoard occurrences={days} days={[...days.keys()]} onOpen={setOpen} />
      )}
      <Card className="mt-6">
        <CardHeader title={t('timetable.changesTitle')} subtitle={t('timetable.changesSubtitle')} />
        {error && (
          <div className="px-4 pt-4 sm:px-6">
            <Alert>{error}</Alert>
          </div>
        )}
        <ul className="divide-y divide-gray-100">
          {changes.map((c) => (
            <li key={c.kind + c.id} className="flex items-center gap-3 p-4 sm:px-6">
              <span className="w-24 shrink-0 text-xs font-black text-gray-500">{formatDate(c.date, i18n.language)}</span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-bold text-gray-900">{c.text}</p>
                {c.reason && <p className="truncate text-xs text-gray-500">{c.reason}</p>}
              </div>
              <Button variant="ghost" size="sm" busy={undo.isPending} onClick={() => window.confirm(t('timetable.confirmUndo')) && undo.mutate({ kind: c.kind, id: c.id })}>
                {t('timetable.undo')}
              </Button>
            </li>
          ))}
          {changes.length === 0 && <li className="p-4 text-sm font-semibold text-gray-400 sm:px-6">{t('timetable.noChanges')}</li>}
        </ul>
      </Card>
      <OccurrenceActions occurrence={open} onClose={() => setOpen(null)} onRoster={(o) => { setOpen(null); setRoster(o); }} />
      <RosterDialog occurrence={roster} onClose={() => setRoster(null)} />
    </>
  );
}

function OccurrenceActions({ occurrence, onClose, onRoster }: { occurrence: Occurrence | null; onClose: () => void; onRoster: (o: Occurrence) => void }) {
  const { t, i18n } = useTranslation();
  const refresh = useRefreshTimetable();
  const teachers = useTeachers();
  const [substitute, setSubstitute] = useState('');
  const [reason, setReason] = useState('');
  const [result, setResult] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);
  const done = (text: string) => {
    setResult({ kind: 'success', text });
    refresh();
  };
  const override = useMutation({
    mutationFn: async ({ cancelled }: { cancelled: boolean }) =>
      unwrap(
        await api.PUT('/api/v1/timetable/overrides', {
          body: {
            slot_id: occurrence?.slot_id ?? '',
            date: occurrence?.date ?? '',
            is_cancelled: cancelled,
            substitute_id: cancelled ? null : substitute || null,
            reason,
          },
        }),
      ),
    onSuccess: (data, { cancelled }) =>
      done(t(cancelled ? 'timetable.slotCancelledDone' : 'timetable.substituteDone', { count: data.affected_bookings })),
    onError: (e) => setResult({ kind: 'error', text: errorMessage(t, e) }),
  });
  const closure = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/timetable/closures', {
          body: { space_id: occurrence?.space.id ?? '', date: occurrence?.date ?? '', time_slot_id: occurrence?.time_slot.id ?? '', reason },
        }),
      ),
    onSuccess: (data) => done(t('timetable.closureDone', { count: data.cancelled_bookings })),
    onError: (e) => setResult({ kind: 'error', text: errorMessage(t, e) }),
  });
  const busy = override.isPending || closure.isPending;
  const close = () => {
    setResult(null);
    setReason('');
    setSubstitute('');
    onClose();
  };
  return (
    <Modal
      open={occurrence !== null}
      onClose={close}
      title={occurrence ? `${occurrence.space.name} · ${formatDate(occurrence.date, i18n.language)}` : ''}
      subtitle={
        occurrence
          ? `${weekdayName((parseIsoDate(occurrence.date).getDay() + 6) % 7, i18n.language)} · ${formatTime(occurrence.time_slot.start_time)}–${formatTime(occurrence.time_slot.end_time)} · ${occurrence.teacher.full_name}`
          : undefined
      }
    >
      {result && <Alert kind={result.kind}>{result.text}</Alert>}
      {occurrence && (
        <div className="space-y-5">
          <div className="flex flex-wrap gap-2">
            <Badge tone="gray">{t('timetable.places', { occupancy: occurrence.occupancy, capacity: occurrence.capacity })}</Badge>
            {occurrence.is_closed && <Badge tone="red">{t('timetable.closed')}</Badge>}
            {occurrence.is_substitution && <Badge tone="amber">{t('timetable.substitute')}</Badge>}
          </div>
          <Button variant="secondary" className="w-full" onClick={() => onRoster(occurrence)}>
            <ClipboardList className="h-4 w-4" aria-hidden />
            {t('timetable.openRoster')}
          </Button>
          <Field label={t('timetable.reason')} hint={t('timetable.reasonHint')}>
            {(id) => <TextInput id={id} maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />}
          </Field>
          <div className="rounded-2xl border border-gray-200 p-4">
            <p className="mb-3 flex items-center gap-2 text-sm font-black text-gray-900">
              <UserRoundCog className="h-4 w-4" aria-hidden />
              {t('timetable.substitution')}
            </p>
            <div className="flex flex-col gap-2 sm:flex-row">
              <Select aria-label={t('timetable.substituteTeacher')} value={substitute} onChange={(e) => setSubstitute(e.target.value)}>
                <option value="">{t('common.choose')}</option>
                {(teachers.data?.items ?? [])
                  .filter((u) => u.id !== occurrence.original_teacher.id)
                  .map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name}
                    </option>
                  ))}
              </Select>
              <Button variant="soft" busy={override.isPending} disabled={busy || !substitute} onClick={() => override.mutate({ cancelled: false })}>
                {t('timetable.saveSubstitute')}
              </Button>
            </div>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <Button
              variant="secondary"
              busy={override.isPending}
              disabled={busy || occurrence.is_closed}
              onClick={() => window.confirm(t('timetable.confirmCancelSlot')) && override.mutate({ cancelled: true })}
            >
              <CalendarX2 className="h-4 w-4" aria-hidden />
              {t('timetable.cancelSlot')}
            </Button>
            <Button
              variant="danger"
              busy={closure.isPending}
              disabled={busy || occurrence.is_closed}
              onClick={() => window.confirm(t('timetable.confirmCloseRoom')) && closure.mutate()}
            >
              <Lock className="h-4 w-4" aria-hidden />
              {t('timetable.closeRoom')}
            </Button>
          </div>
          <p className="text-xs text-gray-500">{t('timetable.notifyHint')}</p>
        </div>
      )}
    </Modal>
  );
}

// ------------------------------------------------------------------ weekly template

function TemplateView() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const teachers = useTeachers();
  const years = useQuery({ queryKey: ['academic-years'], queryFn: async () => unwrap(await api.GET('/api/v1/academic-years')) });
  const school = useQuery({ queryKey: ['school'], queryFn: async () => unwrap(await api.GET('/api/v1/school')) });
  const spaces = useQuery({ queryKey: ['spaces'], queryFn: async () => unwrap(await api.GET('/api/v1/spaces')) });
  const [yearId, setYearId] = useState('');
  const year = yearId || years.data?.find((y) => y.is_current)?.id || '';
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);
  const [adding, setAdding] = useState<{ spaceId: string; weekday: number; timeSlotId: string } | null>(null);
  const slots = useQuery({
    queryKey: ['timetable-slots', year],
    enabled: Boolean(year),
    queryFn: async () => unwrap(await api.GET('/api/v1/timetable/slots', { params: { query: { academic_year_id: year } } })),
  });
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['timetable-slots'] });
    void queryClient.invalidateQueries({ queryKey: ['calendar'] });
  };
  const onError = (e: unknown) => setMessage({ kind: 'error', text: errorMessage(t, e) });
  const patch = useMutation({
    mutationFn: async ({ slot, body }: { slot: Slot; body: Schemas['WeeklySlotPatch'] }) =>
      unwrap(await api.PATCH('/api/v1/timetable/slots/{slot_id}', { params: { path: { slot_id: slot.id } }, body })),
    onSuccess: () => {
      setMessage({ kind: 'success', text: t('timetable.slotSaved') });
      invalidate();
    },
    onError,
  });
  const remove = useMutation({
    mutationFn: async (slot: Slot) => unwrap(await api.DELETE('/api/v1/timetable/slots/{slot_id}', { params: { path: { slot_id: slot.id } } })),
    onSuccess: () => {
      setMessage({ kind: 'success', text: t('timetable.slotRemoved') });
      invalidate();
    },
    onError,
  });
  const generate = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/v1/timetable/slots/generate', { body: { academic_year_id: year } })),
    onSuccess: (data) => {
      setMessage({ kind: 'success', text: t('timetable.generated', { count: data.created }) });
      invalidate();
    },
    onError,
  });
  const weekdays = school.data?.teaching_weekdays ?? [0, 1, 2, 3];
  const timeSlots = (school.data?.time_slots ?? []).filter((s) => s.is_active);
  const rooms = (spaces.data ?? []).filter((s) => s.is_available);
  const index = useMemo(() => {
    const map = new Map<string, Slot>();
    for (const slot of slots.data ?? []) map.set(`${slot.space.id}:${slot.weekday}:${slot.time_slot.id}`, slot);
    return map;
  }, [slots.data]);

  return (
    <>
      {message && <Alert kind={message.kind}>{message.text}</Alert>}
      <Card>
        <CardHeader
          title={t('timetable.templateTitle')}
          subtitle={t('timetable.templateSubtitle')}
          actions={
            <div className="grid w-full grid-cols-1 gap-2 sm:flex sm:w-auto">
              <Select aria-label={t('history.academicYear')} value={year} onChange={(e) => setYearId(e.target.value)}>
                {(years.data ?? []).map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name}
                  </option>
                ))}
              </Select>
              <Button variant="soft" busy={generate.isPending} onClick={() => generate.mutate()}>
                <Wand2 className="h-4 w-4" aria-hidden />
                {t('timetable.generate')}
              </Button>
            </div>
          }
        />
        {slots.isPending ? (
          <Spinner />
        ) : (
          <div className="divide-y divide-gray-100">
            {rooms.map((room) => (
              <section key={room.id} className="p-4 sm:px-6">
                <h3 className="mb-3 font-black text-gray-900">
                  {room.name} <span className="text-xs font-semibold text-gray-400">· {t('tutor.places', { count: room.capacity })}</span>
                </h3>
                <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
                  {weekdays.flatMap((weekday) =>
                    timeSlots.map((ts) => {
                      const slot = index.get(`${room.id}:${weekday}:${ts.id}`);
                      return (
                        <div
                          key={`${weekday}:${ts.id}`}
                          className={`rounded-xl border p-3 ${slot?.is_active ? 'border-gray-200 bg-gray-50/60' : 'border-dashed border-gray-200'}`}
                        >
                          <p className="mb-2 flex items-center justify-between text-xs font-black uppercase tracking-wide text-gray-500">
                            <span>{weekdayName(weekday, i18n.language)}</span>
                            <span>{formatTime(ts.start_time)}</span>
                          </p>
                          {slot ? (
                            <div className="flex items-center gap-2">
                              <Select
                                aria-label={`${room.name} · ${weekdayName(weekday, i18n.language)}`}
                                value={slot.teacher.id}
                                disabled={!slot.is_active}
                                onChange={(e) => patch.mutate({ slot, body: { teacher_id: e.target.value } })}
                              >
                                {(teachers.data?.items ?? []).map((u) => (
                                  <option key={u.id} value={u.id}>
                                    {u.full_name}
                                  </option>
                                ))}
                                {!teachers.data?.items.some((u) => u.id === slot.teacher.id) && (
                                  <option value={slot.teacher.id}>{slot.teacher.full_name}</option>
                                )}
                              </Select>
                              {slot.is_active ? (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  aria-label={t('timetable.removeSlot')}
                                  onClick={() => window.confirm(t('timetable.confirmRemoveSlot')) && remove.mutate(slot)}
                                >
                                  <Trash2 className="h-4 w-4" aria-hidden />
                                </Button>
                              ) : (
                                <Button variant="soft" size="sm" onClick={() => patch.mutate({ slot, body: { is_active: true } })}>
                                  {t('timetable.reactivate')}
                                </Button>
                              )}
                            </div>
                          ) : (
                            <Button variant="ghost" size="sm" className="w-full" onClick={() => setAdding({ spaceId: room.id, weekday, timeSlotId: ts.id })}>
                              <Plus className="h-4 w-4" aria-hidden />
                              {t('timetable.addSlot')}
                            </Button>
                          )}
                        </div>
                      );
                    }),
                  )}
                </div>
              </section>
            ))}
            {rooms.length === 0 && (
              <div className="p-4 sm:p-6">
                <EmptyState>{t('timetable.noRooms')}</EmptyState>
              </div>
            )}
          </div>
        )}
      </Card>
      <AddSlotDialog
        target={adding}
        yearId={year}
        teachers={teachers.data?.items ?? []}
        onClose={() => setAdding(null)}
        onSaved={() => {
          setMessage({ kind: 'success', text: t('timetable.slotSaved') });
          invalidate();
        }}
      />
    </>
  );
}

function AddSlotDialog({
  target,
  yearId,
  teachers,
  onClose,
  onSaved,
}: {
  target: { spaceId: string; weekday: number; timeSlotId: string } | null;
  yearId: string;
  teachers: Schemas['UserListOut'][];
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const [teacher, setTeacher] = useState('');
  const [error, setError] = useState('');
  const create = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/timetable/slots', {
          body: {
            academic_year_id: yearId,
            weekday: target?.weekday ?? 0,
            time_slot_id: target?.timeSlotId ?? '',
            space_id: target?.spaceId ?? '',
            teacher_id: teacher,
          },
        }),
      ),
    onSuccess: () => {
      onSaved();
      setTeacher('');
      onClose();
    },
    onError: (e) => setError(errorMessage(t, e)),
  });
  return (
    <Modal
      open={target !== null}
      onClose={onClose}
      title={t('timetable.addSlot')}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button busy={create.isPending} disabled={!teacher} onClick={() => create.mutate()}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      <Field label={t('timetable.teacher')}>
        {(id) => (
          <Select id={id} value={teacher} onChange={(e) => setTeacher(e.target.value)}>
            <option value="">{t('common.choose')}</option>
            {teachers.map((u) => (
              <option key={u.id} value={u.id}>
                {u.full_name}
              </option>
            ))}
          </Select>
        )}
      </Field>
    </Modal>
  );
}
